"""Run one-factor-at-a-time suites and stream results to CSV."""

import csv
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import yaml

from dissemination.metrics import MetricsCollector
from dissemination.network import NetworkConfig
from dissemination.simulation import RunResult, Simulation, SimulationConfig, derive_seed


def load_config(path: Path) -> SimulationConfig:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    base = data.get("base", data)
    return SimulationConfig(
        **{key: value for key, value in base.items() if key != "network"},
        network=NetworkConfig(**base.get("network", {})),
    )


def changed_config(config: SimulationConfig, parameter: str, value: Any) -> SimulationConfig:
    if parameter.startswith("network."):
        network_key = parameter.split(".", 1)[1]
        return replace(config, network=replace(config.network, **{network_key: value}))
    return replace(config, **{parameter: value})


@dataclass(frozen=True, slots=True)
class Case:
    experiment: str
    parameter: str
    value: Any
    repeat: int
    run_id: str
    config: SimulationConfig


def _run_case(case: Case) -> RunResult:
    return Simulation(case.config).run()


class ExperimentRunner:
    def __init__(self, suite_path: Path, output_dir: Path) -> None:
        self.suite_path = suite_path
        self.output_dir = output_dir
        self.suite = yaml.safe_load(suite_path.read_text(encoding="utf-8"))
        self.base = load_config(suite_path)

    def cases(self) -> list[Case]:
        cases = []
        for experiment, spec in self.suite["experiments"].items():
            parameter = spec["parameter"]
            for value_index, value in enumerate(spec["values"]):
                for algorithm in spec["algorithms"]:
                    for repeat in range(self.suite["repetitions"]):
                        config = replace(
                            changed_config(self.base, parameter, value),
                            algorithm=algorithm,
                            seed=derive_seed(self.base.seed, f"repeat:{repeat}"),
                        )
                        cases.append(
                            Case(
                                experiment,
                                parameter,
                                value,
                                repeat,
                                f"{experiment}-{value_index}-{algorithm}-{repeat}",
                                config,
                            )
                        )
        return cases

    def run(self, workers: int = 1) -> int:
        if workers < 1:
            raise ValueError("workers must be positive")
        self.output_dir.mkdir(parents=True, exist_ok=True)
        (self.output_dir / "config.yaml").write_text(
            yaml.safe_dump(self.suite, allow_unicode=True, sort_keys=False), encoding="utf-8"
        )
        cases = self.cases()
        if workers == 1:
            return self._write(cases, map(_run_case, cases))
        with ProcessPoolExecutor(max_workers=workers) as pool:
            return self._write(cases, pool.map(_run_case, cases))

    def _write(self, cases: list[Case], results: Any) -> int:
        count = 0
        with (
            (self.output_dir / "runs.csv").open("w", newline="", encoding="utf-8") as runs_file,
            (self.output_dir / "coverage.csv").open(
                "w", newline="", encoding="utf-8"
            ) as coverage_file,
            (self.output_dir / "node_load.csv").open(
                "w", newline="", encoding="utf-8"
            ) as load_file,
        ):
            runs_writer = None
            coverage_writer = csv.DictWriter(
                coverage_file,
                fieldnames=[
                    "run_id",
                    "experiment",
                    "algorithm",
                    "at_ms",
                    "coverage_all",
                    "coverage_survivor",
                ],
            )
            load_writer = csv.DictWriter(
                load_file, fieldnames=["run_id", "experiment", "algorithm", "node_id", "sends"]
            )
            coverage_writer.writeheader()
            load_writer.writeheader()
            for case, result in zip(cases, results, strict=True):
                config = case.config
                row = {
                    "run_id": case.run_id,
                    "experiment": case.experiment,
                    "parameter": case.parameter,
                    "value": case.value,
                    "repeat": case.repeat,
                    **result.row(),
                }
                if runs_writer is None:
                    runs_writer = csv.DictWriter(runs_file, fieldnames=list(row))
                    runs_writer.writeheader()
                runs_writer.writerow(row)
                collector = MetricsCollector(result.source_id, result.received_at)
                targets = tuple(
                    node_id for node_id in range(config.node_count) if node_id != result.source_id
                )
                survivors = tuple(
                    node_id for node_id in targets if node_id not in result.failed_ids
                )
                all_series = collector.series(targets, config.duration_ms, 50)
                survivor_series = collector.series(survivors, config.duration_ms, 50)
                for (at_ms, coverage_all), (_, coverage_survivor) in zip(
                    all_series, survivor_series, strict=True
                ):
                    coverage_writer.writerow(
                        {
                            "run_id": case.run_id,
                            "experiment": case.experiment,
                            "algorithm": config.algorithm,
                            "at_ms": at_ms,
                            "coverage_all": coverage_all,
                            "coverage_survivor": coverage_survivor,
                        }
                    )
                for node_id in range(config.node_count):
                    load_writer.writerow(
                        {
                            "run_id": case.run_id,
                            "experiment": case.experiment,
                            "algorithm": config.algorithm,
                            "node_id": node_id,
                            "sends": result.sends_by_node.get(node_id, 0),
                        }
                    )
                count += 1
                print(
                    f"{count}/{len(cases)}: {case.run_id} coverage={result.coverage_all:.3f} "
                    f"wall={result.wall_seconds:.3f}s",
                    flush=True,
                )
        return count

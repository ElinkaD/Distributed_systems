import csv

from dissemination.experiments.runner import ExperimentRunner


def test_smoke_runner_outputs_replayable_csv(tmp_path):
    config = tmp_path / "suite.yaml"
    config.write_text(
        """base:
  node_count: 8
  duration_ms: 100
  seed: 5
  interval_ms: 20
repetitions: 2
experiments:
  sample:
    parameter: network.loss_probability
    values: [0, 0.2]
    algorithms: [unicast, broadcast]
""",
        encoding="utf-8",
    )
    output = tmp_path / "results"
    assert ExperimentRunner(config, output).run() == 8
    assert len((output / "runs.csv").read_text(encoding="utf-8").splitlines()) == 9
    assert (output / "coverage.csv").exists()
    assert (output / "node_load.csv").exists()
    assert (output / "config.yaml").exists()


def test_parallel_runner_matches_sequential_except_wall_time(tmp_path):
    config = tmp_path / "suite.yaml"
    config.write_text(
        """base:
  node_count: 8
  duration_ms: 100
  seed: 5
  interval_ms: 20
repetitions: 2
experiments:
  sample:
    parameter: network.loss_probability
    values: [0, 0.2]
    algorithms: [gossip_push, gossip_pull]
""",
        encoding="utf-8",
    )
    serial = tmp_path / "serial"
    parallel = tmp_path / "parallel"
    ExperimentRunner(config, serial).run()
    ExperimentRunner(config, parallel).run(workers=2)
    with (serial / "runs.csv").open(newline="", encoding="utf-8") as file:
        serial_rows = list(csv.DictReader(file))
    with (parallel / "runs.csv").open(newline="", encoding="utf-8") as file:
        parallel_rows = list(csv.DictReader(file))
    for rows in (serial_rows, parallel_rows):
        for row in rows:
            del row["wall_seconds"]
    assert serial_rows == parallel_rows
    assert (serial / "coverage.csv").read_bytes() == (parallel / "coverage.csv").read_bytes()
    assert (serial / "node_load.csv").read_bytes() == (parallel / "node_load.csv").read_bytes()

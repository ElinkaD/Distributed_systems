"""Measure real execution time and estimated full-suite CSV volume."""

import csv
from dataclasses import replace
from pathlib import Path

from dissemination.experiments.runner import load_config
from dissemination.simulation import Simulation


def main() -> None:
    base = load_config(Path("configs/base.yaml"))
    rows = []
    for node_count in (128, 256, 512, 1024):
        config = replace(base, algorithm="gossip_push_pull", node_count=node_count)
        result = Simulation(config).run()
        rows.append(
            {
                "node_count": node_count,
                "algorithm": config.algorithm,
                "interval_ms": config.interval_ms,
                "wall_seconds": result.wall_seconds,
                "coverage_all": result.coverage_all,
                "logical_sends": result.logical_sends,
                "recipient_copies": result.recipient_copies,
            }
        )
        print(rows[-1], flush=True)
    config = replace(base, algorithm="gossip_push_pull", interval_ms=10)
    result = Simulation(config).run()
    rows.append(
        {
            "node_count": config.node_count,
            "algorithm": config.algorithm,
            "interval_ms": config.interval_ms,
            "wall_seconds": result.wall_seconds,
            "coverage_all": result.coverage_all,
            "logical_sends": result.logical_sends,
            "recipient_copies": result.recipient_copies,
        }
    )
    print(rows[-1], flush=True)
    output = Path("results/benchmark.csv")
    output.parent.mkdir(exist_ok=True)
    with output.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()

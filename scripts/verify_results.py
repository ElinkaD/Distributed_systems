"""Check completeness and core invariants of a saved experiment suite."""

import argparse
from pathlib import Path

import pandas as pd

from dissemination.experiments.runner import ExperimentRunner


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("results_dir", type=Path)
    args = parser.parse_args()
    folder = args.results_dir
    expected = ExperimentRunner(folder / "config.yaml", folder).cases()
    runs = pd.read_csv(folder / "runs.csv")
    coverage = pd.read_csv(folder / "coverage.csv")
    node_load = pd.read_csv(folder / "node_load.csv")
    timeouts = pd.read_csv(folder / "timeouts.csv")
    aggregates = pd.read_csv(folder / "aggregates.csv")

    assert len(runs) == len(expected)
    assert runs.run_id.is_unique
    assert set(runs.run_id) == {case.run_id for case in expected}
    assert set(timeouts.run_id) == set(runs.run_id)
    assert len(node_load) == int(runs.node_count.sum())
    assert len(coverage) == sum(int(case.config.duration_ms / 50) + 1 for case in expected)
    assert runs.coverage_all.between(0, 1).all()
    assert runs.coverage_survivor.between(0, 1).all()
    assert (
        runs.delivered_copies + runs.lost_copies + runs.failed_recipient_copies
        <= runs.recipient_copies
    ).all()
    assert (runs.logical_sends <= runs.recipient_copies).all()
    assert (coverage.groupby("run_id").coverage_all.diff().dropna() >= -1e-12).all()
    assert (coverage.groupby("run_id").coverage_survivor.diff().dropna() >= -1e-12).all()
    last_coverage = coverage.groupby("run_id").tail(1).set_index("run_id")
    assert (last_coverage.coverage_all - runs.set_index("run_id").coverage_all).abs().max() < 1e-12
    assert (
        last_coverage.coverage_survivor - runs.set_index("run_id").coverage_survivor
    ).abs().max() < 1e-12
    assert len(list((folder / "plots").glob("*.png"))) == 9
    print(
        f"verified {len(runs)} runs, {len(coverage)} coverage points, "
        f"{len(node_load)} node-load rows, {len(aggregates)} aggregate groups"
    )


if __name__ == "__main__":
    main()

"""Aggregate measured runs and render publication-ready research charts."""

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

TIME_COLUMNS = tuple(
    f"{scope}_t{threshold}" for scope in ("all", "survivor") for threshold in (50, 90, 99, 100)
)


def gini(values: pd.Series) -> float:
    ordered = np.sort(values.to_numpy(dtype=float))
    total = ordered.sum()
    if total == 0:
        return 0.0
    indices = np.arange(1, len(ordered) + 1)
    return float(
        (2 * np.dot(indices, ordered) / (len(ordered) * total)) - (len(ordered) + 1) / len(ordered)
    )


def aggregate(runs: pd.DataFrame, node_load: pd.DataFrame) -> pd.DataFrame:
    load_gini = node_load.groupby("run_id", sort=False)["sends"].apply(gini).rename("load_gini")
    runs = runs.join(load_gini, on="run_id")
    keys = ["experiment", "algorithm", "value"]
    grouped = runs.groupby(keys, dropna=False, sort=True)
    columns = ["coverage_all", "coverage_survivor", "bytes_sent", "recipient_bytes", "load_gini"]
    rows = []
    for key, group in grouped:
        row = dict(zip(keys, key, strict=True))
        row["run_count"] = len(group)
        for name in columns:
            row[f"{name}_median"] = group[name].median()
            row[f"{name}_p25"] = group[name].quantile(0.25)
            row[f"{name}_p75"] = group[name].quantile(0.75)
        for name in TIME_COLUMNS:
            achieved = group[name].dropna()
            row[f"{name}_success_rate"] = len(achieved) / len(group)
            row[f"{name}_median"] = achieved.median() if not achieved.empty else np.nan
            row[f"{name}_p25"] = achieved.quantile(0.25) if not achieved.empty else np.nan
            row[f"{name}_p75"] = achieved.quantile(0.75) if not achieved.empty else np.nan
        rows.append(row)
    return pd.DataFrame(rows)


def _save(fig: plt.Figure, folder: Path, name: str) -> None:
    fig.tight_layout()
    fig.savefig(folder / name, dpi=160)
    plt.close(fig)


def generate_plots(results_dir: Path) -> list[str]:
    runs = pd.read_csv(results_dir / "runs.csv")
    coverage = pd.read_csv(results_dir / "coverage.csv")
    load = pd.read_csv(results_dir / "node_load.csv")
    aggregate_frame = aggregate(runs, load)
    aggregate_frame.to_csv(results_dir / "aggregates.csv", index=False)
    timeouts = runs[["run_id"]].copy()
    for name in TIME_COLUMNS:
        timeouts[f"{name}_timeout"] = runs[name].isna()
    timeouts.to_csv(results_dir / "timeouts.csv", index=False)
    plot_dir = results_dir / "plots"
    plot_dir.mkdir(exist_ok=True)
    produced = []

    e1_coverage = coverage[coverage.experiment == "E1"].merge(
        runs[["run_id", "node_count"]], on="run_id"
    )
    e1_coverage = e1_coverage[e1_coverage.node_count == 256]
    if not e1_coverage.empty:
        fig, ax = plt.subplots(figsize=(9, 5))
        for algorithm, group in e1_coverage.groupby("algorithm"):
            curve = group.groupby("at_ms").coverage_all.median()
            ax.plot(curve.index, curve.values, label=algorithm)
        ax.set(
            xlabel="Simulated time (ms)",
            ylabel="Median coverage",
            title="Coverage over time, N=256",
        )
        ax.set_xlim(0, 1000)
        ax.set_ylim(0, 1.02)
        ax.legend()
        _save(fig, plot_dir, "01_coverage_time.png")
        produced.append("01_coverage_time.png")

    e1 = aggregate_frame[aggregate_frame.experiment == "E1"]
    if not e1.empty:
        fig, axes = plt.subplots(1, 2, figsize=(12, 5))
        for ax, threshold in zip(axes, ("all_t90", "all_t99"), strict=True):
            for algorithm, group in e1.groupby("algorithm"):
                group = group.sort_values("value")
                ax.plot(group.value, group[f"{threshold}_median"], marker="o", label=algorithm)
            ax.set(
                xlabel="Nodes", ylabel="Median successful time (ms)", title=threshold[4:].upper()
            )
        axes[0].legend(fontsize=8)
        _save(fig, plot_dir, "02_thresholds_nodes.png")
        produced.append("02_thresholds_nodes.png")

    for experiment, metric, filename, xlabel in (
        ("E2", "coverage_all_median", "03_coverage_loss.png", "Packet loss probability"),
        ("E3", "coverage_survivor_median", "04_coverage_failures.png", "Failed node fraction"),
    ):
        subset = aggregate_frame[aggregate_frame.experiment == experiment]
        if subset.empty:
            continue
        fig, ax = plt.subplots(figsize=(9, 5))
        for algorithm, group in subset.groupby("algorithm"):
            group = group.sort_values("value")
            ax.plot(group.value, group[metric], marker="o", label=algorithm)
        ax.set(xlabel=xlabel, ylabel="Median coverage", ylim=(0, 1.02))
        ax.legend()
        _save(fig, plot_dir, filename)
        produced.append(filename)

    base_load = e1[e1.value == 256]
    if not base_load.empty:
        fig, ax = plt.subplots(figsize=(9, 5))
        base_load = base_load.sort_values("algorithm")
        x = np.arange(len(base_load))
        ax.bar(x - 0.2, base_load.bytes_sent_median, width=0.4, label="Source bytes")
        ax.bar(x + 0.2, base_load.recipient_bytes_median, width=0.4, label="Recipient-copy bytes")
        ax.set_xticks(x, base_load.algorithm, rotation=30, ha="right")
        ax.set(ylabel="Median modeled bytes", title="Network load, N=256")
        ax.set_yscale("log")
        ax.legend()
        _save(fig, plot_dir, "05_network_load.png")
        produced.append("05_network_load.png")

    e4 = aggregate_frame[aggregate_frame.experiment == "E4"]
    for metric, filename, ylabel in (
        ("all_t90_median", "06_fanout_t90.png", "Median successful T90 (ms)"),
        ("recipient_bytes_median", "07_fanout_traffic.png", "Median recipient-copy bytes"),
    ):
        if e4.empty:
            continue
        fig, ax = plt.subplots(figsize=(9, 5))
        for algorithm, group in e4.groupby("algorithm"):
            group = group.sort_values("value")
            ax.plot(group.value, group[metric], marker="o", label=algorithm)
        ax.set(xlabel="Fanout", ylabel=ylabel)
        ax.legend()
        _save(fig, plot_dir, filename)
        produced.append(filename)

    e5 = aggregate_frame[aggregate_frame.experiment == "E5"]
    if not e5.empty:
        fig, axes = plt.subplots(1, 2, figsize=(12, 5))
        for algorithm, group in e5.groupby("algorithm"):
            group = group.sort_values("value")
            axes[0].plot(group.value, group.all_t90_median, marker="o", label=algorithm)
            axes[1].plot(group.value, group.recipient_bytes_median, marker="o", label=algorithm)
        axes[0].set(xlabel="Interval (ms)", ylabel="Median successful T90 (ms)")
        axes[1].set(xlabel="Interval (ms)", ylabel="Median recipient-copy bytes")
        axes[1].set_yscale("log")
        axes[0].legend()
        _save(fig, plot_dir, "08_interval.png")
        produced.append("08_interval.png")

    representative = runs[(runs.experiment == "E1") & (runs.node_count == 256) & (runs.repeat == 0)]
    if not representative.empty:
        selected = load[load.run_id.isin(representative.run_id)]
        fig, ax = plt.subplots(figsize=(9, 5))
        for algorithm, group in selected.groupby("algorithm"):
            ordered = np.sort(group.sends.to_numpy())[::-1]
            ax.plot(np.arange(1, len(ordered) + 1), ordered, label=algorithm)
        ax.set(
            xlabel="Node rank by outgoing sends",
            ylabel="Logical sends per node",
            title="Per-node load, representative E1 run",
        )
        ax.set_yscale("symlog", linthresh=1)
        ax.legend()
        _save(fig, plot_dir, "09_node_load.png")
        produced.append("09_node_load.png")
    return produced


def main() -> None:
    parser = argparse.ArgumentParser(description="Aggregate measured dissemination runs")
    parser.add_argument("--results", type=Path, default=Path("results/full"))
    args = parser.parse_args()
    print("Generated:", ", ".join(generate_plots(args.results)))


if __name__ == "__main__":
    main()

"""Interactive view of the same simulation and saved experimental data."""

from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from dissemination.metrics import MetricsCollector
from dissemination.network import NetworkConfig
from dissemination.simulation import ALGORITHMS, RunResult, Simulation, SimulationConfig

st.set_page_config(page_title="Dissemination Lab", layout="wide")
st.title("Distributed Information Dissemination Lab")
page = st.sidebar.radio("Section", ["Simulation", "Comparison", "Research Results"])


def inputs(prefix: str) -> SimulationConfig:
    with st.form(prefix):
        left, middle, right = st.columns(3)
        with left:
            node_count = st.number_input("Nodes", 2, 1024, 256, key=f"{prefix}-nodes")
            duration_ms = st.number_input("Duration (ms)", 100, 10000, 2000, key=f"{prefix}-time")
            payload_bytes = st.number_input(
                "Payload (bytes)", 0, 1000000, 1024, key=f"{prefix}-size"
            )
            seed = st.number_input("Seed", 0, 2**31 - 1, 1, key=f"{prefix}-seed")
        with middle:
            loss_probability = st.slider("Packet loss", 0.0, 1.0, 0.0, 0.01, key=f"{prefix}-loss")
            failed_fraction = st.slider("Failed nodes", 0.0, 0.9, 0.0, 0.01, key=f"{prefix}-faults")
            min_latency_ms = st.number_input(
                "Minimum delay (ms)", 0.0, 1000.0, 5.0, key=f"{prefix}-min"
            )
            max_latency_ms = st.number_input(
                "Maximum delay (ms)",
                float(min_latency_ms),
                1000.0,
                max(20.0, float(min_latency_ms)),
                key=f"{prefix}-max",
            )
        with right:
            bandwidth_mbps = st.number_input(
                "Outgoing Mbps", 0.01, 10000.0, 10.0, key=f"{prefix}-bw"
            )
            fanout = st.number_input("Gossip fanout", 1, 1023, 3, key=f"{prefix}-fanout")
            interval_ms = st.number_input(
                "Gossip interval (ms)", 1.0, 10000.0, 100.0, key=f"{prefix}-interval"
            )
            multicast_group_size = st.number_input(
                "Multicast group", 1, 1024, 32, key=f"{prefix}-group"
            )
        submitted = st.form_submit_button("Run simulation")
    st.session_state[f"{prefix}-submitted"] = submitted
    return SimulationConfig(
        node_count=int(node_count),
        duration_ms=float(duration_ms),
        payload_bytes=int(payload_bytes),
        seed=int(seed),
        failed_fraction=failed_fraction,
        multicast_group_size=int(multicast_group_size),
        fanout=int(fanout),
        interval_ms=interval_ms,
        network=NetworkConfig(loss_probability, min_latency_ms, max_latency_ms, bandwidth_mbps),
    )


def coverage_curve(result: RunResult) -> pd.DataFrame:
    collector = MetricsCollector(result.source_id, result.received_at)
    targets = tuple(
        node_id for node_id in range(result.config.node_count) if node_id != result.source_id
    )
    survivors = tuple(node_id for node_id in targets if node_id not in result.failed_ids)
    all_series = collector.series(targets, result.config.duration_ms, 50)
    survivor_series = collector.series(survivors, result.config.duration_ms, 50)
    return pd.DataFrame(
        {
            "at_ms": [item[0] for item in all_series],
            "coverage_all": [item[1] for item in all_series],
            "coverage_survivor": [item[1] for item in survivor_series],
        }
    )


def state_timeline(result: RunResult) -> go.Figure:
    times = np.linspace(0, result.config.duration_ms, 101)
    states = np.zeros((result.config.node_count, len(times)), dtype=np.int8)
    states[result.source_id, :] = 1
    for node_id in result.failed_ids:
        states[node_id, :] = -1
    for node_id, at_ms in result.received_at.items():
        states[node_id, times >= at_ms] = 1
    return go.Figure(
        go.Heatmap(
            z=states,
            x=times,
            y=np.arange(result.config.node_count),
            zmin=-1,
            zmax=1,
            colorscale=[
                [0, "#d95f5f"],
                [0.49, "#d95f5f"],
                [0.5, "#e7e7e7"],
                [0.74, "#e7e7e7"],
                [0.75, "#2c9f66"],
                [1, "#2c9f66"],
            ],
            colorbar=dict(tickvals=[-1, 0, 1], ticktext=["failed", "waiting", "informed"]),
        )
    ).update_layout(xaxis_title="Simulated time (ms)", yaxis_title="Node ID")


if page == "Simulation":
    algorithm = st.selectbox("Algorithm", ALGORITHMS)
    config = inputs("single")
    if st.session_state["single-submitted"]:
        try:
            st.session_state["single-result"] = Simulation(
                replace(config, algorithm=algorithm)
            ).run()
        except ValueError as error:
            st.error(str(error))
    result = st.session_state.get("single-result")
    if result is not None:
        columns = st.columns(5)
        for column, label, value in zip(
            columns,
            ["Coverage", "Survivor coverage", "T90 (ms)", "Recipient copies", "Source bytes"],
            [
                result.coverage_all,
                result.coverage_survivor,
                result.all_times["t90"],
                result.recipient_copies,
                result.bytes_sent,
            ],
            strict=True,
        ):
            column.metric(
                label,
                "timeout"
                if value is None
                else f"{value:.3f}"
                if isinstance(value, float)
                else str(value),
            )
        curve = coverage_curve(result)
        st.plotly_chart(
            px.line(
                curve,
                x="at_ms",
                y=["coverage_all", "coverage_survivor"],
                title="Coverage over time",
            ),
            width="stretch",
        )
        st.subheader("Node state timeline")
        st.plotly_chart(state_timeline(result), width="stretch")
        st.caption(
            f"Simulated horizon: {result.config.duration_ms:g} ms; "
            f"program runtime: {result.wall_seconds:.3f} s"
        )

elif page == "Comparison":
    algorithms = st.multiselect("Algorithms", ALGORITHMS, default=list(ALGORITHMS))
    config = inputs("comparison")
    if st.session_state["comparison-submitted"] and algorithms:
        try:
            st.session_state["comparison-results"] = [
                Simulation(replace(config, algorithm=algorithm)).run() for algorithm in algorithms
            ]
        except ValueError as error:
            st.error(str(error))
    results = st.session_state.get("comparison-results")
    if results:
        st.dataframe(
            pd.DataFrame(
                {
                    "algorithm": result.config.algorithm,
                    "coverage": result.coverage_all,
                    "survivor_coverage": result.coverage_survivor,
                    "t90_ms": result.all_times["t90"],
                    "t99_ms": result.all_times["t99"],
                    "logical_sends": result.logical_sends,
                    "recipient_copies": result.recipient_copies,
                    "source_bytes": result.bytes_sent,
                    "recipient_bytes": result.recipient_bytes,
                }
                for result in results
            ),
            width="stretch",
        )
        curves = pd.concat(
            [coverage_curve(result).assign(algorithm=result.config.algorithm) for result in results]
        )
        st.plotly_chart(
            px.line(
                curves,
                x="at_ms",
                y="coverage_all",
                color="algorithm",
                title="Matched-seed coverage",
            ),
            width="stretch",
        )

else:
    choices = [
        path
        for path in (Path("results/full"), Path("results/smoke"))
        if (path / "runs.csv").exists()
    ]
    if not choices:
        st.info("No saved experiment results yet. Run the CLI experiment suite first.")
    else:
        folder = st.selectbox("Results", choices, format_func=lambda path: str(path))
        runs = pd.read_csv(folder / "runs.csv")
        experiments = st.multiselect(
            "Experiments",
            sorted(runs.experiment.unique()),
            default=sorted(runs.experiment.unique()),
        )
        algorithms = st.multiselect(
            "Algorithms", sorted(runs.algorithm.unique()), default=sorted(runs.algorithm.unique())
        )
        filtered = runs[runs.experiment.isin(experiments) & runs.algorithm.isin(algorithms)]
        st.dataframe(filtered, width="stretch")
        aggregate_path = folder / "aggregates.csv"
        if aggregate_path.exists():
            aggregate = pd.read_csv(aggregate_path)
            aggregate = aggregate[
                aggregate.experiment.isin(experiments) & aggregate.algorithm.isin(algorithms)
            ]
            st.subheader("Medians, quartiles and success rates")
            st.dataframe(aggregate, width="stretch")
        plots = sorted((folder / "plots").glob("*.png")) if (folder / "plots").exists() else []
        for plot in plots:
            st.image(str(plot), caption=plot.stem, width="stretch")

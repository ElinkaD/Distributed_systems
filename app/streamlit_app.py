"""Interactive view of the same simulation and saved experimental data."""

from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from dissemination.network import NetworkConfig
from dissemination.simulation import ALGORITHMS, RunResult, Simulation, SimulationConfig

st.set_page_config(page_title="Dissemination Lab", layout="wide")
ROOT = Path(__file__).resolve().parents[1]
NAMES = dict(
    zip(
        ALGORITHMS,
        ["Unicast", "Multicast", "Broadcast", "Gossip Push", "Gossip Pull", "Gossip Push-Pull"],
        strict=True,
    )
)
st.title("Распространение информации в сети")
page = st.sidebar.radio("Section", ["Simulation", "Comparison", "Research Results"])


def inputs(prefix: str, selected: list[str]) -> SimulationConfig | None:
    with st.form(f"{prefix}-form"):
        left, middle, right = st.columns(3)
        with left:
            node_count = st.number_input("Число узлов", 2, 1024, 256, key=f"{prefix}-nodes")
            duration_ms = st.number_input(
                "Длительность, мс", 100, 10000, 2000, key=f"{prefix}-time"
            )
            payload_bytes = st.number_input("Данные, байт", 0, 1000000, 1024, key=f"{prefix}-size")
            seed = st.number_input("Seed", 0, 2**31 - 1, 1, key=f"{prefix}-seed")
        with middle:
            loss_probability = st.slider(
                "Потери пакетов (доля)", 0.0, 1.0, 0.0, 0.01, key=f"{prefix}-loss"
            )
            failed_fraction = st.slider(
                "Отказы узлов (доля)", 0.0, 0.9, 0.0, 0.01, key=f"{prefix}-faults"
            )
            min_latency_ms = st.number_input(
                "Мин. задержка, мс", 0.0, 1000.0, 5.0, key=f"{prefix}-min"
            )
            max_latency_ms = st.number_input(
                "Макс. задержка, мс",
                0.0,
                1000.0,
                20.0,
                key=f"{prefix}-max",
            )
        with right:
            bandwidth_mbps = st.number_input(
                "Исходящий канал, Мбит/с", 0.01, 10000.0, 10.0, key=f"{prefix}-bw"
            )
            fanout = st.number_input("Gossip fanout", 1, 1023, 3, key=f"{prefix}-fanout")
            interval_ms = st.number_input(
                "Интервал Gossip, мс", 1.0, 10000.0, 100.0, key=f"{prefix}-interval"
            )
            multicast_group_size = st.number_input(
                "Размер группы Multicast", 1, 1024, 32, key=f"{prefix}-group"
            )
        submitted = st.form_submit_button("Запустить")
    if not submitted:
        return None
    st.session_state.pop(prefix, None)
    if max_latency_ms < min_latency_ms:
        st.error("Максимальная задержка должна быть не меньше минимальной.")
        return None
    if fanout >= node_count and any(a.startswith("gossip") for a in selected):
        st.error("Для Gossip выберите fanout меньше числа узлов.")
        return None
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
    # The live view can use actual arrival times, including sub-50 ms broadcasts.
    times = [0.0, *sorted(result.received_at.values()), result.config.duration_ms]
    counts = np.minimum(np.arange(len(times)), len(result.received_at))
    return pd.DataFrame(
        {
            "Время, мс": times,
            "Все адресаты": counts / result.target_count,
            "Работающие": counts / result.survivor_count if result.survivor_count else np.nan,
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
            colorbar=dict(tickvals=[-1, 0, 1], ticktext=["Отказ", "Ожидает", "Получил"]),
        )
    ).update_layout(xaxis_title="Время, мс", yaxis_title="Номер узла")


def timing(value: float | None) -> str:
    return "не достигнут" if value is None else f"{value:.1f}"


def show_run(run: RunResult) -> None:
    a, b, c, d = st.columns(4)
    a.metric("Все адресаты", f"{run.coverage_all:.1%}")
    b.metric("Работающие", f"{run.coverage_survivor:.1%}" if run.survivor_count else "нет узлов")
    c.metric("T90 всех, мс", timing(run.all_times["t90"]))
    d.metric("T90 работающих, мс", timing(run.survivor_times["t90"]) if run.survivor_count else "—")
    st.caption(
        f"Получили {len(run.received_at)} из {run.target_count} адресатов · "
        f"отказали {len(run.failed_ids)} · отправок {run.logical_sends:,} · "
        f"копий {run.recipient_copies:,} · объём копий {run.recipient_bytes / 1e6:.3f} МБ"
    )
    fig = px.line(
        coverage_curve(run),
        x="Время, мс",
        y=["Все адресаты", "Работающие"],
        line_shape="hv",
        title="Покрытие во времени",
    )
    fig.update_traces(line_dash="dot", selector={"name": "Работающие"})
    fig.update_layout(legend_title_text="", yaxis_title="Покрытие", yaxis_tickformat=".0%")
    st.plotly_chart(fig, width="stretch")
    st.subheader("Состояние узлов")
    st.plotly_chart(state_timeline(run), width="stretch")
    st.caption(
        f"Шаг карты {run.config.duration_ms / 100:g} мс. Расчёт занял {run.wall_seconds:.3f} с."
    )


def compare(runs: list[RunResult]) -> None:
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Алгоритм": NAMES[r.config.algorithm],
                    "Получили": f"{len(r.received_at)} / {r.target_count}",
                    "Покрытие": f"{r.coverage_all:.1%}",
                    "Работающие": f"{r.coverage_survivor:.1%}" if r.survivor_count else "—",
                    "T90, мс": timing(r.all_times["t90"]),
                    "T99, мс": timing(r.all_times["t99"]),
                    "Отправки": r.logical_sends,
                    "Копии": r.recipient_copies,
                    "Копии, МБ": round(r.recipient_bytes / 1e6, 3),
                    "Отправлено всеми, байт": r.bytes_sent,
                }
                for r in runs
            ]
        ),
        hide_index=True,
        width="stretch",
    )
    curves = pd.concat([coverage_curve(r).assign(Алгоритм=NAMES[r.config.algorithm]) for r in runs])
    fig = px.line(
        curves,
        x="Время, мс",
        y="Все адресаты",
        color="Алгоритм",
        line_shape="hv",
        title="Доля всех адресатов, получивших сообщение",
    )
    fig.update_yaxes(tickformat=".0%")
    st.plotly_chart(fig, width="stretch")
    st.caption(
        "T90 и T99 учитывают всех адресатов. Объём копий включает запросы и повторы за весь запуск."
    )


def research() -> None:
    folders = [
        ROOT / "results" / name
        for name in ("full", "smoke")
        if (ROOT / "results" / name / "runs.csv").exists()
    ]
    if not folders:
        st.info("Сначала запустите серию экспериментов через CLI.")
        return
    folder = st.selectbox("Набор данных", folders, format_func=lambda path: path.name)
    runs = pd.read_csv(folder / "runs.csv", dtype={"seed": str})
    factors = {
        "E1": "Число узлов",
        "E2": "Потери пакетов",
        "E3": "Отказы узлов",
        "E4": "Gossip fanout",
        "E5": "Интервал Gossip, мс",
        "smoke": "Число узлов",
    }
    exp = st.selectbox(
        "Эксперимент",
        sorted(runs.experiment.unique()),
        format_func=lambda x: f"{x} · {factors.get(x, x)}",
    )
    runs = runs[runs.experiment == exp]
    available = [a for a in ALGORITHMS if a in set(runs.algorithm)]
    selected = st.multiselect("Алгоритмы", available, default=available, format_func=NAMES.get)
    if not selected:
        st.info("Выберите хотя бы один алгоритм.")
        return
    runs = runs[runs.algorithm.isin(selected)]
    st.caption(
        f"{len(runs)} запусков · длительность {runs.duration_ms.iloc[0]:g} мс · "
        "медиана времени учитывает только запуски, достигшие порога."
    )
    if (folder / "aggregates.csv").exists():
        data = pd.read_csv(folder / "aggregates.csv")
        data = (
            data[(data.experiment == exp) & data.algorithm.isin(selected)]
            .sort_values("value")
            .copy()
        )
        data["Алгоритм"] = data.algorithm.map(NAMES)
        data["recipient_mb"] = data.recipient_bytes_median / 1e6
        metrics = {
            "coverage_all_median": "Покрытие всех",
            "coverage_survivor_median": "Покрытие работающих",
            "all_t90_median": "T90, мс",
            "all_t99_median": "T99, мс",
            "survivor_t90_median": "T90 работающих, мс",
            "all_t90_success_rate": "Доля запусков с T90",
            "all_t100_success_rate": "Доля запусков с T100",
            "recipient_mb": "Объём копий, МБ",
            "load_gini_median": "Коэффициент Джини отправок",
        }
        metric = st.selectbox(
            "Показатель",
            list(metrics),
            index=0 if exp in ("E2", "E3") else 2,
            format_func=metrics.get,
        )
        fig = px.line(
            data,
            x="value",
            y=metric,
            color="Алгоритм",
            markers=True,
            labels={"value": factors.get(exp, exp), metric: metrics[metric]},
        )
        fig.update_xaxes(
            tickmode="array",
            tickvals=sorted(data.value.unique()),
            tickformat=".0%" if exp in ("E2", "E3") else ".0f",
        )
        if "coverage" in metric or "success_rate" in metric:
            fig.update_yaxes(tickformat=".0%", range=[-0.02, 1.03])
        fig.update_layout(hovermode="x unified")
        st.plotly_chart(fig, width="stretch")
        if exp in ("E2", "E3"):
            st.caption("Линии могут совпадать. Наведите курсор на точку для сравнения.")
        cols = ["Алгоритм", "value", "run_count", metric]
        labels = {"value": factors.get(exp, exp), "run_count": "Запуски", metric: metrics[metric]}
        if metric.endswith("_median") and "_t" in metric:
            cols.append(metric.replace("_median", "_success_rate"))
            labels[cols[-1]] = "Доля достигших"
        st.dataframe(data[cols].rename(columns=labels), hide_index=True, width="stretch")
        with st.expander("Медианы, квартили и доли успеха"):
            st.dataframe(data, hide_index=True, width="stretch")
    if set(selected) == set(available):
        plot_numbers = {
            "E1": ("01", "02", "05", "09"),
            "E2": ("03",),
            "E3": ("04",),
            "E4": ("06", "07"),
            "E5": ("08",),
        }
        plots = [
            p
            for p in sorted((folder / "plots").glob("*.png"))
            if p.name.startswith(plot_numbers.get(exp, ()))
        ]
        if plots:
            with st.expander("Графики серии из отчёта"):
                for plot in plots:
                    st.image(str(plot), width="stretch")
    with st.expander("Отдельные запуски"):
        st.dataframe(runs, hide_index=True, width="stretch")


if page == "Research Results":
    research()
else:
    single = page == "Simulation"
    prefix = "single" if single else "comparison"
    if single:
        selected = [st.selectbox("Алгоритм", ALGORITHMS, index=5, format_func=NAMES.get)]
    else:
        selected = st.multiselect(
            "Алгоритмы", ALGORITHMS, default=["broadcast", "gossip_push"], format_func=NAMES.get
        )
    config = inputs(prefix, selected)
    if config and not selected:
        st.warning("Выберите алгоритмы для сравнения.")
    elif config:
        with st.spinner("Идёт моделирование…"):
            st.session_state[prefix] = [
                Simulation(replace(config, algorithm=a)).run() for a in selected
            ]
    results = st.session_state.get(prefix, [])
    if results and [r.config.algorithm for r in results] == selected:
        first = results[0]
        cfg = first.config
        st.subheader("Результат последнего запуска")
        st.caption(
            f"{', '.join(NAMES[a] for a in selected)} · {cfg.node_count} узлов · "
            f"источник №{first.source_id} · seed {cfg.seed} · {cfg.duration_ms:g} мс · "
            f"потери {cfg.network.loss_probability:.0%} · отказы {cfg.failed_fraction:.0%}"
        )
        if single:
            show_run(first)
        else:
            compare(results)

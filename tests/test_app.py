from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py"


def test_simulation_shows_survivor_threshold_and_clears_stale_metrics():
    app = AppTest.from_file(str(APP), default_timeout=20).run()
    app.slider(key="single-loss").set_value(0.2)
    app.slider(key="single-faults").set_value(0.3)
    app.button[0].click().run()
    assert not app.exception
    assert [m.value for m in app.metric] == ["70.2%", "100.0%", "не достигнут", "312.8"]
    app.selectbox[0].select("broadcast").run()
    assert not app.exception and not app.metric
    app.number_input(key="single-min").set_value(40.0)
    app.button[0].click().run()
    assert app.error and not app.exception and not app.metric


def test_comparison_preserves_timeouts_and_research_filters():
    app = AppTest.from_file(str(APP), default_timeout=20).run()
    app.radio[0].set_value("Comparison").run()
    app.slider(key="comparison-loss").set_value(0.2)
    app.button[0].click().run()
    assert not app.exception
    rows = app.dataframe[0].value
    assert rows["Получили"].tolist() == ["198 / 255", "255 / 255"]
    assert rows["T90, мс"].tolist() == ["не достигнут", "361.6"]
    app.radio[0].set_value("Research Results").run()
    app.selectbox[1].select("E2").run()
    app.multiselect[0].set_value(["broadcast"]).run()
    assert not app.exception
    assert len(app.dataframe[0].value) == 6
    assert set(app.dataframe[-1].value.algorithm) == {"broadcast"}
    assert set(app.dataframe[-1].value.experiment) == {"E2"}
    assert len(app.get("plotly_chart")) == 1
    assert not app.get("imgs")

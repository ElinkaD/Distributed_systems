import pandas as pd

from dissemination.analytics import aggregate, gini


def test_aggregate_keeps_timeout_rate_separate_from_successful_time():
    base = {
        "experiment": "E2",
        "algorithm": "unicast",
        "value": 0.5,
        "coverage_survivor": 0.5,
        "bytes_sent": 100,
        "recipient_bytes": 100,
        "all_t50": 5.0,
        "all_t99": None,
        "all_t100": None,
        "survivor_t50": 5.0,
        "survivor_t99": None,
        "survivor_t100": None,
    }
    runs = pd.DataFrame(
        [
            {**base, "run_id": "one", "coverage_all": 0.9, "all_t90": 10.0, "survivor_t90": 10.0},
            {**base, "run_id": "two", "coverage_all": 0.5, "all_t90": None, "survivor_t90": None},
        ]
    )
    load = pd.DataFrame(
        [
            {"run_id": "one", "sends": 0},
            {"run_id": "one", "sends": 2},
            {"run_id": "two", "sends": 1},
            {"run_id": "two", "sends": 1},
        ]
    )
    result = aggregate(runs, load).iloc[0]
    assert result.all_t90_success_rate == 0.5
    assert result.all_t90_median == 10
    assert result.coverage_all_median == 0.7
    assert gini(pd.Series([0, 2])) == 0.5

import datetime as dt

import pytest

from src.data.forecast import daily_totals, duration_hours


def test_durations():
    assert duration_hours("PT6H") == 6
    assert duration_hours("PT1H") == 1
    assert duration_hours("P1D") == 24
    assert duration_hours("P1DT6H") == 30
    assert duration_hours("PT30M") == 0.5
    with pytest.raises(ValueError):
        duration_hours("6 hours")


def test_daily_totals_split_at_chicago_midnight():
    values = [
        {"validTime": "2026-11-04T03:00:00+00:00/PT6H", "value": 25.4},
        {"validTime": "2026-11-04T12:00:00+00:00/P1D", "value": 50.8},
        {"validTime": "2026-11-05T12:00:00+00:00/PT6H", "value": None},
    ]
    totals = {d: round(v, 6) for d, v in daily_totals(values).items()}
    assert totals == {dt.date(2026, 11, 3): 0.5, dt.date(2026, 11, 4): 2.0, dt.date(2026, 11, 5): 0.5}

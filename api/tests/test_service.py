"""Logic tests. They need only pydantic, not FastAPI. Run from the repo root: python -m pytest api/tests"""
import datetime as dt
import json
from types import SimpleNamespace

import numpy as np
import pytest

from api import settings
from api.business import plan_day
from api.data import StaleDataError, load_data, load_flood_events
from api.predictor import StubPredictor, load_predictor
from api.schemas import BusinessAssumptions, WhatIfRequest
from api.service import ForecastService, ReplayRangeError, build_service, refresh_data

CST = dt.timezone(dt.timedelta(hours=-6))


class FakeModel:

    name = "fake"
    is_model = True
    note = None

    def __init__(self):
        self.last = None

    def predict(self, features, horizon=1):
        self.last = dict(features)
        return 5 + 100 * features["rain_1d"] + 0.5 * (features.get(f"complaints_lag{horizon + 1}") or 0)

    def predict_frame(self, X, horizon=1):
        return np.array([self.predict(r, horizon) for r in X.to_dict("records")])


@pytest.fixture(scope="module")
def data():
    return load_data()


def noon(day):
    return dt.datetime.combine(day, dt.time(12), tzinfo=CST)


def stale_now(data):
    return noon(data.last_date + dt.timedelta(days=30))


def service(data, now=None, forecast_source=lambda issue: {}, predictor=None):
    now = now or stale_now(data)
    return ForecastService(
        data, predictor or FakeModel(), events=load_flood_events(), forecast_source=forecast_source, clock=lambda: now
    )


def needs_real_data(data):
    if data.is_sample:
        pytest.skip("needs the real data/processed/daily.csv")


def test_replay_uses_recorded_rain_and_shows_what_happened(data):
    needs_real_data(data)
    f = service(data).forecast(as_of=dt.date(2023, 7, 1))
    assert (f.mode, f.rain_source, f.issue_date, f.data_through) == (
        "replay", "recorded", dt.date(2023, 7, 1), dt.date(2023, 6, 30))
    assert [h.date for h in f.horizon] == [dt.date(2023, 7, 2), dt.date(2023, 7, 3)]
    assert [h.horizon for h in f.horizon] == [1, 2]
    assert f.horizon[0].prcp_in == 4.68
    assert [h.actual_calls for h in f.horizon] == [1337, 1353]
    assert f.assumed_dry_days == []


def test_replay_dates_must_be_in_range(data):
    s = service(data)
    with pytest.raises(ReplayRangeError):
        s.forecast(as_of=data.first_date)
    with pytest.raises(ReplayRangeError):
        s.forecast(as_of=data.last_date + dt.timedelta(days=5))


def test_live_refuses_stale_data(data):
    with pytest.raises(StaleDataError):
        service(data).forecast()


def test_live_uses_the_rain_forecast(data):
    issue = data.last_date + dt.timedelta(days=1)
    rain = {issue: 0.1, issue + dt.timedelta(days=1): 1.8}
    f = service(data, now=noon(issue), forecast_source=lambda i: rain).forecast()
    assert (f.mode, f.rain_source, f.data_through) == ("live", "nws", data.last_date)
    assert [h.prcp_in for h in f.horizon] == [1.8, None]
    assert f.assumed_dry_days == [issue + dt.timedelta(days=2)]
    assert all(h.actual_calls is None for h in f.horizon)


def test_live_survives_a_broken_weather_feed(data):
    def broken(issue):
        raise TimeoutError("api.weather.gov did not answer")

    issue = data.last_date + dt.timedelta(days=1)
    f = service(data, now=noon(issue), forecast_source=broken).forecast()
    assert f.rain_source == "nws_failed" and len(f.horizon) == settings.HORIZON_DAYS


def test_live_fills_a_short_gap_from_the_raw_downloads(data, tmp_path, monkeypatch):
    last = data.last_date
    issue = last + dt.timedelta(days=4)
    days = [last + dt.timedelta(days=k) for k in range(1, 5)]
    raw311 = tmp_path / "counts.json"
    raw311.write_text(json.dumps([{"day": d.isoformat() + "T00:00:00.000", "n": "7"} for d in days]))
    noaa = tmp_path / "ohare.csv"
    noaa.write_text(f'"STATION","DATE","PRCP"\n"X","{days[0]}","0.30"\n')
    monkeypatch.setattr(settings, "RAW_311_JSON", raw311)
    monkeypatch.setattr(settings, "RAW_NOAA_FILES", [noaa])

    model = FakeModel()
    f = service(data, now=noon(issue), predictor=model).forecast()
    assert f.data_through == issue - dt.timedelta(days=1)
    assert days[1] in f.assumed_dry_days and days[2] in f.assumed_dry_days and days[0] not in f.assumed_dry_days
    assert model.last["complaints_lag3"] == 7


def test_business_numbers_come_from_plan_day(data):
    a = BusinessAssumptions(share_of_complaints=0.1)
    f = service(data).forecast(as_of=data.last_date - dt.timedelta(days=30), assumptions=a)
    assert f.assumptions.share_of_complaints == 0.1
    for h in f.horizon:
        assert h.business == plan_day(h.predicted_calls, h.baseline_calls, a)
        assert h.extra_calls == round(max(0.0, h.predicted_calls - h.baseline_calls), 1)


def test_what_if_builds_rain_windows_like_training(data):
    model = FakeModel()
    service(data, predictor=model).what_if(WhatIfRequest(prcp_in=2.0, prior_7d_prcp_in=0.7))
    f = model.last
    assert (f["rain_1d"], f["rain_3d"], f["rain_7d"], f["rain_14d"]) == pytest.approx((2.0, 2.2, 2.6, 2.7))


def test_what_if_on_a_past_date_uses_the_real_count_from_two_days_before(data):
    needs_real_data(data)
    w = service(data).what_if(WhatIfRequest(prcp_in=4.68, date=dt.date(2023, 7, 2)))
    assert w.complaints_input_date == dt.date(2023, 6, 30)
    assert w.complaints_input == data.count_on(dt.date(2023, 6, 30))
    assert w.actual_calls == 1337


def test_what_if_for_tomorrow_uses_the_newest_count(data):
    w = service(data).what_if(WhatIfRequest(prcp_in=0.5))
    assert w.date == data.last_date + dt.timedelta(days=31)
    assert w.complaints_input_date == data.last_date
    assert w.prcp_in == 0.5


def test_more_rain_means_more_calls_with_the_loaded_model(data):
    s = service(data, predictor=load_predictor(data))
    dry = s.what_if(WhatIfRequest(prcp_in=0, date=dt.date(2025, 7, 15))).predicted_calls
    wet = s.what_if(WhatIfRequest(prcp_in=4.0, date=dt.date(2025, 7, 15))).predicted_calls
    assert wet > dry


def test_history(data):
    s = service(data)
    rows = s.history(30)
    assert len(rows) == 30 and rows[-1].date == data.last_date
    assert all((b.date - a.date).days == 1 for a, b in zip(rows, rows[1:]))
    assert all(r.actual_calls == data.count_on(r.date) and r.predicted_calls >= 0 for r in rows)
    end = data.last_date - dt.timedelta(days=100)
    assert s.history(7, end=end)[-1].date == end


def test_events_match_the_label_file(data):
    events = service(data).flood_events()
    assert len(events) == len(load_flood_events())
    assert all(e.confirmed in (None, "yes", "unsure", "no") for e in events)


def test_health(data):
    h = service(data).health()
    assert h.status == "ok" and h.live_ready is False and "Refresh" in h.live_note
    assert h.data_last_date == data.last_date and h.data_is_sample == data.is_sample
    assert h.rain_forecast_available is True


def test_placeholder_when_the_model_cannot_load(data, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "MODEL_DIR", tmp_path)
    p = load_predictor(data)
    assert isinstance(p, StubPredictor) and p.is_model is False and "Best model not loaded" in p.note


def test_real_model_replays_july_2023_as_high_risk(data):
    pytest.importorskip("lightgbm")
    needs_real_data(data)
    p = load_predictor(data)
    assert p.is_model, p.note
    # 2023-07-02: 4.68 in of rain, 1,337 complaints (docs/data_contract.md)
    f = service(data, predictor=p).forecast(as_of=dt.date(2023, 7, 1))
    assert f.horizon[0].risk_level == "high"


def test_refresh_stops_at_the_first_failure():
    calls = []

    def runner(cmd, **kwargs):
        calls.append(cmd[-1])
        return SimpleNamespace(returncode=0 if len(calls) == 1 else 1, stdout="line\n", stderr="boom\n")

    steps = refresh_data(runner=runner)
    assert [s.ok for s in steps] == [True, False]
    assert calls == settings.REFRESH_SCRIPTS[:2]
    assert (settings.REPO_ROOT / "data" / "raw" / "311").is_dir()


def test_build_service_loads():
    assert build_service().health().status == "ok"

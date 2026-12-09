"""HTTP tests through FastAPI's test client. Needs fastapi and httpx (pip install -r requirements.txt)."""
import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

import api.main  # noqa: E402
from api.main import app  # noqa: E402
from api.schemas import RefreshStep  # noqa: E402

DAY_KEYS = {"date", "horizon", "prcp_in", "predicted_calls", "baseline_calls", "extra_calls",
            "risk_level", "actual_calls", "business"}
REPLAY = "/forecast?as_of=2023-07-01"


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_dashboard_is_served(client):
    r = client.get("/")
    assert r.status_code == 200 and "text/html" in r.headers["content-type"]
    assert "Basement Flood Forecaster" in r.text


def test_api_index(client):
    assert client.get("/api").json()["docs"] == "/docs"


def test_health(client):
    body = client.get("/health").json()
    assert body["status"] == "ok"
    assert {"model_loaded", "model", "data_last_date", "live_ready", "rain_forecast_available"} <= set(body)


def test_replay_forecast(client):
    r = client.get(REPLAY)
    assert r.status_code == 200
    body = r.json()
    assert body["mode"] == "replay" and len(body["horizon"]) == 2
    for day in body["horizon"]:
        assert set(day) == DAY_KEYS
        assert day["risk_level"] in {"low", "medium", "high"}
    assert body["assumptions"]["crew_day_cost_usd"] == 660.0


def test_live_forecast_answers_or_says_refresh(client):
    r = client.get("/forecast")
    assert r.status_code in (200, 409)
    if r.status_code == 409:
        assert "Refresh" in r.json()["detail"]["message"]


def test_assumptions_can_be_changed_per_request(client):
    body = client.get(REPLAY + "&share_of_complaints=0.1&hourly_wage_usd=30").json()
    assert body["assumptions"]["share_of_complaints"] == 0.1
    assert body["assumptions"]["crew_day_cost_usd"] == 2 * 10 * 30 * 1.5


def test_bad_input_is_rejected(client):
    assert client.get(REPLAY + "&share_of_complaints=2").status_code == 422
    assert client.get("/forecast?as_of=2010-01-01").status_code == 422
    assert client.post("/forecast/what-if", json={"prcp_in": -1}).status_code == 422
    assert client.get("/history?days=0").status_code == 422


def test_what_if(client):
    r = client.post("/forecast/what-if", json={"prcp_in": 4.68, "prior_7d_prcp_in": 0.5, "date": "2023-07-02",
                                               "assumptions": {"share_of_complaints": 0.02}})
    assert r.status_code == 200
    body = r.json()
    assert DAY_KEYS <= set(body) and body["prcp_in"] == 4.68
    assert body["complaints_input_date"] == "2023-06-30"
    assert body["assumptions"]["share_of_complaints"] == 0.02


def test_history(client):
    rows = client.get("/history").json()
    assert len(rows) == 90
    assert set(rows[0]) == {"date", "actual_calls", "predicted_calls", "prcp_in", "is_spike"}
    assert client.get("/history?days=5&end=2023-07-05").json()[-1]["date"] == "2023-07-05"


def test_events(client):
    events = client.get("/events").json()
    assert events and {"peak_date", "peak_count", "confirmed", "notes"} <= set(events[0])


def test_refresh(client, monkeypatch):
    fake = [RefreshStep(script=s, ok=True, seconds=0.1, output="ok") for s in api.main.settings.REFRESH_SCRIPTS]
    monkeypatch.setattr(api.main, "refresh_data", lambda: fake)
    body = client.post("/refresh").json()
    assert body["ok"] is True and len(body["steps"]) == 3


def test_cors_header(client):
    r = client.get("/health", headers={"Origin": "http://localhost:5500"})
    assert r.headers.get("access-control-allow-origin") == "*"

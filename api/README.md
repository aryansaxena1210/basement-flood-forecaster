# API and Dashboard

One FastAPI app serves both the dashboard and the JSON API. Contract: [`docs/api_contract.md`](../docs/api_contract.md). How forecasts become crews and dollars: [`docs/business_model.md`](../docs/business_model.md).

## Run it

From the **repo root**. PowerShell:

```
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn api.main:app --reload
```

- **Dashboard:** http://127.0.0.1:8000
- **API docs:** http://127.0.0.1:8000/docs

The status line at the top of the dashboard should say `Model: LightGBM Poisson...`. If it says `PLACEHOLDER`, the reason is shown next to it, usually that `lightgbm` isn't installed.

## Using the dashboard

- **Live vs. replay.**
  - Live forecasts need `daily.csv` to reach yesterday. The committed file ends 2026-10-20, so the page opens on a replay and says why.
  - Press **Refresh data** (needs internet, about a minute) to download new 311 and NOAA data. After that, Live works.
  - The **Past storms** links and the **replay** links in the flood table show the model on real floods.
- **Try a storm:** type in rain for any date.
- **Business assumptions:** change any number and press Apply. All the money figures update.

For a demo, open the page, click **Jul 2, 2023**, then try a what-if.

## Test it

```
python -m pytest api/tests -q
```

| File | Checks |
|---|---|
| `test_business.py` | The money math, with hand-worked numbers |
| `test_rain_forecast.py` | Person 1's NWS parsing (no internet needed) |
| `test_service.py` | Replay, live (fresh, stale, short gap), what-if, history, events, health, model fallback, refresh |
| `test_endpoints.py` | Every endpoint over HTTP, including the dashboard page. Skipped without `fastapi`/`httpx`. |

A few tests need the real `daily.csv` or `lightgbm`, and they say so when skipped.
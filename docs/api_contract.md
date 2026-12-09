# API Contract (v2)

Owner: Person 5 (also covering Person 6, the dashboard). Shapes are enforced by `api/schemas.py`: change both together. Run steps: [`api/README.md`](../api/README.md). Clickable version: http://127.0.0.1:8000/docs.

The dashboard is served by the same app at `/`, so it needs no separate server.

**General rules**
- Dates are Chicago calendar dates (`YYYY-MM-DD`). Timestamps carry the Chicago offset.
- "Calls" and "complaints" mean Chicago 311 "Water in Basement" requests, duplicates removed (`docs/data_contract.md`).
- `null` means unknown, never 0.
- The model is Person 4's LightGBM (`docs/model_interface.md`). If it can't load (for example, `lightgbm` isn't installed), a placeholder answers and `/health` says why.

## GET /forecast

Tomorrow and the day after, plus the crew plan for each.

| Query parameter | Meaning |
|---|---|
| `as_of` | Empty: **live** forecast made today. A past date: **replay**, as if it were that day, using the rain that actually fell. |
| `share_of_complaints`, `revenue_per_job_usd`, `jobs_per_crew_per_day`, `crew_size`, `shift_hours`, `hourly_wage_usd`, `overtime_multiplier`, `max_extra_crews` | Optional business assumptions. Anything left out uses the default in `api/settings.py` ([`business_model.md`](business_model.md)). |

```json
{
  "generated_at": "2026-12-06T15:10:42-06:00",
  "mode": "replay",
  "issue_date": "2023-07-01",
  "model": "LightGBM Poisson, rain + calendar + newest complete 311 count",
  "model_loaded": true,
  "data_through": "2023-06-30",
  "rain_source": "recorded",
  "assumed_dry_days": [],
  "horizon": [
    {
      "date": "2023-07-02",
      "horizon": 1,
      "prcp_in": 4.68,
      "predicted_calls": 1151.1,
      "baseline_calls": 11.0,
      "extra_calls": 1140.1,
      "risk_level": "high",
      "actual_calls": 1337,
      "business": {
        "expected_jobs": 57.6,
        "extra_jobs": 57.0,
        "extra_crews": 6,
        "crew_cost_usd": 3960.0,
        "jobs_covered": 12.0,
        "revenue_if_staffed_usd": 48000.0,
        "net_if_staffed_usd": 44040.0,
        "revenue_lost_if_not_staffed_usd": 228020.0,
        "jobs_over_capacity": 45.0
      }
    }
  ],
  "assumptions": {
    "share_of_complaints": 0.05, "revenue_per_job_usd": 4000.0, "jobs_per_crew_per_day": 2.0,
    "crew_size": 2, "shift_hours": 10.0, "hourly_wage_usd": 22.0, "overtime_multiplier": 1.5,
    "max_extra_crews": 6, "crew_day_cost_usd": 660.0
  }
}
```

(The example shows one of the two `horizon` days. The numbers are from the saved model on a replay, so they're in-sample.)

| Field | Meaning |
|---|---|
| `mode` | `live` or `replay` |
| `issue_date` | The day the forecast is made from ("today") |
| `data_through` | Newest day of real 311 data used. Live, that's yesterday. |
| `rain_source` | `nws` (Person 1's forecast), `recorded` (replay), `none` (NWS gave no amounts), `nws_failed` (the request failed) |
| `assumed_dry_days` | Days in the rain windows whose rain was unknown and counted as 0 |
| `horizon[].horizon` | 1 = tomorrow, 2 = the day after |
| `prcp_in` | Rain for that day, inches. `null` = unknown, counted as 0. |
| `predicted_calls` | Predicted complaints, never negative |
| `baseline_calls` | A normal day: median complaints in that month (same as the seasonal baseline in `src/models/evaluate.py`) |
| `extra_calls` | `predicted_calls - baseline_calls`, never below 0 |
| `risk_level` | `high` at 100+ (the flood-day cutoff in `src/data/flood_events.py`), `medium` at 30+, else `low` |
| `actual_calls` | The real count, in replays when the day is in `daily.csv`. Otherwise `null`. |
| `business` | The crew plan. Every field is explained in `api/schemas.py` and [`business_model.md`](business_model.md). |

**Errors**
- **409** when a live forecast isn't possible because `daily.csv` is too old. `detail.message` says so; fix it with `POST /refresh` or use `as_of`.
- **422** for an `as_of` outside the data, or an assumption out of range.

## POST /forecast/what-if

Type in the rain. This is the fallback when NWS has no rain amounts (TASKS.md ground rules), and the demo tool.

```json
{ "prcp_in": 4.68, "prior_7d_prcp_in": 0.5, "date": "2023-07-02", "assumptions": { "share_of_complaints": 0.05 } }
```

Only `prcp_in` is required.
- **`prior_7d_prcp_in`** is spread evenly over the 7 days before. Earlier days count as dry.
- **`date`** defaults to tomorrow.
- **`assumptions`** works like the query parameters above.

The model also needs a recent complaint count. That's the real count from 2 days before `date` when `date` is in `daily.csv`, otherwise the newest count there is.

The response is a `horizon` day plus three fields:
- `complaints_input`: the count used;
- `complaints_input_date`: the day that count is from;
- `assumptions`: the assumptions applied.

## GET /history?days=90&end=YYYY-MM-DD

Past days, oldest first. `days` is 1 to 3000 (default 90), and `end` defaults to the newest day in `daily.csv`.

```json
[{ "date": "2026-10-20", "actual_calls": 3, "predicted_calls": 6.3, "prcp_in": 0.0, "is_spike": 0 }]
```

`predicted_calls` is the tomorrow model's prediction for that day, using `daily.csv` (rain that fell, and the count 2 days earlier). The saved model was trained on every one of these days, so this line looks better than a live forecast will. Fair scores are in `reports/models.md`.

## GET /events

The flood events in `data/labels/flood_events.csv`, with Person 1's review (`confirmed`: `yes`, `unsure` or `no`; `notes` with sources).

## GET /health

- `model_loaded`, `model`, and `model_note` (why the real model isn't loaded, if it isn't)
- `data_file`, `data_is_sample`, `data_first_date`, `data_last_date`, `last_data_refresh`
- `live_ready` and `live_note`: can `GET /forecast` run live right now?
- `rain_forecast_available`: can Person 1's forecast code be imported?

## POST /refresh

Runs the team's scripts in order: `src/data/fetch_311.py`, `src/data/fetch_noaa.py`, `src/data/build_daily.py`. Then it reloads the data. It needs internet and can take a minute or two.

Returns `ok`, each step's output, the new `data_last_date`, and `live_ready`.

This rewrites `data/processed/daily.csv`, which is committed to git. Don't commit the refreshed file unless the team agrees: the saved model and the reports are based on the version ending 2026-10-20. `git restore data/processed/daily.csv` undoes it.

NOAA posts rain 1 to 3 days late, so the refreshed `daily.csv` usually stops a few days before yesterday. The live forecast fills those days from the raw downloads: complaint counts from 311, and rain where NOAA has it (otherwise counted as 0, and listed in `assumed_dry_days`).

## Changes from v1

1. **The real model:** LightGBM through `src/models/model_interface.py`, with a separate model for each day. v1 always used the placeholder.
2. **Live rain forecast** from Person 1's `src/data/forecast.py`, plus a **replay** mode (`as_of`).
3. **Money is a crew plan** (`business`), replacing the flat $300 and $120 per extra call ([`business_model.md`](business_model.md)). The assumptions can be changed per request.
4. **Removed:** `spike_probability` (always `null`), `revenue_if_staffed_usd` and `overtime_cost_if_unstaffed_usd` at the day level (now inside `business`).
5. **Added:** `horizon`, `actual_calls`, `mode`, `issue_date`, `data_through`, `rain_source` and `assumed_dry_days` to `/forecast`. Also `/events`, `/refresh`, `end` on `/history`, and new fields on `/health`.
6. **The normal day** now uses all days in the month, matching `src/models/evaluate.py`'s baseline (v1 left flood days out, which only changed July).
7. **The dashboard** is served at `/`, and the API index moved to `/api`.

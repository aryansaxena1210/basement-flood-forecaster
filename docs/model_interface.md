# Model Interface: Loading the Best Model and Getting a Prediction

Owner: Person 4. Used by Person 5 (API) and Person 1 (forecast-error test).
Code: `src/models/model_interface.py`. Files: `models/best_model/`.
If you need something this doesn't give you, ask before working around it.

## The model

LightGBM with a Poisson objective, trained on all of `daily.csv` (2019-03-01 to 2026-10-20). There are two models, one per forecast day:

| Horizon | Target | Inputs |
|---|---|---|
| 1 | tomorrow's complaint count | `rain_1d`, `rain_3d`, `rain_7d`, `rain_14d`, `month`, `day_of_year`, `complaints_lag2` |
| 2 | the day after's complaint count | same rain and calendar inputs, `complaints_lag3` |

For both horizons, the complaint input is **the newest complete day's count: yesterday's**. It's "lag 2" from tomorrow and "lag 3" from the day after. Today's count is never used, because it's still filling in.

Output: the expected number of complaints on the target day (a float, never negative).

Why this model and how it scores: `reports/models.md`. Scoring rules: `docs/evaluation.md`. On the 2025–2026 holdout, horizon 1 had MAE 30.3 vs. 33.5 for the seasonal baseline, and horizon 2 had 32.2.

## Files

| File | What |
|---|---|
| `models/best_model/model_h1.txt`, `model_h2.txt` | LightGBM's own text format (no pickle) |
| `models/best_model/metadata.json` | Input names per horizon, settings, training dates, validation and holdout scores |

Needs `lightgbm` 4.x (`requirements.txt`).

## Live forecast (Person 5)

```python
from src.features.build_features import load_daily
from src.models.model_interface import load_best_model, horizon_features

model = load_best_model()                    # once, at startup
daily = load_daily()                         # after refreshing daily.csv (below)
inputs = horizon_features(daily, issue_date=today, forecast_rain={today: 0.1, tomorrow: 1.8, day_after: 0.0})
for horizon, (target_date, features) in inputs.items():
    predicted = model.predict(features, horizon)
```

`horizon_features` builds the inputs with the same code used in training (`build_features.make_features`), so the API doesn't need its own copy of the feature math. It returns `{1: (tomorrow, features), 2: (day_after, features)}`.

What the API has to do:

1. **Refresh `daily.csv` before forecasting:** run `src/data/fetch_311.py`, `src/data/fetch_noaa.py`, `src/data/build_daily.py`. `horizon_features` raises an error if the table doesn't run through yesterday, so a stale table can't silently produce a forecast.
2. **Pass the rain forecast** for today, tomorrow, and the day after (Person 1's `src/data/forecast.py`, in inches). A day missing from `forecast_rain` counts as 0 in. Today is in the 3-, 7- and 14-day windows, so today's forecast matters even though today isn't predicted.
3. **Use the horizon.** `predict(features, horizon)` picks the right model. Passing horizon-1 features with `horizon=2` raises an error (the wrong lag column).

## One-off and batch predictions

```python
model.predict({"rain_1d": 2.1, "rain_3d": 2.4, "rain_7d": 2.9, "rain_14d": 3.5,
               "month": 7, "day_of_year": 183, "complaints_lag2": 11}, horizon=1)

model.features(2)                # input names, in order, for horizon 2
model.predict_frame(X, horizon)  # X: DataFrame with those columns; returns an array
```

**Forecast-error test (Person 1):** build inputs with `make_features(daily, complaint_lag=2)` (or 3), add your error to the rain before computing the windows, and call `predict_frame`. Score it with `src/models/evaluate.py` to compare against perfect rain on the same days. Note that the saved model has seen every day of `daily.csv`. For an honest error test, train per year through `evaluate(...)` with the same settings, `BEST_MODEL` in `src/models/boosted.py`, instead of using the saved file.

**`/history` and `/forecast/what-if`:** for past days, horizon 1 with `complaints_lag2` taken from `daily.csv` matches how the model was scored. What-if has no real complaint count, so pass the newest complete day's count and say so in the response.

## Known caveats

- **Yesterday's count is still settling.** 311 reports keep arriving for a few days (the data contract mentions a day that showed 2, then 12 later). Live, `complaints_lag2/3` will run slightly low compared with training. This mostly matters right after a flood.
- **The model was trained and scored on rain that fell, not forecasts.** Live accuracy will be lower. That's what the forecast-error test measures.
- **Airport gauges can miss storms** (Sep 2022, Aug 2025). The model can't forecast a flood whose rain didn't show up in the rain data.
- **Input names:** `rain_1d` etc., matching `api/predictor.py` and `src/features/build_features.py`. `docs/features.md` on `p3-feats` says `rain_1d_in`. One name has to win before merging, and changing it means retraining and re-saving.

## Retraining

```
python -m src.models.boosted save
```

Retrains both horizons on the current `daily.csv`, rewrites `models/best_model/`, and checks that the saved files reproduce the in-memory predictions. Retrain after `daily.csv` changes. The scores in `metadata.json` are recomputed each time.

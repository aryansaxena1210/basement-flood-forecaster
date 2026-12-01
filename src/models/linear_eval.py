"""Prince's Ridge and Lasso, scored with the project evaluator (src/models/evaluate.py).

Model settings are copied from src/models/compare_next_day_features.py (p3-feats):
StandardScaler, then Ridge(alpha=1.0) or Lasso(alpha=0.1). Two input versions:

- p3_inputs: Prince's best forecast-time input set from Dataset D (month,
  day_of_year, rain_yesterday_in, rain_tomorrow_forecast_in, complaints_yesterday).
  rain_tomorrow_forecast_in is a *simulated* forecast, so these scores include
  forecast error and aren't directly comparable with models trained on real rain.
- shared_inputs: the same inputs as the boosted model (build_features, lag 2),
  i.e. real rain. Compares model families on equal footing.

    python -m src.models.linear_eval      # -> reports/linear_eval.csv
"""

import warnings

import pandas as pd
from sklearn.linear_model import Lasso, Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from src.features.build_features import REPO_ROOT
from src.models.boosted import HOLDOUT_YEARS, SUMMARY_COLS, VALIDATION_YEARS
from src.models.evaluate import evaluate

warnings.filterwarnings("ignore")

DATASET_D = REPO_ROOT / "data" / "processed" / "dataset_d_next_day_forecast.csv"
P3_INPUTS = [
    "month",
    "day_of_year",
    "rain_yesterday_in",
    "rain_tomorrow_forecast_in",
    "complaints_yesterday",
]
OUT_CSV = REPO_ROOT / "reports" / "linear_eval.csv"
OUT_EVENTS_CSV = REPO_ROOT / "reports" / "linear_eval_events.csv"

MODELS = {
    "ridge": lambda: make_pipeline(StandardScaler(), Ridge(alpha=1.0)),
    "lasso": lambda: make_pipeline(StandardScaler(), Lasso(alpha=0.1, max_iter=20_000)),
}


def p3_features():
    d = pd.read_csv(DATASET_D, parse_dates=["target_date"])
    d["month"] = d["target_date"].dt.month
    d["day_of_year"] = d["target_date"].dt.dayofyear
    return d.set_index("target_date")[P3_INPUTS].astype(float)


def main():
    feats = p3_features()
    rows, events = [], []
    for split, years in (
        ("validation_2020_2024", VALIDATION_YEARS),
        ("holdout_2025_2026", HOLDOUT_YEARS),
        ("all_2020_2026", range(2020, 2027)),
    ):
        for model_name, factory in MODELS.items():
            for inputs in ("p3_inputs", "shared_inputs"):
                kw = (
                    {"features": feats}
                    if inputs == "p3_inputs"
                    else {"complaint_lag": 2}
                )
                r = evaluate(factory, test_years=years, **kw)
                rows.append(
                    {
                        "model": model_name,
                        "inputs": inputs,
                        "split": split,
                        **r.per_year.loc["all", SUMMARY_COLS].to_dict(),
                    }
                )
                if split.startswith("holdout"):
                    events.append(r.events.assign(model=model_name, inputs=inputs))
    out = pd.DataFrame(rows)
    out.to_csv(OUT_CSV, index=False)
    pd.concat(events, ignore_index=True).to_csv(OUT_EVENTS_CSV, index=False)
    print(out.round(1).to_string(index=False))


if __name__ == "__main__":
    main()

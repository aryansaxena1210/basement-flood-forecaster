"""Load the saved best model and get predictions. Contract: docs/model_interface.md.

    from src.models.model_interface import load_best_model
    model = load_best_model()
    model.predict({"rain_1d": 2.1, "rain_3d": 2.4, "rain_7d": 2.9, "rain_14d": 3.5,
                   "month": 7, "day_of_year": 183, "complaints_lag2": 11}, horizon=1)

horizon=1 is tomorrow, horizon=2 the day after. Each horizon has its own
model and its own complaint input (see `features(horizon)`).
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.features.build_features import REPO_ROOT

BEST_MODEL_DIR = REPO_ROOT / "models" / "best_model"
HORIZONS = (1, 2)


class BestModel:
    is_model = True

    def __init__(self, boosters, meta):
        self.boosters = boosters  # {horizon: lightgbm.Booster}
        self.meta = meta
        self.name = meta["name"]

    def features(self, horizon=1):
        """Input names, in order, for this horizon."""
        return list(self.meta["horizons"][str(horizon)]["features"])

    def predict(self, features, horizon=1):
        """One prediction from a dict of inputs. Returns expected complaints (>= 0)."""
        cols = self.features(horizon)
        missing = [c for c in cols if features.get(c) is None]
        if missing:
            raise ValueError(f"horizon {horizon} needs {missing}")
        X = pd.DataFrame([[float(features[c]) for c in cols]], columns=cols)
        return float(self.predict_frame(X, horizon)[0])

    def predict_frame(self, X, horizon=1):
        """Many predictions from a DataFrame that has (at least) the horizon's columns."""
        cols = self.features(horizon)
        return np.clip(self.boosters[horizon].predict(X[cols]), 0, None)


def load_best_model(path=BEST_MODEL_DIR):
    import lightgbm as lgb
    path = Path(path)
    meta = json.loads((path / "metadata.json").read_text())
    boosters = {h: lgb.Booster(model_file=str(path / meta["horizons"][str(h)]["file"])) for h in HORIZONS}
    return BestModel(boosters, meta)


def save_best_model(fitted, meta, path=BEST_MODEL_DIR):
    """fitted: {horizon: fitted LGBMRegressor}. meta: dict written to metadata.json."""
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    for h, model in fitted.items():
        model.booster_.save_model(str(path / meta["horizons"][str(h)]["file"]))
    (path / "metadata.json").write_text(json.dumps(meta, indent=2, default=str) + "\n")


def horizon_features(daily, issue_date, forecast_rain=None):
    """Inputs for tomorrow (horizon 1) and the day after (horizon 2), as the live API sees them.

    daily: daily.csv as a DataFrame indexed by date (src.features.build_features.load_daily),
        freshly refreshed, complete through the day before `issue_date`.
    issue_date: the day the forecast is made ("today").
    forecast_rain: {date: inches} for today, tomorrow and the day after. A day with
        no forecast counts as 0 in, the same rule as everywhere else.

    Returns {horizon: (target_date, features dict)}. Uses build_features.make_features,
    so inputs are built exactly as in training.
    """
    from src.features.build_features import make_features

    issue = pd.Timestamp(issue_date).normalize()
    last_needed = issue - pd.Timedelta(days=1)
    observed = daily.loc[:last_needed]
    if observed.empty or observed.index[-1] != last_needed:
        raise ValueError(f"daily table must run through {last_needed.date()} (refresh it first); "
                         f"it ends {observed.index[-1].date() if len(observed) else 'before that'}")
    forecast_rain = {pd.Timestamp(k).normalize(): float(v) for k, v in (forecast_rain or {}).items()}
    future = pd.date_range(issue, issue + pd.Timedelta(days=max(HORIZONS)), freq="D")
    ext = pd.concat([observed[["complaint_count", "prcp_in"]],
                     pd.DataFrame({"complaint_count": np.nan,
                                   "prcp_in": [forecast_rain.get(d, 0.0) for d in future]}, index=future)])
    X = make_features(ext, complaint_lag=[h + 1 for h in HORIZONS])
    out = {}
    for h in HORIZONS:
        target = issue + pd.Timedelta(days=h)
        row = X.loc[target].to_dict()
        lag_col = f"complaints_lag{h + 1}"
        feats = {k: v for k, v in row.items() if not k.startswith("complaints_lag") or k == lag_col}
        out[h] = (target.date(), feats)
    return out

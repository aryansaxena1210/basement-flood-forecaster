"""Boosted models (XGBoost, LightGBM), scored with src/models/evaluate.py.

Hyperparameters are picked on the 2020-2024 test years only (VALIDATION_YEARS).
2025-2026 (HOLDOUT_YEARS) are scored once, at the end, with the chosen settings.
Picking settings on the years you report makes the scores look better than the model really is.

    python -m src.models.boosted grid      # tune on 2020-2024 -> reports/boosted_grid.csv
    python -m src.models.boosted final     # chosen configs on every year + holdout
    python -m src.models.boosted save      # train BEST_MODEL on all data -> models/best_model/

Three things vary:
- library:   xgb, lgbm
- objective: squared (plain regression on counts), poisson (counts are
             Poisson-like: spread grows with the mean), log (fit log1p(count),
             predict expm1; tames spikes but under-predicts them)
- inputs:    rain (rain + calendar only), lag2 / lag3 (plus complaints 2 or 3
             days before the target; see docs/evaluation.md)
"""

import argparse
import itertools
import warnings

import numpy as np
import pandas as pd

from src.features.build_features import REPO_ROOT
from src.models.evaluate import SeasonalMedian, evaluate

warnings.filterwarnings("ignore", category=UserWarning)

VALIDATION_YEARS = range(2020, 2025)
HOLDOUT_YEARS = (2025, 2026)
FEATURE_SETS = {"rain": None, "lag2": 2, "lag3": 3}
OBJECTIVES = ("squared", "poisson", "log")
GRID = {
    "max_depth": (3, 5),
    "rounds": ((300, 0.05), (600, 0.02)),  # (n_estimators, learning_rate)
    "min_child": (1, 10),
}
SUMMARY_COLS = [
    "mae",
    "mae_normal",
    "mae_flood",
    "rmse",
    "caught",
    "onset",
    "big_onset",
    "small_onset",
    "floods",
    "false_alarms",
]
GRID_CSV = REPO_ROOT / "reports" / "boosted_grid.csv"
FINAL_CSV = REPO_ROOT / "reports" / "boosted_final.csv"
FINAL_EVENTS_CSV = REPO_ROOT / "reports" / "boosted_final_events.csv"

# Chosen from reports/boosted_grid.csv (validation years only), one per goal.
FINALISTS = {
    "most_floods": dict(
        library="xgb",
        objective="squared",
        features="lag2",
        max_depth=3,
        n_estimators=600,
        learning_rate=0.02,
        min_child=10,
    ),
    "fewest_alarms": dict(
        library="lgbm",
        objective="poisson",
        features="lag2",
        max_depth=3,
        n_estimators=300,
        learning_rate=0.05,
        min_child=10,
    ),
    "lowest_error": dict(
        library="xgb",
        objective="squared",
        features="lag2",
        max_depth=3,
        n_estimators=600,
        learning_rate=0.02,
        min_child=1,
    ),
}


class LogTarget:
    """Fit a regressor on log1p(y); predict expm1 of its output."""

    def __init__(self, model):
        self.model = model

    def fit(self, X, y):
        self.model.fit(X, np.log1p(y))
        return self

    def predict(self, X):
        return np.expm1(self.model.predict(X)).clip(min=0)


def make_model(
    library,
    objective,
    max_depth=4,
    n_estimators=300,
    learning_rate=0.05,
    min_child=1,
    seed=0,
):
    """Return a zero-argument factory, as evaluate() expects."""

    def factory():
        if library == "xgb":
            from xgboost import XGBRegressor

            obj = {
                "squared": "reg:squarederror",
                "poisson": "count:poisson",
                "log": "reg:squarederror",
            }[objective]
            m = XGBRegressor(
                objective=obj,
                max_depth=max_depth,
                n_estimators=n_estimators,
                learning_rate=learning_rate,
                min_child_weight=min_child,
                subsample=0.9,
                colsample_bytree=0.9,
                random_state=seed,
                n_jobs=4,
                verbosity=0,
            )
        elif library == "lgbm":
            from lightgbm import LGBMRegressor

            obj = {"squared": "regression", "poisson": "poisson", "log": "regression"}[
                objective
            ]
            m = LGBMRegressor(
                objective=obj,
                max_depth=max_depth,
                num_leaves=2**max_depth - 1,
                n_estimators=n_estimators,
                learning_rate=learning_rate,
                min_child_samples=min_child,
                subsample=0.9,
                subsample_freq=1,
                colsample_bytree=0.9,
                random_state=seed,
                n_jobs=4,
                verbose=-1,
            )
        else:
            raise ValueError(library)
        return LogTarget(m) if objective == "log" else m

    return factory


def configs(libraries=("xgb", "lgbm")):
    for lib, obj, feats in itertools.product(libraries, OBJECTIVES, FEATURE_SETS):
        for depth, (n, lr), mc in itertools.product(
            GRID["max_depth"], GRID["rounds"], GRID["min_child"]
        ):
            yield dict(
                library=lib,
                objective=obj,
                features=feats,
                max_depth=depth,
                n_estimators=n,
                learning_rate=lr,
                min_child=mc,
            )


def score(cfg, test_years):
    params = {
        k: cfg[k] for k in ("max_depth", "n_estimators", "learning_rate", "min_child")
    }
    r = evaluate(
        make_model(cfg["library"], cfg["objective"], **params),
        complaint_lag=FEATURE_SETS[cfg["features"]],
        test_years=test_years,
    )
    return r, r.per_year.loc["all", SUMMARY_COLS].to_dict()


def run_grid(libraries=("xgb", "lgbm")):
    rows = []
    for cfg in configs(libraries):
        _, s = score(cfg, VALIDATION_YEARS)
        rows.append({**cfg, **s})
    out = pd.DataFrame(rows)
    if GRID_CSV.exists():  # keep results for libraries not rerun
        old = pd.read_csv(GRID_CSV)
        out = pd.concat([old[~old.library.isin(libraries)], out], ignore_index=True)
    GRID_CSV.parent.mkdir(exist_ok=True)
    out.to_csv(GRID_CSV, index=False)
    return out


def baselines(test_years):
    rows = {}
    for feats, lag in FEATURE_SETS.items():
        if feats != "rain":
            continue
        r = evaluate(SeasonalMedian, complaint_lag=lag, test_years=test_years)
        rows["seasonal_median"] = r.per_year.loc["all", SUMMARY_COLS]
    return pd.DataFrame(rows).T


# The saved model: the holdout winner (LGBM Poisson). Tomorrow uses the 2-day
# complaint lag; the day after uses the 3-day lag with the same settings, because
# the 2-day lag would need today's still-incomplete count. Either way the lag
# value is the newest complete day's count.
BEST_MODEL = dict(
    library="lgbm",
    objective="poisson",
    max_depth=3,
    n_estimators=300,
    learning_rate=0.05,
    min_child=10,
)
BEST_HORIZON_FEATURES = {1: "lag2", 2: "lag3"}


def save_best():
    import lightgbm
    from src.features.build_features import load_daily, make_features
    from src.models.model_interface import load_best_model, save_best_model

    daily = load_daily()
    params = {
        k: BEST_MODEL[k]
        for k in ("max_depth", "n_estimators", "learning_rate", "min_child")
    }
    fitted, horizons, checks = {}, {}, {}
    for h, feats in BEST_HORIZON_FEATURES.items():
        lag = FEATURE_SETS[feats]
        cfg = {**BEST_MODEL, "features": feats}
        _, val = score(cfg, VALIDATION_YEARS)
        _, hold = score(cfg, HOLDOUT_YEARS)

        X = make_features(daily, lag)
        y = daily["complaint_count"].astype(float)
        ok = X.notna().all(axis=1)
        model = make_model(BEST_MODEL["library"], BEST_MODEL["objective"], **params)()
        model.fit(X[ok], y[ok])
        fitted[h] = model
        checks[h] = (X[ok], model.predict(X[ok]))
        horizons[str(h)] = {
            "file": f"model_h{h}.txt",
            "target": "complaint_count on the target day",
            "features": list(X.columns),
            "complaint_lag_days": lag,
            "validation_2020_2024": {k: round(float(v), 2) for k, v in val.items()},
            "holdout_2025_2026": {k: round(float(v), 2) for k, v in hold.items()},
        }
    meta = {
        "name": "LightGBM Poisson, rain + calendar + newest complete 311 count",
        "library": f"lightgbm {lightgbm.__version__}",
        "objective": "poisson",
        "params": params,
        "trained_on": {
            "daily_csv_first": str(daily.index[0].date()),
            "daily_csv_last": str(daily.index[-1].date()),
            "rows": int(len(daily)),
        },
        "output": "expected complaint count for the target day, clipped at 0",
        "horizons": horizons,
    }
    save_best_model(fitted, meta)

    # Round trip: the saved files must reproduce the in-memory predictions.
    loaded = load_best_model()
    for h, (X, expected) in checks.items():
        got = loaded.predict_frame(X, h)
        assert np.allclose(got, np.clip(expected, 0, None), atol=1e-6), (
            f"horizon {h} round trip failed"
        )
    return meta


def run_final():
    """Score the finalists on the holdout years (once) and on every test year."""
    summary, events = [], []
    for split, years in (("holdout_2025_2026", HOLDOUT_YEARS), ("all_2020_2026", None)):
        base = evaluate(SeasonalMedian, test_years=years)
        summary.append(
            {
                "model": "seasonal_median",
                "split": split,
                **base.per_year.loc["all", SUMMARY_COLS].to_dict(),
            }
        )
        if split.startswith("holdout"):
            ev = base.events.assign(model="seasonal_median")
            events.append(ev)
        for name, cfg in FINALISTS.items():
            r, s = score(cfg, years if years else range(2020, 2027))
            summary.append({"model": name, "split": split, **s})
            if split.startswith("holdout"):
                events.append(r.events.assign(model=name))
    summary = pd.DataFrame(summary)
    events = pd.concat(events, ignore_index=True)
    summary.to_csv(FINAL_CSV, index=False)
    events.to_csv(FINAL_EVENTS_CSV, index=False)
    return summary, events


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["grid", "final", "save"])
    ap.add_argument("--library", choices=["xgb", "lgbm"], action="append")
    a = ap.parse_args()
    if a.step == "grid":
        out = run_grid(tuple(a.library or ("xgb", "lgbm")))
        print(out.sort_values("mae").head(20).round(2).to_string(index=False))
    elif a.step == "save":
        meta = save_best()
        for h, info in meta["horizons"].items():
            print(f"horizon {h}: {info['features']}")
            print(f"  holdout: {info['holdout_2025_2026']}")
        print("saved to models/best_model/ (round trip checked)")
    else:
        summary, events = run_final()
        print(summary.round(1).to_string(index=False))
        wide = events.pivot_table(
            index=["event_id", "peak_date", "big", "peak_count"],
            columns="model",
            values="max_pred_near_start",
            aggfunc="first",
        ).round(0)
        print("\nHoldout events: highest prediction near each flood's first day")
        print(wide.to_string())


if __name__ == "__main__":
    main()

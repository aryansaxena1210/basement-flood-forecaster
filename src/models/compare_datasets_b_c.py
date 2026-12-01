"""Explore complaint models for Datasets B, C1, and C2.

Run from the project root with:
    python -m src.models.compare_datasets_b_c

Dataset B predicts a daily complaint count. C1 and C2 predict a three-day
complaint total. C2 uses rain from the same three-day period as its target,
so its scores describe an association, not a usable forecast.
"""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.linear_model import Lasso, Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROCESSED = PROJECT_ROOT / "data" / "processed"
EXTRA_PROCESSED = PROCESSED / "extra-features"
FIRST_TEST_YEAR = 2020
DAILY_WEATHER_FEATURES = [
    "tmax_f",
    "tmin_f",
    "wind_mph",
    "snow_in",
    "snow_depth_in",
    "thunderstorm",
    "humidity_pct",
]
WINDOW_WEATHER_FEATURES = [
    "tmax_f_max",
    "tmin_f_min",
    "wind_mph_avg",
    "snow_in_sum",
    "snow_depth_in_end",
    "thunderstorm_any",
    "humidity_pct_avg",
]


class SeasonalMedian:
    """Predict the training median complaint count for each calendar month."""

    def fit(self, features: pd.DataFrame, target: pd.Series) -> "SeasonalMedian":
        self.month_medians = target.groupby(features["month"]).median()
        self.overall_median = float(target.median())
        return self

    def predict(self, features: pd.DataFrame) -> np.ndarray:
        return (
            features["month"]
            .map(self.month_medians)
            .fillna(self.overall_median)
            .to_numpy(dtype=float)
        )


def model_factories() -> dict[str, Callable[[], Any]]:
    """Create fresh models for every test year."""
    return {
        "seasonal_median": SeasonalMedian,
        "ridge": lambda: make_pipeline(StandardScaler(), Ridge(alpha=1.0)),
        "lasso": lambda: make_pipeline(
            StandardScaler(), Lasso(alpha=0.1, max_iter=20_000)
        ),
    }


def _read_csv(path: Path, required: set[str]) -> pd.DataFrame:
    if not path.is_file():
        raise FileNotFoundError(f"Dataset not found: {path}")
    frame = pd.read_csv(path)
    missing = required.difference(frame.columns)
    if missing:
        raise ValueError(
            f"{path.name} is missing required columns: {', '.join(sorted(missing))}"
        )
    if frame.empty:
        raise ValueError(f"{path.name} has no rows.")
    return frame


def load_dataset_b() -> pd.DataFrame:
    """Load the enhanced daily lag table and add calendar fields."""
    frame = _read_csv(
        EXTRA_PROCESSED / "dataset_b_daily_lags_with_extra_features.csv",
        {
            "date",
            "rainfall_today",
            "rainfall_1_day_ago",
            "rainfall_2_days_ago",
            "complaint_count",
            *DAILY_WEATHER_FEATURES,
        },
    )
    frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
    if frame["date"].isna().any():
        raise ValueError("Dataset B has an invalid date.")
    if frame["date"].duplicated().any() or not frame["date"].is_monotonic_increasing:
        raise ValueError("Dataset B dates must be unique and in ascending order.")
    if frame["date"].diff().dropna().ne(pd.Timedelta(days=1)).any():
        raise ValueError("Dataset B must have one row per consecutive calendar day.")

    for column in (
        "rainfall_today",
        "rainfall_1_day_ago",
        "rainfall_2_days_ago",
        "complaint_count",
        *DAILY_WEATHER_FEATURES,
    ):
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    if frame["complaint_count"].isna().any() or frame["complaint_count"].lt(0).any():
        raise ValueError("Dataset B complaint_count must be present and nonnegative.")
    if frame[
        ["rainfall_today", "rainfall_1_day_ago", "rainfall_2_days_ago"]
    ].lt(0).any().any():
        raise ValueError("Dataset B rainfall cannot be negative.")
    frame["month"] = frame["date"].dt.month
    frame["day_of_year"] = frame["date"].dt.strftime("%j").astype(int)
    return frame


def load_window_dataset(path: Path, rain_column: str) -> pd.DataFrame:
    """Load a three-day window table and check its date and target columns."""
    frame = _read_csv(
        path,
        {
            "start_date",
            "end_date",
            rain_column,
            "complaints_3days",
            *WINDOW_WEATHER_FEATURES,
        },
    )
    frame["start_date"] = pd.to_datetime(frame["start_date"], errors="coerce")
    frame["end_date"] = pd.to_datetime(frame["end_date"], errors="coerce")
    if frame[["start_date", "end_date"]].isna().any().any():
        raise ValueError(f"{path.name} has an invalid window date.")
    if (
        frame["start_date"].duplicated().any()
        or not frame["start_date"].is_monotonic_increasing
    ):
        raise ValueError(f"{path.name} start dates must be unique and in ascending order.")
    if not (frame["end_date"] - frame["start_date"]).eq(pd.Timedelta(days=2)).all():
        raise ValueError(f"{path.name} must contain three-day windows.")

    frame[rain_column] = pd.to_numeric(frame[rain_column], errors="coerce")
    frame["complaints_3days"] = pd.to_numeric(
        frame["complaints_3days"], errors="coerce"
    )
    for column in WINDOW_WEATHER_FEATURES:
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    model_columns = [rain_column, "complaints_3days", *WINDOW_WEATHER_FEATURES]
    if frame[model_columns].isna().any().any():
        raise ValueError(f"{path.name} has blank or invalid model values.")
    if (frame[[rain_column, "complaints_3days"]] < 0).any().any():
        raise ValueError(f"{path.name} rain and complaint totals cannot be negative.")
    frame["month"] = frame["start_date"].dt.month
    frame["day_of_year"] = frame["start_date"].dt.strftime("%j").astype(int)
    return frame


def evaluate(
    frame: pd.DataFrame,
    target_column: str,
    date_column: str,
    feature_sets: dict[str, list[str]],
    window_end_column: str | None = None,
) -> list[dict[str, float | int | str]]:
    """Score each model with expanding train years and later test years.

    For windowed data, training windows must end before the test year and
    test windows must fit entirely inside that year. This prevents a window
    from sharing calendar days across the train/test boundary.
    """
    model_builders = model_factories()
    years = frame[date_column].dt.year
    test_years = sorted(year for year in years.unique() if year >= FIRST_TEST_YEAR)
    results: list[dict[str, float | int | str]] = []

    for feature_set, columns in feature_sets.items():
        usable = frame.dropna(subset=columns + [target_column]).copy()
        usable_years = usable[date_column].dt.year
        for model_name, make_model in model_builders.items():
            actual_parts: list[np.ndarray] = []
            predicted_parts: list[np.ndarray] = []

            for test_year in test_years:
                test_start = pd.Timestamp(year=int(test_year), month=1, day=1)
                test_end = pd.Timestamp(year=int(test_year) + 1, month=1, day=1)
                if window_end_column is None:
                    train_mask = usable_years < test_year
                    test_mask = usable_years == test_year
                else:
                    train_mask = usable[window_end_column] < test_start
                    test_mask = (
                        (usable[date_column] >= test_start)
                        & (usable[date_column] < test_end)
                        & (usable[window_end_column] < test_end)
                    )

                if not train_mask.any() or not test_mask.any():
                    continue
                model = make_model()
                model.fit(
                    usable.loc[train_mask, columns],
                    usable.loc[train_mask, target_column],
                )
                predictions = np.asarray(
                    model.predict(usable.loc[test_mask, columns]), dtype=float
                )
                actual_parts.append(
                    usable.loc[test_mask, target_column].to_numpy(dtype=float)
                )
                predicted_parts.append(np.maximum(predictions, 0.0))

            if not actual_parts:
                raise ValueError(f"No test predictions were produced for {feature_set}.")
            actual = np.concatenate(actual_parts)
            predicted = np.concatenate(predicted_parts)
            error = predicted - actual
            results.append(
                {
                    "feature_set": feature_set,
                    "model": model_name,
                    "test_rows": len(actual),
                    "mae": float(np.mean(np.abs(error))),
                    "rmse": float(np.sqrt(np.mean(error**2))),
                }
            )
    return results


def run_comparisons() -> pd.DataFrame:
    daily = load_dataset_b()
    b_results = evaluate(
        daily,
        "complaint_count",
        "date",
        {
            "prior_rain": [
                "month",
                "day_of_year",
                "rainfall_1_day_ago",
                "rainfall_2_days_ago",
            ],
            "same_day_rain_retrospective": [
                "month",
                "day_of_year",
                "rainfall_today",
                "rainfall_1_day_ago",
                "rainfall_2_days_ago",
            ],
            "prior_rain_plus_today_weather_retrospective": [
                "month",
                "day_of_year",
                "rainfall_1_day_ago",
                "rainfall_2_days_ago",
                *DAILY_WEATHER_FEATURES,
            ],
            "rain_and_today_weather_retrospective": [
                "month",
                "day_of_year",
                "rainfall_today",
                "rainfall_1_day_ago",
                "rainfall_2_days_ago",
                *DAILY_WEATHER_FEATURES,
            ],
        },
    )

    c1 = load_window_dataset(
        EXTRA_PROCESSED / "dataset_c1_windows_with_extra_features.csv",
        "rainfall_1day_in",
    )
    c1_results = evaluate(
        c1,
        "complaints_3days",
        "start_date",
        {
            "start_day_rain": [
                "month",
                "day_of_year",
                "rainfall_1day_in",
            ],
            "start_rain_plus_window_weather_retrospective": [
                "month",
                "day_of_year",
                "rainfall_1day_in",
                *WINDOW_WEATHER_FEATURES,
            ],
        },
        window_end_column="end_date",
    )

    c2 = load_window_dataset(
        EXTRA_PROCESSED / "dataset_c2_windows_with_extra_features.csv",
        "rainfall_3days_in",
    )
    c2_results = evaluate(
        c2,
        "complaints_3days",
        "start_date",
        {
            "same_window_rain_association_only": [
                "month",
                "day_of_year",
                "rainfall_3days_in",
            ],
            "rain_and_window_weather_association_only": [
                "month",
                "day_of_year",
                "rainfall_3days_in",
                *WINDOW_WEATHER_FEATURES,
            ],
        },
        window_end_column="end_date",
    )

    results = pd.DataFrame(
        [
            {"dataset": "B", **row}
            for row in b_results
        ]
        + [{"dataset": "C1", **row} for row in c1_results]
        + [{"dataset": "C2", **row} for row in c2_results]
    )
    return results


def main() -> None:
    results = run_comparisons()
    print("Scores use expanding year-based splits; 2019 is training-only.")
    print("B prior_rain is more forecast-relevant; same-day weather is retrospective.")
    print("C1/C2 scores are three-day totals and use weather observed during their target windows.")
    print(results.round(2).to_string(index=False))


if __name__ == "__main__":
    main()

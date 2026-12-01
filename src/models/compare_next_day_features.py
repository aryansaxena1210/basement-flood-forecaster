"""Compare next-day models using forecast-time-safe feature groups.

Run from the project root with:
    python -m src.models.compare_next_day_features

The comparison uses Dataset D's simulated next-day rain forecast. It does not
use actual target-day rain or the full day's rain on the prediction date.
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
DEFAULT_INPUT = (
    PROCESSED
    / "extra-features"
    / "dataset_d_next_day_forecast_with_extra_features.csv"
)
FEATURE_SETS = {
    "calendar": ["month", "day_of_year"],
    "forecast_rain": ["month", "day_of_year", "rain_tomorrow_forecast_in"],
    "recent_rain": [
        "month",
        "day_of_year",
        "rain_yesterday_in",
        "rain_tomorrow_forecast_in",
    ],
    "rain_and_complaints": [
        "month",
        "day_of_year",
        "rain_yesterday_in",
        "rain_tomorrow_forecast_in",
        "complaints_yesterday",
    ],
    "today_rain_retrospective": [
        "month",
        "day_of_year",
        "rain_yesterday_in",
        "rain_tomorrow_forecast_in",
        "complaints_yesterday",
        "rain_today_in",
    ],
    "today_weather_retrospective": [
        "month",
        "day_of_year",
        "rain_yesterday_in",
        "rain_tomorrow_forecast_in",
        "complaints_yesterday",
        "tmax_f",
        "tmin_f",
        "wind_mph",
        "snow_in",
        "snow_depth_in",
        "thunderstorm",
        "humidity_pct",
    ],
    "today_rain_and_weather_retrospective": [
        "month",
        "day_of_year",
        "rain_yesterday_in",
        "rain_tomorrow_forecast_in",
        "complaints_yesterday",
        "rain_today_in",
        "tmax_f",
        "tmin_f",
        "wind_mph",
        "snow_in",
        "snow_depth_in",
        "thunderstorm",
        "humidity_pct",
    ],
}
TEST_START_YEAR = 2020
FLOOD_FLAG_THRESHOLD = 100


class SeasonalMedian:
    """Predict the training-set median complaint count for each target month."""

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


def load_dataset(path: Path) -> pd.DataFrame:
    """Read Dataset D and check its dates and forecast-time inputs."""
    required = {
        "prediction_date",
        "target_date",
        "rain_yesterday_in",
        "rain_today_in",
        "rain_tomorrow_forecast_in",
        "complaints_yesterday",
        "complaints_tomorrow",
        "is_spike_tomorrow",
        "tmax_f",
        "tmin_f",
        "wind_mph",
        "snow_in",
        "snow_depth_in",
        "thunderstorm",
        "humidity_pct",
    }
    if not path.is_file():
        raise FileNotFoundError(f"Dataset D not found: {path}")

    data = pd.read_csv(path)
    missing_columns = required.difference(data.columns)
    if missing_columns:
        raise ValueError(
            "Dataset D is missing required columns: "
            + ", ".join(sorted(missing_columns))
        )
    data["prediction_date"] = pd.to_datetime(
        data["prediction_date"], errors="coerce"
    )
    data["target_date"] = pd.to_datetime(data["target_date"], errors="coerce")
    if data.empty:
        raise ValueError("Dataset D has no rows.")
    if data[["prediction_date", "target_date"]].isna().any().any():
        raise ValueError("Dataset D contains a missing prediction or target date.")
    if data["prediction_date"].duplicated().any() or data["target_date"].duplicated().any():
        raise ValueError("Dataset D must have unique prediction and target dates.")
    if not data["prediction_date"].is_monotonic_increasing:
        raise ValueError("Dataset D must be in ascending prediction-date order.")
    if not (data["target_date"] == data["prediction_date"] + pd.Timedelta(days=1)).all():
        raise ValueError("Each Dataset D target date must be one day after its prediction date.")
    if data["target_date"].diff().dropna().ne(pd.Timedelta(days=1)).any():
        raise ValueError("Dataset D must have one row per consecutive target date.")

    numeric_columns = [
        "rain_yesterday_in",
        "rain_today_in",
        "rain_tomorrow_forecast_in",
        "complaints_yesterday",
        "complaints_tomorrow",
        "is_spike_tomorrow",
        "tmax_f",
        "tmin_f",
        "wind_mph",
        "snow_in",
        "snow_depth_in",
        "thunderstorm",
        "humidity_pct",
    ]
    for column in numeric_columns:
        data[column] = pd.to_numeric(data[column], errors="coerce")
    if data[numeric_columns].isna().any().any():
        raise ValueError("Dataset D has blank or invalid values needed for this comparison.")
    if not np.isfinite(data[numeric_columns].to_numpy(dtype=float)).all():
        raise ValueError("Dataset D contains non-finite numeric values.")
    if (
        data[["rain_yesterday_in", "rain_today_in", "rain_tomorrow_forecast_in"]]
        < 0
    ).any().any():
        raise ValueError("Rainfall values cannot be negative.")
    if (data["complaints_yesterday"] < 0).any() or (data["complaints_tomorrow"] < 0).any():
        raise ValueError("Complaint counts cannot be negative.")
    if (
        data[["complaints_yesterday", "complaints_tomorrow"]]
        .mod(1)
        .ne(0)
        .any()
        .any()
    ):
        raise ValueError("Complaint counts must be whole numbers.")
    if not data["is_spike_tomorrow"].isin((0, 1)).all():
        raise ValueError("is_spike_tomorrow must contain only 0 or 1.")

    data["month"] = data["target_date"].dt.month
    data["day_of_year"] = data["target_date"].dt.strftime("%j").astype(int)
    return data


def model_factories() -> dict[str, Callable[[], Any]]:
    """Return fresh model instances so each year has a new fit."""
    return {
        "seasonal_median": SeasonalMedian,
        "ridge": lambda: make_pipeline(StandardScaler(), Ridge(alpha=1.0)),
        "lasso": lambda: make_pipeline(
            StandardScaler(), Lasso(alpha=0.1, max_iter=20_000)
        ),
    }


def evaluate_feature_sets(data: pd.DataFrame) -> pd.DataFrame:
    """Use identical expanding-year splits to compare each feature set/model."""
    model_builders = model_factories()
    years = data["target_date"].dt.year
    test_years = sorted(year for year in years.unique() if year >= TEST_START_YEAR)
    if not test_years:
        raise ValueError(f"No test rows found for {TEST_START_YEAR} or later.")

    results: list[dict[str, float | int | str]] = []
    for feature_set, columns in FEATURE_SETS.items():
        for model_name, make_model in model_builders.items():
            actual_parts: list[np.ndarray] = []
            predicted_parts: list[np.ndarray] = []
            spike_parts: list[np.ndarray] = []

            for test_year in test_years:
                train_mask = years < test_year
                test_mask = years == test_year
                if not train_mask.any() or not test_mask.any():
                    continue

                model = make_model()
                model.fit(
                    data.loc[train_mask, columns],
                    data.loc[train_mask, "complaints_tomorrow"],
                )
                predicted = np.asarray(
                    model.predict(data.loc[test_mask, columns]), dtype=float
                )
                predicted_parts.append(np.maximum(predicted, 0.0))
                actual_parts.append(
                    data.loc[test_mask, "complaints_tomorrow"].to_numpy(dtype=float)
                )
                spike_parts.append(
                    data.loc[test_mask, "is_spike_tomorrow"].to_numpy(dtype=bool)
                )

            actual = np.concatenate(actual_parts)
            predicted = np.concatenate(predicted_parts)
            spikes = np.concatenate(spike_parts)
            error = predicted - actual
            results.append(
                {
                    "feature_set": feature_set,
                    "model": model_name,
                    "test_days": len(actual),
                    "mae": float(np.mean(np.abs(error))),
                    "rmse": float(np.sqrt(np.mean(error**2))),
                    "normal_day_mae": (
                        float(np.mean(np.abs(error[~spikes])))
                        if (~spikes).any()
                        else float("nan")
                    ),
                    "spike_day_mae": (
                        float(np.mean(np.abs(error[spikes]))) if spikes.any() else float("nan")
                    ),
                    "spike_day_recall": (
                        float(np.mean(predicted[spikes] >= FLOOD_FLAG_THRESHOLD))
                        if spikes.any()
                        else float("nan")
                    ),
                }
            )

    return pd.DataFrame(results).sort_values(["feature_set", "model"]).reset_index(drop=True)


def main() -> None:
    data = load_dataset(DEFAULT_INPUT)
    results = evaluate_feature_sets(data)
    print(f"Dataset D rows: {len(data)}")
    print(
        "Test target dates: "
        f"{data.loc[data['target_date'].dt.year >= TEST_START_YEAR, 'target_date'].min().date()} "
        "through "
        f"{data['target_date'].max().date()}"
    )
    print("Scores use expanding year-based splits; Dataset D's forecast rain is simulated.")
    print("Feature sets using today's observed weather are retrospective, not live forecasts.")
    print(results.round(2).to_string(index=False))


if __name__ == "__main__":
    main()

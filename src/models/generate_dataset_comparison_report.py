"""Generate result tables, graphs, and a Markdown report for datasets B-D.

Run from the project root with:
    python -m src.models.generate_dataset_comparison_report
"""

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

from src.models.compare_datasets_b_c import run_comparisons as compare_b_and_c
from src.models.compare_next_day_features import (
    DEFAULT_INPUT as DATASET_D_INPUT,
    evaluate_feature_sets as evaluate_d,
    load_dataset as load_d,
)


PROJECT_ROOT = Path(__file__).resolve().parents[2]
REPORTS_DIR = PROJECT_ROOT / "reports"
FIGURES_DIR = REPORTS_DIR / "figures"
RESULTS_CSV = REPORTS_DIR / "dataset_comparison_results.csv"
REPORT_FILE = REPORTS_DIR / "dataset_comparison.md"
MODEL_COLORS = {
    "seasonal_median": "#7f8c8d",
    "ridge": "#2980b9",
    "lasso": "#e67e22",
}
DATASET_TITLES = {
    "B": "Dataset B: one-day complaint counts",
    "C1": "Dataset C1: three-day complaint totals",
    "C2": "Dataset C2: three-day complaint totals",
    "D": "Dataset D: next-day complaint counts",
}


def collect_results() -> pd.DataFrame:
    """Run each dataset's expanding-year model comparisons."""
    results = compare_b_and_c()
    data_d = load_d(DATASET_D_INPUT)
    results_d = evaluate_d(data_d).rename(columns={"test_days": "test_rows"})
    results_d.insert(0, "dataset", "D")
    return pd.concat([results, results_d], ignore_index=True, sort=False)


def plot_dataset(results: pd.DataFrame, dataset: str, metric: str) -> Path:
    """Save a horizontal bar chart for one dataset and metric."""
    subset = results.loc[results["dataset"] == dataset].copy()
    subset["label"] = subset["feature_set"] + " | " + subset["model"]
    subset = subset.sort_values(["feature_set", "model"], ascending=[True, False])

    height = max(4.5, len(subset) * 0.38)
    figure, axis = plt.subplots(figsize=(12, height))
    colors = [MODEL_COLORS[model] for model in subset["model"]]
    axis.barh(subset["label"], subset[metric], color=colors)
    axis.set_xlabel(
        "Mean absolute error (complaints)"
        if metric == "mae"
        else "Root mean squared error (complaints)"
    )
    axis.set_title(f"{DATASET_TITLES[dataset]} — {metric.upper()}")
    axis.grid(axis="x", alpha=0.25)
    axis.set_axisbelow(True)
    handles = [
        plt.Rectangle((0, 0), 1, 1, color=color, label=model.replace("_", " "))
        for model, color in MODEL_COLORS.items()
    ]
    axis.legend(handles=handles, loc="lower right")
    figure.tight_layout()

    output = FIGURES_DIR / f"dataset_{dataset.lower()}_{metric}.png"
    figure.savefig(output, dpi=160)
    plt.close(figure)
    return output


def format_table(rows: pd.DataFrame) -> str:
    columns = ["feature_set", "model", "test_rows", "mae", "rmse"]
    formatted = rows[columns].copy()
    formatted["mae"] = formatted["mae"].map(lambda value: f"{value:.2f}")
    formatted["rmse"] = formatted["rmse"].map(lambda value: f"{value:.2f}")
    headers = {
        "feature_set": "Feature set",
        "model": "Model",
        "test_rows": "Test rows",
        "mae": "MAE",
        "rmse": "RMSE",
    }
    formatted = formatted.rename(columns=headers)
    names = list(formatted.columns)
    lines = [
        "| " + " | ".join(names) + " |",
        "| " + " | ".join("---" for _ in names) + " |",
    ]
    lines.extend(
        "| " + " | ".join(str(value) for value in row) + " |"
        for row in formatted.itertuples(index=False, name=None)
    )
    return "\n".join(lines)


def write_report(results: pd.DataFrame) -> None:
    """Write all result tables and chart links into one report."""
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    results.to_csv(RESULTS_CSV, index=False, float_format="%.4f")
    d_results = results.loc[results["dataset"] == "D"]
    d_forecast = d_results.loc[
        (d_results["feature_set"] == "rain_and_complaints")
        & d_results["model"].isin(["lasso", "ridge"])
    ].sort_values("mae").iloc[0]
    d_today = d_results.loc[
        (d_results["feature_set"] == "today_rain_retrospective")
        & d_results["model"].isin(["lasso", "ridge"])
    ].sort_values("mae").iloc[0]
    d_weather = d_results.loc[
        (d_results["feature_set"] == "today_rain_and_weather_retrospective")
        & d_results["model"].isin(["lasso", "ridge"])
    ].sort_values("rmse").iloc[0]
    b_results = results.loc[results["dataset"] == "B"]
    b_lasso = b_results.loc[
        (b_results["feature_set"] == "prior_rain")
        & (b_results["model"] == "lasso")
    ].iloc[0]
    b_baseline = b_results.loc[
        (b_results["feature_set"] == "prior_rain")
        & (b_results["model"] == "seasonal_median")
    ].iloc[0]

    sections = [
        "# Dataset and Feature-Set Model Comparison",
        "",
        "This report compares seasonal-median, Ridge, and Lasso models using",
        "expanding year-based tests. Each test year is predicted using only",
        "earlier years. 2019 is training-only. Scores across datasets with",
        "different targets should not be compared directly.",
        "",
        "MAE is the average absolute error in complaints. RMSE gives larger",
        "misses extra weight. Lower scores are better.",
        "",
        "## Important timing note",
        "",
        "Dataset D's simulated tomorrow-rain forecast is the forecast-like input.",
        "Its feature sets that include `rain_today_in` or the extra weather",
        "columns use completed observed weather for the prediction date. Those",
        "are retrospective comparisons, not inputs available in full at forecast",
        "time. Dataset B same-day rain/weather and C1/C2 window weather are also",
        "observed values; C1/C2 describe three-day totals, not next-day forecasts.",
        "Dataset C2 uses rainfall from the same three-day window as its target.",
        "",
        "## Main results",
        "",
        f"- **Dataset D, forecast-time inputs:** {d_forecast['model']} with "
        f"`rain_and_complaints` had MAE {d_forecast['mae']:.2f} and RMSE "
        f"{d_forecast['rmse']:.2f}.",
        f"- **Dataset D, today's observed rain added:** the best MAE was "
        f"{d_today['mae']:.2f} ({d_today['model']}); this is higher than the "
        f"forecast-time result above. Its lower RMSE in this test reflects "
        f"fewer very large misses, but the input is retrospective.",
        f"- **Dataset D, all observed weather added:** the lowest RMSE was "
        f"{d_weather['rmse']:.2f} ({d_weather['model']}), but this also uses "
        f"completed prediction-day weather and is not a live forecast result.",
        f"- **Dataset B:** prior-rain Lasso MAE was {b_lasso['mae']:.2f}, versus "
        f"{b_baseline['mae']:.2f} for the seasonal baseline. Lasso's RMSE was "
        f"{b_lasso['rmse']:.2f} versus {b_baseline['rmse']:.2f}, showing a "
        f"trade-off between typical and very large errors.",
        "- **Datasets C1/C2:** the seasonal baseline had lower MAE than the "
        "rain-based models; Ridge/Lasso generally had lower RMSE. These are "
        "three-day totals, not next-day counts.",
        "",
        "## Results and graphs",
        "",
    ]

    for dataset in ("B", "C1", "C2", "D"):
        subset = results.loc[results["dataset"] == dataset].sort_values(
            ["feature_set", "model"]
        )
        mae_image = plot_dataset(results, dataset, "mae")
        rmse_image = plot_dataset(results, dataset, "rmse")
        mae_link = mae_image.relative_to(REPORTS_DIR).as_posix()
        rmse_link = rmse_image.relative_to(REPORTS_DIR).as_posix()
        sections.extend(
            [
                f"### {DATASET_TITLES[dataset]}",
                "",
                format_table(subset),
                "",
                f"![{DATASET_TITLES[dataset]} MAE]({mae_link})",
                "",
                f"![{DATASET_TITLES[dataset]} RMSE]({rmse_link})",
                "",
            ]
        )

    sections.extend(
        [
            "## How to read the results",
            "",
            "- Dataset B predicts one day's complaint count. `prior_rain` is the",
            "  forecast-relevant version; same-day observations are retrospective.",
            "- Datasets C1 and C2 predict three-day complaint totals. Their rows",
            "  overlap, so the evaluation keeps each three-day window within one",
            "  train or test year.",
            "- Dataset D predicts next-day complaints. Compare its forecast-safe",
            "  feature sets separately from its retrospective weather feature sets.",
            "- These are exploratory model comparisons, not the team's final",
            "  event-level evaluation. Dataset D rain forecasts are simulated.",
            "",
            f"Machine-readable results: [{RESULTS_CSV.name}]({RESULTS_CSV.name}).",
            "",
        ]
    )
    REPORT_FILE.write_text("\n".join(sections), encoding="utf-8")


def main() -> None:
    results = collect_results()
    write_report(results)
    print(f"Wrote {REPORT_FILE}")
    print(f"Wrote {RESULTS_CSV}")
    print(f"Wrote figures to {FIGURES_DIR}")
    print(results.round(2).to_string(index=False))


if __name__ == "__main__":
    main()

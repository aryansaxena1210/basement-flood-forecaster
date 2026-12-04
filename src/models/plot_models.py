"""Figures for reports/models.md -> reports/figures/models_*.png.

    python -m src.models.plot_models

Predictions are out of sample: each year is predicted by a model trained only
on earlier years (src/models/evaluate.py).
"""
import warnings

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.features.build_features import REPO_ROOT, load_daily
from src.models.boosted import BEST_MODEL, make_model
from src.models.evaluate import SeasonalMedian, evaluate
from src.models.linear_eval import MODELS as LINEAR, p3_features

warnings.filterwarnings("ignore")

FIG_DIR = REPO_ROOT / "reports" / "figures"
REPORTS = REPO_ROOT / "reports"

# Reference palette (dataviz skill): slot 1 blue, slot 2 orange; neutral ink and chrome.
BLUE, ORANGE = "#257de0", "#f47230"
INK, INK2 = "#191919", "#666666"
GRAY = "#b3b3b3"         # baseline / context marks
GRID, AXIS = "#e7e7e7", "#c2c2c2"
RAIN = "#84b9f3"          # blue ramp step 250: rain bars, recessive

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 9, "axes.titlesize": 10.5,
    "axes.titleweight": "bold", "axes.titlelocation": "left", "axes.titlepad": 10,
    "axes.edgecolor": AXIS, "axes.linewidth": 0.8, "axes.labelcolor": INK2,
    "xtick.color": INK2, "ytick.color": INK2, "xtick.major.size": 0, "ytick.major.size": 0,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.axisbelow": True,
    "axes.spines.top": False, "axes.spines.right": False, "legend.frameon": False,
    "figure.dpi": 100, "savefig.dpi": 200, "savefig.bbox": "tight", "savefig.facecolor": "white",
})


def title_with_subtitle(ax, title, subtitle):
    ax.set_title(title, pad=26)
    ax.text(0, 1.025, subtitle, transform=ax.transAxes, color=INK2, fontsize=8.5, va="bottom")


def lgbm_factory():
    p = {k: BEST_MODEL[k] for k in ("max_depth", "n_estimators", "learning_rate", "min_child")}
    return make_model("lgbm", "poisson", **p)


def run_models():
    base = evaluate(SeasonalMedian, name="seasonal")
    lgbm = evaluate(lgbm_factory(), complaint_lag=2, name="lgbm")
    lasso = evaluate(LINEAR["lasso"], features=p3_features(), name="lasso")
    return base, lgbm, lasso


def fig_tradeoff():
    """Holdout: floods seen coming vs false alarms, one dot per model."""
    b = pd.read_csv(REPORTS / "boosted_final.csv")
    l = pd.read_csv(REPORTS / "linear_eval.csv")
    b = b[b.split == "holdout_2025_2026"].set_index("model")
    l = l[l.split == "holdout_2025_2026"]
    pts = [  # label, row, color, text offset (points)
        ("Seasonal median", b.loc["seasonal_median"], GRAY, (8, 4)),
        ("XGB squared (most floods)", b.loc["most_floods"], GRAY, (8, -10)),
        ("XGB squared (lowest tuning MAE)", b.loc["lowest_error"], GRAY, (-8, 4)),
        ("LightGBM Poisson (chosen)", b.loc["fewest_alarms"], BLUE, (0, 10)),
        ("Lasso, Person 3's inputs", l[(l.model == "lasso") & (l.inputs == "p3_inputs")].iloc[0], ORANGE, (9, -3)),
        ("Ridge, Person 3's inputs", l[(l.model == "ridge") & (l.inputs == "p3_inputs")].iloc[0], GRAY, (8, -10)),
        ("Lasso, shared inputs", l[(l.model == "lasso") & (l.inputs == "shared_inputs")].iloc[0], GRAY, (-8, 6)),
    ]
    fig, ax = plt.subplots(figsize=(7.2, 4.3))
    for label, row, color, off in pts:
        emph = color != GRAY
        ax.scatter(row.false_alarms, row.onset, s=90 if emph else 60, color=color,
                   edgecolor="white", linewidth=2, zorder=3 if emph else 2)
        ha = "center" if off[0] == 0 else ("right" if off[0] < 0 else "left")
        va = "bottom" if off[0] == 0 else "center"
        ax.annotate(f"{label}\nMAE {row.mae:.1f}", (row.false_alarms, row.onset), xytext=off,
                    textcoords="offset points", ha=ha, va=va, fontsize=8.5,
                    color=INK if emph else INK2, fontweight="bold" if emph else "normal")
    ax.set_xlim(-1, 22.5)
    ax.set_ylim(-0.8, 13)
    ax.set_xlabel("False alarms, 2025–2026 (fewer is better)")
    ax.set_ylabel("Floods seen coming (of 13)")
    title_with_subtitle(ax, "Holdout 2025–2026: catching floods costs false alarms",
                        "Each dot is one model scored on years it never saw. Up and to the left is better.")
    fig.savefig(FIG_DIR / "models_holdout_tradeoff.png")
    plt.close(fig)


METRIC_MODELS = [  # (label, source, model key, inputs, color); top to bottom
    ("Seasonal median", "boosted", "seasonal_median", None, GRAY),
    ("XGB squared (most floods)", "boosted", "most_floods", None, GRAY),
    ("XGB squared (lowest tuning MAE)", "boosted", "lowest_error", None, GRAY),
    ("LightGBM Poisson (chosen)", "boosted", "fewest_alarms", None, BLUE),
    ("Ridge, Person 3's inputs", "linear", "ridge", "p3_inputs", GRAY),
    ("Lasso, Person 3's inputs", "linear", "lasso", "p3_inputs", ORANGE),
    ("Lasso, shared inputs", "linear", "lasso", "shared_inputs", GRAY),
]


def fig_metric(metric):
    """Horizontal bars of one metric per model: holdout and all test years, shared scale."""
    b = pd.read_csv(REPORTS / "boosted_final.csv")
    l = pd.read_csv(REPORTS / "linear_eval.csv")
    splits = [("holdout_2025_2026", "Holdout 2025–2026 (clean test)"),
              ("all_2020_2026", "All test years 2020–2026")]
    name = {"mae": "Mean absolute error", "rmse": "Root mean squared error"}[metric]
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.2), sharey=True, gridspec_kw={"wspace": 0.08})
    labels = [m[0] for m in METRIC_MODELS][::-1]
    top = 0
    for ax, (split, title) in zip(axes, splits):
        vals, colors = [], []
        for label, src, key, inputs, color in METRIC_MODELS[::-1]:
            if src == "boosted":
                row = b[(b.split == split) & (b.model == key)]
            else:
                row = l[(l.split == split) & (l.model == key) & (l.inputs == inputs)]
            vals.append(float(row[metric].iloc[0]))
            colors.append(color)
        y = np.arange(len(vals))
        ax.barh(y, vals, height=0.62, color=colors)
        base_val = vals[labels.index("Seasonal median")]
        ax.axvline(base_val, color=INK2, linewidth=0.9, zorder=3)
        ax.text(base_val, len(vals) - 0.35, " baseline", color=INK2, fontsize=7.5, va="bottom")
        for yi, v, c in zip(y, vals, colors):
            ax.text(v + max(vals) * 0.012, yi, f"{v:.1f}", va="center", fontsize=8, zorder=4,
                    color=INK, fontweight="bold" if c != GRAY else "normal",
                    bbox=dict(facecolor="white", edgecolor="none", pad=1.2))
        ax.set_title(title, fontsize=9.5, pad=14)
        ax.grid(axis="y", visible=False)
        top = max(top, max(vals))
    for ax in axes:
        ax.set_xlim(0, top * 1.14)
        ax.set_xlabel(f"{name} (complaints/day)")
    axes[0].set_yticks(np.arange(len(labels)), labels)
    for t, (label, *_rest, color) in zip(axes[0].get_yticklabels(), METRIC_MODELS[::-1]):
        if color != GRAY:
            t.set_color(INK)
            t.set_fontweight("bold")
    fig.suptitle(f"{metric.upper()} by model (lower is better)", x=0.125, ha="left",
                 fontsize=10.5, fontweight="bold", y=1.03)
    fig.text(0.125, -0.06, "Person 3's inputs include simulated forecast rain; the others use observed rain. "
             "2020–2024 were used for tuning, so only the holdout is a clean test.", color=INK2, fontsize=7.5)
    fig.savefig(FIG_DIR / f"models_{metric}.png")
    plt.close(fig)


def fig_mae_by_year(base, lgbm):
    years = [y for y in base.per_year.index if y != "all"]
    bm = base.per_year.loc[years, "mae"].astype(float).to_numpy()
    lm = lgbm.per_year.loc[years, "mae"].astype(float).to_numpy()
    x = np.arange(len(years))
    w = 0.36
    fig, ax = plt.subplots(figsize=(7.2, 3.8))
    ax.axvspan(4.5, 6.5, color="#f4f4f4", zorder=0, linewidth=0)
    ax.bar(x - w / 2 - 0.01, bm, w, color=GRAY, label="Seasonal median")
    ax.bar(x + w / 2 + 0.01, lm, w, color=BLUE, label="LightGBM Poisson")
    for xi, v in zip(x, lm):
        ax.text(xi + w / 2 + 0.01, v + 0.8, f"{v:.1f}", ha="center", va="bottom", fontsize=7.5, color=INK)
    ax.set_xticks(x, [str(y) + ("*" if y == 2026 else "") for y in years])
    ax.grid(axis="x", visible=False)
    ax.set_ylabel("Mean absolute error (complaints/day)")
    ax.set_title("Lower error than the baseline in every year but 2024")
    ax.text(5.5, max(bm) * 1.04, "holdout", ha="center", color=INK2, fontsize=8.5)
    ax.set_ylim(0, max(bm) * 1.12)
    ax.legend(loc="upper left", ncol=2)
    ax.text(1.0, -0.13, "*2026 through Oct 20. 2020–2024 were used for tuning.", transform=ax.transAxes,
            ha="right", color=INK2, fontsize=7.5)
    fig.savefig(FIG_DIR / "models_mae_by_year.png")
    plt.close(fig)


def fig_holdout_series(lgbm, lasso, daily):
    windows = [("Summer 2025", "2025-07-10", "2025-09-10"), ("Summer 2026", "2026-06-20", "2026-08-15")]
    fig, axes = plt.subplots(2, 2, figsize=(10, 5.2), sharey="row",
                             gridspec_kw={"height_ratios": [3.2, 1], "hspace": 0.12, "wspace": 0.06})
    for col, (title, a, b) in enumerate(windows):
        ax, rx = axes[0, col], axes[1, col]
        actual = daily.loc[a:b, "complaint_count"].clip(lower=1)
        ax.axhline(100, color=AXIS, linewidth=0.9, zorder=1)
        ax.plot(actual.index, actual, color=INK, linewidth=2, label="Actual", zorder=4)
        ax.plot(lgbm.predictions.loc[a:b].index, lgbm.predictions.loc[a:b, "predicted"].clip(lower=1),
                color=BLUE, linewidth=2, label="LightGBM Poisson (chosen)", zorder=3)
        ax.plot(lasso.predictions.loc[a:b].index, lasso.predictions.loc[a:b, "predicted"].clip(lower=1),
                color=ORANGE, linewidth=1.6, label="Lasso, Person 3's inputs", zorder=2)
        ax.set_yscale("log")
        ax.set_ylim(1, 6000)
        ax.set_yticks([1, 10, 100, 1000])
        ax.set_yticklabels(["1", "10", "100", "1,000"])
        ax.minorticks_off()
        ax.set_title(title)
        ax.tick_params(labelbottom=False)
        pk = actual.idxmax()
        ax.annotate(f"{pk:%b %-d}: {int(actual.max()):,}", (pk, actual.max()), xytext=(6, 2),
                    textcoords="offset points", fontsize=8, color=INK)
        if col == 0:
            ax.set_ylabel("Complaints per day (log scale)")
        else:
            ax.text(pd.Timestamp("2026-07-10"), 112, "flood cutoff (100)", color=INK2, fontsize=7.5, va="bottom")
        rain = daily.loc[a:b, "prcp_in"]
        rx.bar(rain.index, rain, width=0.8, color=RAIN)
        rx.set_ylim(0, 3.6)
        rx.grid(axis="x", visible=False)
        rx.xaxis.set_major_locator(matplotlib.dates.DayLocator(bymonthday=[1, 15]))
        rx.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%b %-d"))
        if col == 0:
            rx.set_ylabel("Rain (in)")
    axes[0, 0].legend(loc="upper left", ncol=3, fontsize=8.5, bbox_to_anchor=(0, 1.22))
    fig.text(0.125, -0.04, "Out-of-sample predictions: each year is predicted by a model trained on earlier years.\n"
             "Aug 17, 2025 was missed: the airports recorded about 1.6 in, while 4–6 in fell elsewhere in the city.",
             color=INK2, fontsize=7.5, linespacing=1.5)
    fig.savefig(FIG_DIR / "models_holdout_series.png")
    plt.close(fig)


def fig_flood_peaks(lgbm):
    ev = lgbm.events.copy()
    fig, ax = plt.subplots(figsize=(7.2, 4.6))
    ax.axhline(100, color=AXIS, linewidth=0.9)
    ax.plot([90, 5000], [90, 5000], color=GRID, linewidth=1.2, zorder=1)
    ax.text(5900, 108, "flood cutoff: seen coming if above", color=INK2, fontsize=7.5, va="bottom", ha="right")
    seen, missed = ev[ev.onset], ev[~ev.onset]
    ax.scatter(missed.peak_count, missed.max_pred_near_start.clip(lower=3), s=np.where(missed.big, 80, 40),
               color=GRAY, edgecolor="white", linewidth=1.5, label=f"Missed ({len(missed)})", zorder=2)
    ax.scatter(seen.peak_count, seen.max_pred_near_start, s=np.where(seen.big, 80, 40),
               color=BLUE, edgecolor="white", linewidth=1.5, label=f"Seen coming ({len(seen)})", zorder=3)
    for _, e in ev[ev.big].iterrows():
        y = max(e.max_pred_near_start, 3)
        note = " (gauge miss)" if not e.onset else ""
        ax.annotate(f"{pd.Timestamp(e.peak_date):%b %Y}{note}", (e.peak_count, y), xytext=(7, 0),
                    textcoords="offset points", va="center", fontsize=8, color=INK if e.onset else INK2)
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlim(90, 6000)
    ax.set_ylim(3, 6000)
    ax.set_xticks([100, 300, 1000, 3000])
    ax.set_xticklabels(["100", "300", "1,000", "3,000"])
    ax.set_yticks([10, 100, 1000])
    ax.set_yticklabels(["10", "100", "1,000"])
    ax.set_xlabel("Actual complaints on the flood's peak day (log)")
    ax.set_ylabel("Highest prediction near the flood's start (log)")
    ax.minorticks_off()
    title_with_subtitle(ax, "Floods seen coming are still predicted far too small",
                        "All 28 floods, 2020–2026, chosen model. Larger dots: big floods (500+ at peak).")
    ax.legend(loc="upper left")
    # Label the diagonal at its on-screen angle.
    fig.canvas.draw()
    (x0, y0), (x1, y1) = ax.transData.transform([(1500, 1500), (3000, 3000)])
    ax.text(1500, 1700, "prediction = actual", color=INK2, fontsize=7.5, ha="center", va="bottom",
            rotation=np.degrees(np.arctan2(y1 - y0, x1 - x0)), rotation_mode="anchor")
    fig.savefig(FIG_DIR / "models_flood_peaks.png")
    plt.close(fig)


def main():
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    daily = load_daily()
    base, lgbm, lasso = run_models()
    fig_tradeoff()
    fig_metric("mae")
    fig_metric("rmse")
    fig_mae_by_year(base, lgbm)
    fig_holdout_series(lgbm, lasso, daily)
    fig_flood_peaks(lgbm)
    print("wrote", sorted(p.name for p in FIG_DIR.glob("models_*.png")))


if __name__ == "__main__":
    main()

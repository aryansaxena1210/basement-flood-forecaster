# Model Results

Person 4. Scoring rules: [`docs/evaluation.md`](../docs/evaluation.md). Using the saved model: [`docs/model_interface.md`](../docs/model_interface.md).

## Summary

- **Chosen model: LightGBM with a Poisson objective**, using rain over the last 1/3/7/14 days, month, day of year, and the newest complete day's 311 count. There's one model for tomorrow and one for the day after.
- **It beats the seasonal baseline on the untouched 2025–2026 holdout:** MAE 30.3 vs. 33.5. It sees 6 of 13 floods coming with 5 false alarms; the baseline sees none.
- **Across 2020–2026 it beats the baseline in every year except 2024** (a quiet year with one borderline flood). It sees 4 of 6 big floods coming. Both misses are storms the airport rain gauges didn't fully record.
- **Person 3's Lasso is a close alternative.** It has about the same holdout MAE (29.6), a lower RMSE (164 vs. 177, because it misses big peaks by less), and catches more floods (9 of 13). But it has more than twice the false alarms (12) and larger errors on normal days. We kept LightGBM because false alarms mean paying for staff that isn't needed.
- **Small floods are the weak spot:** 7 of 22 seen coming across all years.

## Setup

- **Target:** the day's count of 311 "Water in Basement" complaints (duplicates removed), from `data/processed/daily.csv` (2019-03-01 to 2026-10-20).
- **Inputs:** rain totals ending on the target day, calendar, and optionally the complaint count 2 or 3 days earlier (see the evaluation doc for why it can't be newer). Training uses rain that fell, not forecasts.
- **Split:** by year, training on all earlier years. Settings were **tuned on the 2020–2024 test years only**. **2025–2026 were scored once, after the finalists were fixed.** Picking settings on the years you report makes a model look better than it is. The holdout is the honest number.
- **Scores:** MAE/RMSE, MAE on normal and flood days separately, *floods seen coming* (a prediction of at least 100 within a day of the flood's first day), *floods caught* (the same rule around the peak), and *false alarms* (groups of flagged days away from any flood). There are 28 floods in 2020–2026, 6 of them big (500+ at the peak). 15 are in the validation years and 13 in the holdout.

## What was tried

| | Options |
| --- | --- |
| Library | XGBoost, LightGBM |
| Objective | squared error on counts; Poisson (count data, where the spread grows with the level); log target (fit log(1+count)) |
| Inputs | rain + calendar only; plus complaints 2 days back; plus complaints 3 days back |
| Settings | tree depth 3 or 5; 300 trees at learning rate 0.05 or 600 at 0.02; minimum leaf size 1 or 10 |

That's 144 combinations in all (`reports/boosted_grid.csv`). Person 3's Ridge and Lasso (scaled inputs, alpha 1.0 and 0.1) were scored with the same tool, both on his Dataset D inputs and on ours (`reports/linear_eval.csv`).

## Tuning results (validation, 2020–2024)

| Model | MAE | MAE, normal days | Seen coming (of 15) | False alarms |
| --- | --- | --- | --- | --- |
| Seasonal median | 16.6 | 6.0 | 0 | 0 |
| XGB, squared, rain only | 14.8 | 6.3 | 5 | 3 |
| XGB, squared, lag 2 | **13.8** | 6.0 | 5 | 3 |
| XGB, squared, lag 2, leaf size 10 | 14.7 | 6.5 | **6** | 2 |
| **LGBM, Poisson, lag 2** | 14.4 | 5.7 | 5 | **1** |
| XGB, log target, lag 2 | 14.0 | 5.5 | 2 | 1 |
| Lasso, Person 3's inputs | 15.4 | 8.1 | 3 | 8 |

What we learned:

- **Every boosted model beats the baseline.**
- **The objective trades floods caught for false alarms.** Squared error flags the most floods but also overshoots. Poisson and log target are steadier but damp spikes. Log target damps them so much that it catches only 2.
- **The complaint lag mostly helps after a flood starts, not before.** It cuts MAE (14.8 → 13.8) without changing how many floods are seen coming. Most of its value is the days after a big flood, when complaints stay high with no rain (July 3, 2023: 1,353 complaints, 0 in).

We took three finalists to the holdout, one per goal: most floods seen coming, fewest false alarms, lowest MAE.

## Holdout results (2025–2026)

| Model | Inputs | MAE | MAE, normal days | RMSE | Seen coming (of 13) | False alarms |
| --- | --- | --- | --- | --- | --- | --- |
| Seasonal median | – | 33.5 | 9.4 | 185.8 | 0 | 0 |
| XGB, squared (most floods) | lag 2 | 34.1 | 13.8 | 176.4 | 6 | 10 |
| XGB, squared (lowest MAE) | lag 2 | 35.1 | 13.2 | 182.8 | **8** | 10 |
| **LGBM, Poisson (fewest alarms)** | lag 2 | 30.3 | **9.1** | 177.4 | 6 | **5** |
| LGBM, Poisson, day-after model | lag 3 | 32.2 | 10.4 | 181.0 | 6 | 6 |
| Lasso (Person 3) | his inputs* | **29.6** | 13.6 | 164.1 | 9 | 12 |
| Ridge (Person 3) | his inputs* | 29.8 | 13.8 | 164.1 | 8 | 14 |
| Lasso (Person 3) | our inputs | 34.6 | 19.6 | 160.5 | 10 | 19 |

\*Person 3's inputs include Dataset D's simulated forecast rain, so they contain forecast error that our inputs don't. That makes his scores slightly pessimistic next to ours.

![MAE by model, holdout and all test years](figures/models_mae.png)

![RMSE by model, holdout and all test years](figures/models_rmse.png)

![Holdout trade-off: floods seen coming vs. false alarms](figures/models_holdout_tradeoff.png)

- **The squared-error models did worse than the baseline.** They predicted 915–990 complaints on days with about 170. That plus 10 false alarms each lost to "predict a normal day." They had looked best during tuning, which is why we kept a holdout.
- **On RMSE, LightGBM is not the best.** Lasso beats it on the holdout (164.1 vs. 177.4) and across all years (105.8 vs. 115.1), and across all years both squared-error XGBoost models do too (112.7, 114.2). RMSE squares each miss, so a handful of big flood days dominate it, and the Poisson model badly underpredicts big flood peaks (see *Flood by flood*). LightGBM wins on all-years MAE (18.6 vs. 19.2), normal-day error, and false alarms. Lasso wins on holdout MAE (narrowly, 29.6 vs. 30.3), RMSE, and floods caught.
- **The Poisson tomorrow model is the only boosted model that beats the baseline on every holdout error measure.** The day-after version is slightly worse than the baseline on normal days (10.4 vs. 9.4).
- **Lasso vs. LightGBM:** Lasso sees 3 more floods coming, but has 7 more false alarms and about 50% more error on normal days. During tuning, LightGBM was clearly better (MAE 14.4 vs. 15.4, 1 false alarm vs. 8). The holdout covers only two years, so the two are close. We chose LightGBM to avoid false alarms.
- **2025–2026 are harder years.** Normal days are busier (baseline normal-day MAE 9.4 vs. 6.0 in 2020–2024) and the floods are bigger. Compare models within a period, not across periods.

![Actual vs. predicted complaints, summers 2025 and 2026](figures/models_holdout_series.png)

LightGBM is steadier on ordinary days. Lasso jumps on most rain days, which gives it both more catches and more false alarms. Its big August 2025 spike arrives two days after the real peak: it's repeating the complaint lag, not forecasting the flood.

## Year by year (chosen model, 2020–2026)

| Year | Baseline MAE | Model MAE | Floods | Seen coming | False alarms |
| --- | --- | --- | --- | --- | --- |
| 2020 | 12.1 | 10.4 | 3 | 2 | 0 |
| 2021 | 7.4 | 6.0 | 2 | 2 | 0 |
| 2022 | 16.0 | 14.6 | 6 | 0 | 0 |
| 2023 | 41.0 | 33.8 | 3 | 1 | 0 |
| 2024 | 6.6 | 7.4 | 1 | 0 | 1 |
| 2025 | 46.1 | 41.1 | 7 | 2 | 2 |
| 2026* | 17.7 | 16.8 | 6 | 4 | 3 |
| **All** | **21.1** | **18.6** | **28** | **11** | **6** |

\*Through Oct 20. Note that years 2020–2024 here are the tuning years, so only 2025–2026 are a clean test.

![MAE by year, baseline vs. chosen model](figures/models_mae_by_year.png)

## Flood by flood

**Big floods (peak 500+): 4 of 6 seen coming.**

| Flood (peak) | Peak count | Highest prediction near start | Seen coming? |
| --- | --- | --- | --- |
| May 17, 2020 | 675 | 104 | yes |
| Sep 11, 2022 | 1,038 | 19 | **no** |
| Jul 5, 2023 | 2,004 | 219 | yes |
| Jul 26, 2025 | 677 | 137 | yes |
| Aug 17, 2025 | 3,653 | 21 | **no** |
| Jul 27, 2026 | 524 | 289 | yes |

Both misses come from the rain data, not the model. In Aug 2025 the airport gauges recorded about 1.6 in while news reports said 4–6 in (`docs/data_contract.md`). Sep 2022 is similar: the airports recorded 1.45 in, while parts of the city got 2–5 in (NWS, per Person 1's flood notes). No model can forecast a flood whose rain isn't in its inputs.

![Actual peak vs. highest prediction near each flood's start](figures/models_flood_peaks.png)

**Even when a big flood is seen coming, its size isn't.** The predicted size runs far below the real one: 219 predicted for a 2,004-complaint flood, 289 for 524. Treat the forecast as "a flood is likely," not as a staffing number for the peak day.

**Small floods: 7 of 22.** Most missed small floods had predictions of 20–70: higher than a normal day of about 8, but under the 100 cutoff. Several are winter events (Feb 2022, Jan 2025, Jan 2026) that are marked `yes` but may involve snowmelt or frozen ground. The model can't see either of those.

**False alarms: 6 episodes in 7 years,** all on days with elevated complaints (56–90 at most), meaning real rain events that stayed under 100. The worst was July 14–16, 2024: 293 predicted, 63 actual.

## The saved model

`models/best_model/`, trained on all of `daily.csv`, in two parts:

- **Tomorrow:** complaints from 2 days back.
- **The day after:** the same settings with complaints from 3 days back.

Both use yesterday's count, the newest complete one. Details and how the API calls it: [`docs/model_interface.md`](../docs/model_interface.md).

## Limitations

- **Real rain in, forecasts out.** Training and scoring use rain that fell. Live, the target day's rain (and today's) come from the NWS forecast, which is less exact and often under-predicts big storms. Person 1's forecast-error test measures the gap.
- **Rain gauges miss localized storms.** Two airports stand in for a whole city (Sep 2022, Aug 2025).
- **Few floods.** 13 in the holdout and 3 of them big. A difference of 1–2 floods between models is within noise.
- **The live complaint count is still settling.** Yesterday's 311 count keeps rising for a few days as late reports arrive, so the live lag input runs slightly low compared with training.
- **The flag cutoff (100) wasn't tuned.** A lower cutoff would catch more floods at the cost of more false alarms. That needs a team decision on what a false alarm costs.

## Not tried / future work

- **LightGBM on Person 3's input set** (target-day rain, rain 2 days back, lag), which suited the linear models well. We'd need a fresh holdout to judge it fairly, because the idea came from looking at the holdout.
- **Aryan's extra weather columns** (thunderstorm and humidity were the strongest). They would need forecasts live.
- **A separate "will there be a flood?" classifier** next to the count model, trained to catch small floods rather than predict counts.
- **Monotonic constraints** (more rain should never lower the prediction), to limit odd overshoots.

## Reproduce

```
python -m src.models.boosted grid      # tuning, ~1 min -> reports/boosted_grid.csv
python -m src.models.boosted final     # finalists on holdout -> reports/boosted_final*.csv
python -m src.models.linear_eval       # Person 3's Ridge/Lasso -> reports/linear_eval*.csv
python -m src.models.boosted save      # retrain + save models/best_model/
python -m src.models.plot_models       # figures -> reports/figures/models_*.png
```

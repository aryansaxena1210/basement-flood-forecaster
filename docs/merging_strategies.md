
# Rainfall and 311 Complaint Merging Strategies

## Source Data

Input: data/processed/daily.csv

The source contains one row per Chicago calendar day.

- date: Calendar date
- complaint_count: Daily basement flooding complaints
- prcp_in: Higher daily precipitation value from O'Hare or Midway
- is_spike: Complaint-based flood indicator, not a model input

## Dataset B: Daily Rainfall Lag Features

Output: data/processed/dataset_b_daily_lags.csv

Contains 2,791 daily observations.

Columns:
- date
- rainfall_today
- rainfall_1_day_ago
- rainfall_2_days_ago
- complaint_count

Purpose:
Examine relationships between daily complaints and rainfall
on the same day and previous two days.

Missing rainfall is preserved as blank.

## Dataset C1: One-Day Rainfall vs. Three-Day Complaints

Output: data/processed/dataset_c1_windows.csv

Contains 2,789 overlapping three-day windows.

- rainfall_1day_in: Rainfall on the starting date
- complaints_3days: Total complaints from the starting
  date through the following two days

Purpose:
Study whether a single day's rainfall is associated with
complaints reported over the next three days.

## Dataset C2: Three-Day Rainfall vs. Three-Day Complaints

Output: data/processed/dataset_c2_windows.csv

Contains 2,789 overlapping three-day windows.

- rainfall_3days_in: Total rainfall over three days
- complaints_3days: Total complaints over the same three days

Purpose:
Study the relationship between accumulated rainfall and
complaints during multiday periods.

## Dataset D: Next-Day Forecast View

Output: data/processed/dataset_d_next_day_forecast.csv

Contains 2,789 daily observations, one per prediction date.

Columns:
- prediction_date, target_date (the next day)
- rain_yesterday_in, rain_today_in
- rain_tomorrow_in: Rainfall that actually fell on the target date
- rain_tomorrow_forecast_in: Simulated forecast for the target date
- complaints_yesterday
- complaints_tomorrow: The prediction target
- is_spike_tomorrow: For scoring only, not a model input

Purpose:
Match a real next-day forecast, using only what is known on
the prediction date. complaints_yesterday shows when a flood
is still going on after the rain stops.

Past forecasts were not saved, so rain_tomorrow_forecast_in
adds random forecast-style errors to rain_tomorrow_in: amounts
off by about +/-50%, 15% of light-rain days (under 0.25 in)
missed, and 10% of dry days given 0.05 to 0.25 in. These
settings are assumptions, set at the top of the script and a
fixed seed gives the same values on every run.

Missing rainfall is preserved as blank.

## Important Limitations

1. C1 and C2 contain overlapping rolling windows,
   not independently identified heavy-rain events.
2. Complaint totals overlap between adjacent rows.
3. C2 includes observed rainfall from days after the
   starting date. This cannot be used as a predictor
   available at the starting date.
4. Future complaint counts are prediction targets,
   not information available at prediction time.
5. Dataset B's rainfall_today must only be used when
   that observation would actually be available.
6. These are experimental datasets. Dataset D has a preliminary next-day
   feature comparison. Dataset B and C1/C2 have preliminary exploratory model
   comparisons in `src/models/compare_datasets_b_c.py`.
7. Old weather forecasts were never saved. rain_tomorrow_in is
   a perfect forecast, so a model trained and tested on it will
   do somewhat worse live. rain_tomorrow_forecast_in
   approximates real forecast error, but its settings are
   assumptions, and its errors are symmetric (over and under
   equally likely). Real forecasts often under-predict the
   biggest storms. The forecast-error test measures the gap.
8. Dataset D's rain_today_in is the full day's total. At
   prediction time, part of today is still forecast.
9. Dataset D leaves out today's complaints, because the count
   is still incomplete when the forecast is made. If a model
   uses complaints_yesterday, the live forecast also needs
   recent 311 counts.

## Reproducing the Datasets

Run from the project root:

python3 src/data/build_dataset_b.py
python3 src/data/build_dataset_c.py
python3 src/data/build_dataset_d.py

All three scripts require data/processed/daily.csv.

## Next Steps

- Validate the full datasets
- Compare alternative rainfall windows
- Evaluate models using chronological train/test splits
- Coordinate feature selection and evaluation with Prince

## Exploratory Models for B, C1, and C2

Run from the project root:

```text
python -m src.models.compare_datasets_b_c
```

The script compares a seasonal-median baseline, Ridge, and Lasso with
expanding year-based train/test splits. For Dataset B it compares prior-rain
inputs with a separate retrospective version that also includes same-day rain.
For C1 and C2 it predicts their three-day complaint total. The C windows are
split so training windows end before the test year and test windows stay inside
that year; this keeps windows from sharing dates across the train/test
boundary.

These are not scores for one common forecasting task. Dataset B predicts one
day's complaints, while C1/C2 predict a three-day total. C1 uses the starting
day's actual rain, which is not fully known when that day starts. C2 uses rain
from the same three days as the target. Therefore, C1 and C2 scores describe
relationships using observed rain, not deployable forecast performance.

## Next-Day Model Comparison

Use Dataset D for next-day complaint-count model comparisons because each row
has one prediction date and the following day's complaint count as its target.
Do not compare its scores directly with C1 or C2: those predict a three-day
complaint total instead.

Run the next-day feature comparison from the project root:

```text
python -m src.models.compare_next_day_features
```

The script compares calendar-only inputs, forecast rain, recent rain,
complaints, and extra prediction-day weather. It uses the same expanding
year-by-year split for all models, with 2019 for training only and 2020 onward
for testing. `rain_today_in` and the extra weather columns are included only in
feature sets marked retrospective: these are completed observations for the
prediction day, not full-day values available when a live forecast is made.
The script never uses `rain_tomorrow_in` (actual future rain) or
`is_spike_tomorrow` as a model input.

Dataset B's two-days-before-target rainfall corresponds to Dataset D's
`rain_yesterday_in`; the other B rain values are not safe next-day inputs as
provided. C1 and C2 keep their three-day-total target and should be evaluated
as separate research questions, not mixed into this next-day comparison.

Dataset D's forecast rain is simulated because saved historical forecasts
were unavailable. Treat the results as an experiment on that simulation, not
as a guarantee of live forecast accuracy. `spike_day_recall` is a day-level
measure, not the event-level catch score from the project evaluator.

To generate one report with tables and MAE/RMSE graphs for datasets B, C1, C2,
and D, run:

```text
python -m src.models.generate_dataset_comparison_report
```

The report is written to `reports/dataset_comparison.md`; its CSV and graphs
are saved beside it and in `reports/figures/`.

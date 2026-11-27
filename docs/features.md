# Features for the Model

This file explains the columns made by `src/features/build_features.py`. The script reads `data/processed/daily.csv` (see
[`data_contract.md`](data_contract.md)) and writes
`data/processed/features.csv`.

## What each row means

Each row is for one date we want to predict. The model predicts how many
basement-water complaints will be made on that date. For example, tomorrow
and the day after tomorrow each get their own row.

The rain features use rainfall on the date being predicted and on the days
before it. For past dates, we use the recorded rain. For a future date, we use
the rain forecast for days covered by the forecast, along with recorded rain
for earlier days. Recorded rain is more accurate than a forecast, so results
using past data might just look better than the real forecasts will. We should probably keep this in mind when looking at model scores.

## Columns

| Column | Meaning | Use as model input? |
|---|---|---|
| `date` | Date the row predicts (`YYYY-MM-DD`) | No; keep for ordering and checking results |
| `rain_1d_in` | Rain on the date being predicted, in inches | Yes |
| `rain_3d_in` | Total rain over that date and the 2 days before it, in inches | Yes |
| `rain_7d_in` | Total rain over that date and the 6 days before it, in inches | Yes |
| `rain_14d_in` | Total rain over that date and the 13 days before it, in inches | Yes |
| `month` | Month of the date being predicted (1-12) | Yes |
| `day_of_year` | Day number in the year (1-366) | Yes |
| `complaint_count` | Complaints on the date (what the model predicts) | No |
| `is_spike` | Whether the date is part of a flood event; for checking results only | No |

`prcp_in` in `daily.csv` is already the daily rain amount in inches. The
feature script should add up those daily amounts for each rain window; (don't download or combine station data again).

## Missing rain and early dates

The daily file should have one row for every date, in order, with no gaps. If
any rain value in a window is missing, that window's total should be left
missing. Don't treat missing rain as 0. The first 13 dates will not have
enough earlier data to calculate a full 14-day total, so those values should
also be left missing. Keep these rows in the output; the model or scoring code can decide how to handle rows with missing inputs.

## Avoiding data leaks

- Only use the rain and calendar columns marked "Yes" as model inputs.
- Don't use `complaint_count` as an input; it is the answer the model is
  learning to predict.
- Don't use `is_spike` as an input. only for checking model results.
- Don't use information from dates after the date being predicted.
- Don't replace missing rain with 0.

If we change the column names, rain windows, or what date each row predicts,
update this file and let the people working on model evaluation and the API
know, since their code depends on these choices.
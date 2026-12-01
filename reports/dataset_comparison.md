# Dataset and Feature-Set Model Comparison

This report compares seasonal-median, Ridge, and Lasso models using
expanding year-based tests. Each test year is predicted using only
earlier years. 2019 is training-only. Scores across datasets with
different targets should not be compared directly.

MAE is the average absolute error in complaints. RMSE gives larger
misses extra weight. Lower scores are better.

## Important timing note

Dataset D's simulated tomorrow-rain forecast is the forecast-like input.
Its feature sets that include `rain_today_in` or the extra weather
columns use completed observed weather for the prediction date. Those
are retrospective comparisons, not inputs available in full at forecast
time. Dataset B same-day rain/weather and C1/C2 window weather are also
observed values; C1/C2 describe three-day totals, not next-day forecasts.
Dataset C2 uses rainfall from the same three-day window as its target.

## Main results

- **Dataset D, forecast-time inputs:** lasso with `rain_and_complaints` had MAE 19.16 and RMSE 105.78.
- **Dataset D, today's observed rain added:** the best MAE was 20.21 (lasso); this is higher than the forecast-time result above. Its lower RMSE in this test reflects fewer very large misses, but the input is retrospective.
- **Dataset D, all observed weather added:** the lowest RMSE was 102.54 (ridge), but this also uses completed prediction-day weather and is not a live forecast result.
- **Dataset B:** prior-rain Lasso MAE was 24.20, versus 21.06 for the seasonal baseline. Lasso's RMSE was 119.52 versus 124.62, showing a trade-off between typical and very large errors.
- **Datasets C1/C2:** the seasonal baseline had lower MAE than the rain-based models; Ridge/Lasso generally had lower RMSE. These are three-day totals, not next-day counts.

## Results and graphs

### Dataset B: one-day complaint counts

| Feature set | Model | Test rows | MAE | RMSE |
| --- | --- | --- | --- | --- |
| prior_rain | lasso | 2485 | 24.20 | 119.52 |
| prior_rain | ridge | 2485 | 24.44 | 119.56 |
| prior_rain | seasonal_median | 2485 | 21.06 | 124.62 |
| prior_rain_plus_today_weather_retrospective | lasso | 2485 | 25.38 | 118.78 |
| prior_rain_plus_today_weather_retrospective | ridge | 2485 | 25.51 | 118.82 |
| prior_rain_plus_today_weather_retrospective | seasonal_median | 2485 | 21.06 | 124.62 |
| rain_and_today_weather_retrospective | lasso | 2485 | 25.02 | 115.20 |
| rain_and_today_weather_retrospective | ridge | 2485 | 25.15 | 115.15 |
| rain_and_today_weather_retrospective | seasonal_median | 2485 | 21.06 | 124.62 |
| same_day_rain_retrospective | lasso | 2485 | 25.01 | 115.53 |
| same_day_rain_retrospective | ridge | 2485 | 25.06 | 115.48 |
| same_day_rain_retrospective | seasonal_median | 2485 | 21.06 | 124.62 |

![Dataset B: one-day complaint counts MAE](figures/dataset_b_mae.png)

![Dataset B: one-day complaint counts RMSE](figures/dataset_b_rmse.png)

### Dataset C1: three-day complaint totals

| Feature set | Model | Test rows | MAE | RMSE |
| --- | --- | --- | --- | --- |
| start_day_rain | lasso | 2471 | 68.74 | 308.81 |
| start_day_rain | ridge | 2471 | 68.80 | 308.86 |
| start_day_rain | seasonal_median | 2471 | 60.51 | 321.66 |
| start_rain_plus_window_weather_retrospective | lasso | 2471 | 73.23 | 307.19 |
| start_rain_plus_window_weather_retrospective | ridge | 2471 | 73.27 | 307.22 |
| start_rain_plus_window_weather_retrospective | seasonal_median | 2471 | 60.51 | 321.66 |

![Dataset C1: three-day complaint totals MAE](figures/dataset_c1_mae.png)

![Dataset C1: three-day complaint totals RMSE](figures/dataset_c1_rmse.png)

### Dataset C2: three-day complaint totals

| Feature set | Model | Test rows | MAE | RMSE |
| --- | --- | --- | --- | --- |
| rain_and_window_weather_association_only | lasso | 2471 | 71.12 | 300.71 |
| rain_and_window_weather_association_only | ridge | 2471 | 71.19 | 300.70 |
| rain_and_window_weather_association_only | seasonal_median | 2471 | 60.51 | 321.66 |
| same_window_rain_association_only | lasso | 2471 | 69.64 | 301.50 |
| same_window_rain_association_only | ridge | 2471 | 69.64 | 301.43 |
| same_window_rain_association_only | seasonal_median | 2471 | 60.51 | 321.66 |

![Dataset C2: three-day complaint totals MAE](figures/dataset_c2_mae.png)

![Dataset C2: three-day complaint totals RMSE](figures/dataset_c2_rmse.png)

### Dataset D: next-day complaint counts

| Feature set | Model | Test rows | MAE | RMSE |
| --- | --- | --- | --- | --- |
| calendar | lasso | 2485 | 25.31 | 123.80 |
| calendar | ridge | 2485 | 25.31 | 123.90 |
| calendar | seasonal_median | 2485 | 21.06 | 124.62 |
| forecast_rain | lasso | 2485 | 23.60 | 120.65 |
| forecast_rain | ridge | 2485 | 23.72 | 120.72 |
| forecast_rain | seasonal_median | 2485 | 21.06 | 124.62 |
| rain_and_complaints | lasso | 2485 | 19.16 | 105.78 |
| rain_and_complaints | ridge | 2485 | 19.28 | 105.79 |
| rain_and_complaints | seasonal_median | 2485 | 21.06 | 124.62 |
| recent_rain | lasso | 2485 | 23.75 | 119.79 |
| recent_rain | ridge | 2485 | 24.00 | 119.84 |
| recent_rain | seasonal_median | 2485 | 21.06 | 124.62 |
| today_rain_and_weather_retrospective | lasso | 2485 | 19.96 | 102.61 |
| today_rain_and_weather_retrospective | ridge | 2485 | 20.09 | 102.54 |
| today_rain_and_weather_retrospective | seasonal_median | 2485 | 21.06 | 124.62 |
| today_rain_retrospective | lasso | 2485 | 20.21 | 102.79 |
| today_rain_retrospective | ridge | 2485 | 20.28 | 102.73 |
| today_rain_retrospective | seasonal_median | 2485 | 21.06 | 124.62 |
| today_weather_retrospective | lasso | 2485 | 20.18 | 105.37 |
| today_weather_retrospective | ridge | 2485 | 20.31 | 105.36 |
| today_weather_retrospective | seasonal_median | 2485 | 21.06 | 124.62 |

![Dataset D: next-day complaint counts MAE](figures/dataset_d_mae.png)

![Dataset D: next-day complaint counts RMSE](figures/dataset_d_rmse.png)

## How to read the results

- Dataset B predicts one day's complaint count. `prior_rain` is the
  forecast-relevant version; same-day observations are retrospective.
- Datasets C1 and C2 predict three-day complaint totals. Their rows
  overlap, so the evaluation keeps each three-day window within one
  train or test year.
- Dataset D predicts next-day complaints. Compare its forecast-safe
  feature sets separately from its retrospective weather feature sets.
- These are exploratory model comparisons, not the team's final
  event-level evaluation. Dataset D rain forecasts are simulated.

Machine-readable results: [dataset_comparison_results.csv](dataset_comparison_results.csv).

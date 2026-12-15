# A day-ahead forecast of French electricity demand, scored honestly and live against RTE

## Summary

The task: every day at 10:00 Europe/Paris, forecast the national electricity consumption of mainland France
for each half-hour of the next day, using only information available at that time. The model is a LightGBM
regression on calendar, recent-consumption and weather features, trained on 2012-2026. It is evaluated in
four steps, each fixed in advance: a validation year for every model choice; Test 1, a year run once with
the weather forecasts as issued; Test 2, about three months on RTE's real-time series, run once against RTE's
own day-ahead forecast; and a live period in which each forecast is stored, unchangeable, before the day
happens. Plan, predictions, model choice and live rules were committed to git before each step, and the test
scripts refuse to run on uncommitted code.

1. **Accuracy.** Daily MAPE 2.02% on Test 1 (363 days), against 6.41% for "same day last week" and 3.32%
   for the same model without weather. On Test 2 (94 days, real-time series): 1.91%, against 1.48% for
   RTE's final day-ahead forecast. RTE is better by 0.43 points (95% interval 0.15 to 0.73); this model was
   better on 37 of 94 days.
2. **The weather leak is small here.** Backtesting with observed weather (the usual shortcut) instead of
   the forecasts as issued lowers the error by only 2.8% of its value (0.06 points, interval 0.00 to 0.11):
   5.7% in winter, -4.5% in summer. The prediction of 10-40% failed.
3. **Two versions of the target.** RTE's consolidated consumption is about 1.0-1.2 GW above its real-time
   consumption since 2023, and RTE's forecast follows the real-time series. A model trained on consolidated
   data and scored on real-time data is nearly unbiased (+14 MW) when it predicts each half-hour relative to
   the previous week's level.
4. **Maintenance.** Monthly retraining improves Test 1 by 1.0% (within noise); a weekly input-drift score
   does not track the weekly error (Spearman 0.06). The live model is therefore not retrained.
5. **Live.** Running on Google Cloud since 11 December 2026; the comparison with RTE on the first 28 scored
   days (prediction P5) is scored by 9 January 2027.

Of the seven predictions judged so far, five held (P2, P3, P4, P7, P8) and two failed (P1, P6); P5 is
pending.

## 1. Data

- **Consumption and RTE forecasts:** RTE eCO2mix through ODRE (Licence Ouverte 2.0). Consolidated and
  definitive values, 30-minute steps, 2012 to 31 Aug 2026 (`eco2mix-national-cons-def`); real-time values,
  15-minute steps, from 1 Sep 2026 (`eco2mix-national-tr`), archived with their download date because RTE
  later replaces them. RTE's day-ahead forecast is the column `prevision_j1`.
- **Weather:** Open-Meteo (CC BY 4.0). Forecasts as issued: ECMWF IFS 00 UTC single runs, archived from
  March 2024 (Single Runs API). Observed: ERA5 reanalysis. Temperature, cloud cover, solar radiation and wind
  speed at one large city per mainland region (12 cities), combined with each region's INSEE population as
  weight (`config/cities.json`; deviation 1).
- **Calendar:** public holidays from calendrier.api.gouv.fr; bridge days and the Christmas-New Year period
  derived from them.
- **Data check before the plan** (`scripts/explore_rte.py`): RTE's forecast has a mean error of about
  +0.1 GW and a MAPE of about 1.4% against real-time consumption (Sep-Dec 2026), but is 1.0-1.2 GW too low
  on average against consolidated values since 2023 (up to 1.7 GW in May; 0.1-0.2 GW in 2019-2021). The
  likely cause, consumption not seen by real-time telemetry (largest in sunny months), is not confirmed by
  RTE's documentation. RTE is therefore compared only on the real-time series.

## 2. Task and features

- **Target:** consumption for each half-hour of local day d (48 values; 46 or 50 on clock-change days).
- **Issue time:** 10:00 Paris on d-1. Allowed: consumption published up to 09:00 on d-1 (up to 08:30
  included), the ECMWF 00 UTC run of d-1 for days d and d-1 and the run of d-2 for day d-2, the calendar.
- **Model target:** each half-hour divided by the mean consumption of days d-8 to d-2 (the "level"); the
  prediction is multiplied back. Features: half-hour slot, day of week, season (day of year), holiday,
  bridge and year-end flags; the same half-hour two and seven days earlier and those days' means, relative to
  the level; the morning trend and last known value of d-1; and weather: half-hourly temperature, cloud,
  radiation and wind on d, daily temperature summaries of d, d-1 and d-2, heating and cooling degrees
  (`src/powerfc/features.py`).
- **Models:** B0, the same half-hour seven days earlier; B1, LightGBM without weather; M, LightGBM with
  weather. LightGBM: absolute-error objective, learning rate 0.03, 63 leaves, at least 50 samples per leaf,
  80% row and column subsampling, L2 penalty 1, seed 0. M is trained on observed weather (the forecast
  archive is too short) and receives the forecast at run time.

## 3. Periods and procedure

| Period | Dates | Target series | Use |
|---|---|---|---|
| Training | 2012-01-01 to 2024-08-31 | consolidated | fitting |
| Validation | 2024-09-01 to 2025-08-31 | consolidated | every choice |
| Test 1 | 2025-09-01 to 2026-08-31 | consolidated | run once |
| Test 2 | 2026-09-09 to 2026-12-11 | real-time | run once, against RTE |
| Live | from 2026-12-12 | real-time | prospective |

- Commits: plan `4566385`; model choice `898ba34`; Test 1 results `93b7b5f`; live model, daily job and
  live rules `a7ea70e`; Test 2 results `cfedd79`. Every result file records the commit it ran on.
- Test 2 starts on 9 September because the model needs eight earlier days of the same series.
- Uncertainty: paired differences over the same days, 95% interval from a week-block bootstrap (10,000
  resamples).

## 4. Model choice (validation year)

| Run | Target | Learning rate, max rounds | Rounds (B1 / M) | M, forecast weather | M, observed weather |
|---|---|---|---|---|---|
| **v1 (chosen)** | ratio to level | 0.03, 4,000 | 336 / 3,992 | **1.81%** | 1.74% |
| v2 | ratio to level | 0.08, 6,000 | 623 / 6,000 | 1.86% | 1.79% |
| v3 | raw MW | 0.03, 4,000 | 2,520 / 4,000 | 2.14% | 1.91% |

Rounds by early stopping on 2023-09 to 2024-08 while fitting on earlier years; final models refitted on
training and validation with the same rounds. On validation: B0 6.35%, B1 3.18%; weather leak 0.08 points
(4% of the honest value), already below the predicted range, which was kept unchanged.

## 5. Test 1 (Sep 2025 - Aug 2026)

| Forecast | Daily MAPE | MAE | Bias | Peak error |
|---|---|---|---|---|
| B0, same day last week | 6.41% | 3,440 MW | +11 MW | 3,525 MW |
| B1, no weather | 3.32% | 1,776 MW | -221 MW | 1,962 MW |
| **M, weather forecast as issued** | **2.02%** | **1,063 MW** | -118 MW | 1,171 MW |
| M, observed weather | 1.96% | 1,029 MW | -151 MW | 1,158 MW |
| RTE, on the consolidated series (not comparable, section 1) | 2.75% | 1,391 MW | -1,125 MW | 1,531 MW |

- By group (M, forecast weather): winter 2.25%, summer 1.68%, public holidays and bridge days 2.96%
  (16 days), ordinary weekdays 1.87%.
- 363 of 365 days: the archived ECMWF run of 23 June 2026 is empty at the source, so 24 and 25 June could
  not be forecast; no fallback was used, as none was planned (deviation 2).
- In Test 1, the recent-consumption inputs are consolidated values, which would not yet exist on d-1 in
  practice; Test 2 and the live period use real-time values.
- **Retraining:** refitting M every month on all data available then gives 2.00% against 2.02% for the model
  fitted once (difference interval -0.01 to +0.06 points).
- **Drift:** the weekly largest PSI of the inputs against the training data stays around 7-8 every week; its
  Spearman correlation with the weekly MAPE is 0.06 over 53 weeks.
- **Weather leak by season:** in summer the forecast weather gave a slightly lower error than the observed
  weather. A possible explanation, not tested here, is that the model was trained on ERA5 while the
  forecasts come from a different model (ECMWF IFS), so the forecasts may sit closer to what the model
  expects in some conditions.

## 6. Test 2: against RTE on the real-time series

Model `live_M_v1`, refitted on 2012-01-10 to 2026-08-31 (consolidated target, observed weather), inputs
exactly as live: real-time consumption hidden after 09:00 on d-1, ECMWF 00 UTC run of d-1. 94 of 94 days.

| Forecast | Daily MAPE | MAE | Bias | Peak error |
|---|---|---|---|---|
| This model | 1.91% | 995 MW | +14 MW | 1,092 MW |
| RTE day-ahead (final value) | 1.48% | 757 MW | +205 MW | 783 MW |

RTE better by 0.43 points (0.15 to 0.73); ratio 1.29; this model better on 37 days. RTE's value in
`prevision_j1` is its final day-ahead forecast; RTE updates it during d-1, after our 10:00 issue time, so
Test 2 compares this model with a forecast made with more information. The live record also keeps RTE's
forecast as it stood at our issue time.

## 7. Live operation

- **Cloud:** Google Cloud project, region us-central1. A Cloud Scheduler job starts a Cloud Run job at 10:00
  Paris; the job downloads and archives RTE's real-time data, scores every past day with complete data,
  forecasts tomorrow and updates the public summary. A Cloud Run service (FastAPI) serves the page and a JSON
  API. Both run the same Docker image, with separate service accounts (the page can only read).
- **Write once:** each forecast and score is written to Cloud Storage with a precondition that fails if the
  file exists, then given a temporary hold, so it cannot be changed or deleted without first releasing the
  hold, an action recorded in the project's audit log. The creation time of each file is set by Cloud
  Storage. Rows are also loaded into BigQuery.
- **Rules** (`docs/live.md`, committed before go-live): weather fallback to the previous run, flagged; a
  forecast after 10:30 is "late"; after 12:00 the day is "missed" and never filled in afterwards. The model is
  not retrained during the first 28 scored days.
- **Parity:** a test run in the cloud reproduced the local forecast exactly.

## 8. Predictions

| | Prediction (committed before the tests) | Result | |
|---|---|---|---|
| P1 | Observed weather lowers M's error by 10-40% of the honest value, more in winter | 2.8% (winter 5.7%, summer -4.5%) | **failed** |
| P2 | M's error at most half of B0's | 0.32 times | held |
| P3 | Weather lowers the error by at least 15% vs B1 | 39% (1.02 to 1.59 points) | held |
| P4 | On the real-time series RTE is better and M's error is 1.2-2.5 times RTE's | 1.29 times | held |
| P5 | The same on the first 28 or more live days | scored by 9 Jan 2027 | pending |
| P6 | Holidays and bridge days at least twice ordinary weekdays | 1.59 times | **failed** |
| P7 | Monthly retraining improves the error by less than 10% | 1.0% | held |
| P8 | Weekly drift vs weekly error: Spearman below 0.3 | 0.06 | held |

## 9. Related work, and what this project adds

Short-term load forecasting is a mature field: gradient-boosted trees and calendar, lag and temperature
features are standard, and they did well in the Global Energy Forecasting Competitions (Hong et al.,
International Journal of Forecasting, 2014 and 2016). The difference between ex-post evaluation (with
observed weather) and ex-ante evaluation (with weather forecasts) is also well known in that literature (Hong
and Fan, "Probabilistic electric load forecasting: a tutorial review", IJF 2016). RTE publishes its own
day-ahead forecast, which is the professional reference.

This project does not propose a better model. What it adds is the evaluation: predictions committed before
each test; the ex-post / ex-ante gap measured on a full year; the fair comparison with RTE on the series RTE
itself forecasts, after documenting the gap between the two versions of RTE's consumption data; a public
live record whose forecasts are stored, unchangeable, before the day happens; and the measured value of
retraining and drift monitoring for a daily model.

## 10. Limits

- One country, one horizon (next day), one model family; a point forecast without uncertainty bands.
- Weather from 12 cities with population weights, not RTE's own weather inputs.
- The model is trained on observed weather (only about 2.5 years of archived forecasts exist) and receives
  forecasts at run time.
- In Test 1 the recent-consumption inputs are consolidated values, not those available on d-1.
- RTE's final forecast uses information published after our 10:00 issue time.
- The cause of the 1 GW gap between RTE's consolidated and real-time series is not documented by RTE.
- The live comparison is short so far; P5 is scored after 28 days and the record continues.
- Many comparisons without correction; intervals are descriptive.
- Commit times are local until the repository is public; the live record's creation times are set by Cloud
  Storage.

## 11. Reproduce

Python 3.12; `pip install -r requirements.txt`. Data comes from public APIs (scripts in `scripts/`); the
order is in the README. The tests need a git clone, because their scripts check that the plan and code are
committed. `pytest -q` runs the unit tests.

## Data and licences

Code: MIT ([LICENSE](LICENSE)). RTE eCO2mix data (ODRE) and public holidays (calendrier.api.gouv.fr):
Licence Ouverte 2.0. Weather: Open-Meteo, CC BY 4.0 (ECMWF IFS forecasts; ERA5, Copernicus Climate Change
Service). Details in [DATA_LICENSE.md](DATA_LICENSE.md).

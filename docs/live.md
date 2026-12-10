# Live operation and Test 2: rules fixed before go-live (written 10 Dec 2026)

Complements `docs/plan.md` (sections 4, 7 and 8). Committed before Test 2 is run and before the
first live forecast. Any later change goes to `docs/deviations.md`.

## 1. The model used live
- `live_M_v1`: model M with the settings of `docs/model_choice.md` (3,992 rounds), refitted on every
  day from 2012-01-10 to 2026-08-31 (consolidated target, observed weather), as the plan says.
  `scripts/train_live.py`; file hash (first 16 characters of SHA-256) `d2a8e2764e11ee03`; recorded in
  MLflow.
- **No retraining during the live period.** Test 1 found that refitting every month improved the
  error by about 1%, within the noise (prediction P7). The same model is used for Test 2 and for at
  least the first 28 scored live days. Any later model gets a new name and its own start date.

## 2. Test 2 (real-time series, against RTE), run once at go-live
- **Days:** 2026-09-09 to the day before the first live forecast. The real-time series starts on
  1 Sep 2026 and the model needs eight earlier days of the same series, so 1-8 Sep cannot be
  forecast without mixing the two kinds of measurement; they are left out.
- **Inputs:** exactly as live (section 3), rebuilt from the archived real-time series and the
  archived ECMWF runs; consumption hidden after 09:00 Paris on d-1. A day whose archived run is
  missing is skipped and listed (the live fallback rule of section 3 is not applied to the past).
- **Comparison:** this model against RTE's day-ahead forecast (`prevision_j1`) as published in the
  real-time dataset (its final value), on the same days. Prediction P4: RTE is more accurate, and this
  model's daily MAPE is between 1.2 and 2.5 times RTE's.
- Script: `scripts/run_test2.py`, which refuses to run unless this file and the code are committed.

## 3. The daily cycle (live)
- **Schedule:** a Cloud Scheduler job starts the Cloud Run job every day at 10:00 Europe/Paris.
- **Order of work:** (1) download RTE's real-time data and archive a dated copy; (2) score every past
  day that has a forecast and no score yet; (3) forecast tomorrow; (4) update the public summary.
- **Inputs for the forecast of day d (issued on d-1):** real-time consumption up to 09:00 Paris on
  d-1, the ECMWF IFS 00 UTC run of d-1 for days d and d-1, the run of d-2 for day d-2, public holidays.
- **Fallback (weather):** if the run of d-1 is missing or incomplete at issue time, the run of d-2 is
  used instead, and the forecast file says "(fallback)". If the run of d-2 is missing, the run of d-3
  stands in for it. Fallback days are scored and reported like the others, and also separately.
- **Write once:** each forecast is written once (`forecasts/<day>.json`, a storage call that fails if
  the file exists) into a Cloud Storage bucket, and then given a temporary hold, so it cannot be
  changed or deleted without first releasing the hold (recorded in the audit log). Cloud Storage keeps
  each file's creation time, which nobody can edit. The file holds its issue time, the weather run used, the consumption
  cut-off, the 48 half-hour values, and RTE's forecast for the same half-hours as published at our
  issue time.
- **Late and missed forecasts:** a forecast issued after 10:30 is marked "late" (it still uses only data
  up to 09:00). If the job fails, it may be re-run by hand until 12:00 the same day; after that the
  day counts as **missed**. Missed days are counted and reported; no forecast is ever made afterwards.
- **Scoring:** day d is scored when RTE's real-time consumption is complete for all its half-hours
  (normally on d+1 at 10:00). Scores: daily MAPE, MAE, bias, peak error for this model, for RTE's final
  day-ahead forecast and for RTE's forecast as recorded at our issue time.
- **Prediction P5:** over the first 28 or more scored live days, RTE is more accurate, and this
  model's daily MAPE is between 1.2 and 2.5 times RTE's final day-ahead forecast.

## 4. What is public
- A page (Cloud Run service) with tomorrow's forecast, the last scored day and every score; a JSON API
  (`/api/summary`, `/api/forecast/<day>`).
- Every forecast and score file stays in the bucket; they are copied into the repository at the
  write-up.

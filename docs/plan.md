# Plan: day-ahead forecast of French electricity demand, scored live against RTE

Written 9 December 2026, before any model was trained and before any test period was opened.
This file is committed to git before the test periods are used; the commit date is the proof.
Any later change is listed in `docs/deviations.md` with its date and reason.

## 1. Question

How accurately can a small, openly built model forecast tomorrow's electricity demand in
mainland France, when it only uses information available the day before, and how far is it
from RTE's own day-ahead forecast? Secondary questions: how much does the usual way of
testing such models (with the weather that actually happened) overstate their accuracy, and
does retraining or drift monitoring improve a model that runs every day?

## 2. What was looked at before this plan (data check, 9 Dec 2026)

`scripts/download_rte.py` and `scripts/explore_rte.py`. No model was fitted. The following
was seen, on all periods including the test periods:

- **Two versions of the same measurement.** RTE publishes consumption in real time
  (telemetry plus estimates, 15-minute steps, current months only: from 1 Sep 2026 at the
  time of writing) and later replaces it with *consolidated* then *definitive* values from
  meter readings (30-minute steps, 2012 to 31 Aug 2026). The two series never overlap in
  the downloaded data.
- **RTE's day-ahead forecast matches the real-time version, not the consolidated one.**
  Against real-time consumption (Sep-Dec 2026) its mean error is about +0.1 GW and its mean
  absolute percentage error (MAPE) about 1.4%. Against consolidated/definitive consumption it
  is about 1.0-1.2 GW too low on average since 2023 (0.1-0.2 GW in 2019-2021), up to 1.7 GW
  in May, with a MAPE of 2.7-2.8% (1.5-1.6% in 2019-2021). The likely reason is that the consolidated figures count
  consumption that real-time telemetry does not see (the gap is largest in sunny months), but
  this is not confirmed by RTE documentation. Consequence: **RTE's forecast can only be
  compared fairly with a model on the real-time series.**
- **Weather forecasts as issued are archived only from 14 March 2024** (ECMWF IFS HRES
  single runs, Open-Meteo Single Runs API). Observed weather (ERA5, Open-Meteo archive) goes
  back to 1940. Open-Meteo's "Historical Forecast" series stitches the most recent runs
  together, so it is closer to observed weather than to a day-ahead forecast and is not used
  as a forecast here.
- French public holidays 2006-2031 are available from calendrier.api.gouv.fr.

## 3. The forecasting task (fixed)

- **Target:** national consumption of mainland France (RTE `consommation`, MW) for every
  half-hour of day *d*, local time (48 values; 46 or 50 on clock-change days).
- **Issue time:** 10:00 Europe/Paris on day *d-1*.
- **Information allowed:** consumption published up to 09:00 on *d-1*; the ECMWF IFS 00 UTC
  run of *d-1* (available around 06:00-07:00 Paris), for the hours of day *d*; the calendar
  (weekday, public holidays, school holidays, clock changes). Nothing published after 10:00
  on *d-1*.
- **Weather inputs:** temperature, cloud cover, solar radiation and wind speed at one large
  city per mainland region (12 cities), combined with fixed weights equal to each region's
  INSEE population (`config/cities.json`). The city list and weights are not changed after
  the validation year is used.

## 4. Periods

| Period | Dates | Target series | Used for |
|---|---|---|---|
| Training | 2012-01-01 to 2024-08-31 | consolidated/definitive | fitting |
| Validation (V) | 2024-09-01 to 2025-08-31 | consolidated/definitive | every model choice |
| Test 1 (T1) | 2025-09-01 to 2026-08-31 | consolidated/definitive | run once, final models |
| Test 2 (T2) | 2026-09-01 to the day before go-live | real-time | run once, comparison with RTE |
| Live (L) | from go-live, at least 28 scored days before the first write-up, then ongoing | real-time | prospective scoring |

Final models are refitted on training + V before T1, and on everything up to 31 Aug 2026
before T2 and live. T1 and T2 are each opened once, by a script that refuses to run unless
this plan and the code are committed. Because RTE later replaces real-time values with
consolidated ones, every real-time download is archived with its date.

## 5. Models

- **B0, same day last week:** each half-hour equals the same half-hour seven days earlier.
- **B1, no weather:** LightGBM with calendar and recent-consumption features only.
- **M, main model:** LightGBM with calendar, recent consumption and weather features.
  Trained on observed weather (long history); at forecast time it receives the weather
  forecast. Feature design, target transformation (for example predicting relative to recent
  level) and hyperparameters are chosen on V only.
- **RTE:** RTE's day-ahead forecast (`prevision_j1`), the professional benchmark. During the
  live period it is also recorded at our issue time, because RTE updates it during *d-1*.

## 6. Metrics

- **Headline:** daily MAPE (mean absolute percentage error over the half-hours of a day),
  averaged over the days of the period.
- Also: mean absolute error in MW, mean error (bias) in MW, error on the daily peak, and the
  same metrics for public holidays and the days around them, winter (Dec-Feb) and summer
  (Jun-Aug).
- **Uncertainty:** differences between two forecasts are paired (same days) and given with a
  95% interval from a block bootstrap over weeks (10,000 resamples).

## 7. Predictions (committed before the test periods are used)

- **P1, the weather leak.** On T1, testing M with observed weather instead of the weather
  forecast lowers its daily MAPE by between 10% and 40% of the honest value, and the
  overstatement is larger in winter (Dec-Feb) than in summer (Jun-Aug).
- **P2, against the naive forecast.** On T1, M's honest daily MAPE is at most half of B0's.
- **P3, weather matters.** On T1, M's honest daily MAPE is at least 15% lower than B1's.
- **P4, against RTE (T2).** On the real-time series, RTE is more accurate than M, and M's
  daily MAPE is between 1.2 and 2.5 times RTE's.
- **P5, live.** The same holds on the live period (first 28 or more scored days).
- **P6, where it fails.** On T1, M's daily MAPE on public holidays and bridge days is at least
  twice its MAPE on ordinary weekdays.
- **P7, retraining.** Over T1, retraining M every month on all data available at that time
  improves its daily MAPE by less than 10% (relative) compared with the model fitted once
  before T1.
- **P8, drift alarms.** Over T1, a weekly input-drift score (largest population stability
  index over the inputs, against the training data) has a Spearman correlation below 0.3 with
  that week's MAPE: input drift mostly flags the change of seasons, not worse forecasts.

A prediction holds only if the whole statement holds. All eight are reported, held or failed.

## 8. Live operation (details in `docs/live.md`, written before go-live)

- A scheduled job in Google Cloud issues the forecast for *d* at 10:00 on *d-1*, stores it
  with its issue time where it cannot be overwritten, and publishes it.
- A second job scores day *d* against real-time consumption once it is published.
- Missed or late forecasts are counted and reported, never filled in afterwards.
- The retraining rule for the live model is chosen from the T1 results (P7) before go-live.

## 9. Limits known in advance

- The training target (consolidated) and the live target (real-time) differ by about 1 GW on
  average; the model has to cope with that level change, and this is checked on T2.
- Only about 2.5 years of weather forecasts as issued exist, so the model is trained on
  observed weather and receives forecasts at run time.
- In T1 the recent-consumption inputs are consolidated values, which in reality would not
  yet be available on *d-1*; T2 and the live period do not have this problem.
- One country, one forecast horizon (next day), one model family.

# Test 1 results (2025-09-01 to 2026-08-31), run once on 9 Dec 2026

Code, plan and model choice committed first (commit `898ba34`); `scripts/run_test.py` refuses to run
otherwise. Raw output: `results/test1/test1.json`, daily scores `results/test1/daily_mape.csv`.
Target: consolidated/definitive consumption. 363 of 365 days scored (see the note at the end).

## Scores (daily MAPE, mean over days)

| Forecast | Daily MAPE | Mean abs. error | Bias |
|---|---|---|---|
| B0, same day last week | 6.41% | 3,440 MW | +11 MW |
| B1, LightGBM, no weather | 3.32% | 1,776 MW | -221 MW |
| **M, LightGBM, weather forecast as issued** | **2.02%** | **1,063 MW** | -118 MW |
| M, weather that actually happened | 1.96% | 1,029 MW | -151 MW |
| RTE day-ahead, on the consolidated series (not comparable, plan section 2) | 2.75% | 1,391 MW | -1,125 MW |

M by group (weather forecast): winter 2.25%, summer 1.68%, public holidays and bridge days 2.96%
(16 days), ordinary weekdays 1.87%.

## Predictions

| | Prediction | Result | Held? |
|---|---|---|---|
| P1 | Observed weather lowers M's MAPE by 10-40% of the honest value, more in winter than summer | 2.8% overall (0.06 points, 95% interval 0.00 to 0.11); winter 5.7%, summer -4.5% | **No** |
| P2 | M's MAPE at most half of B0's | 0.32 times B0's | Yes |
| P3 | Weather lowers MAPE by at least 15% vs B1 | 39% lower (1.02 to 1.59 points) | Yes |
| P6 | Holidays and bridge days at least twice the error of ordinary weekdays | 1.59 times | **No** |
| P7 | Monthly retraining improves MAPE by less than 10% | 1.0% better (interval -0.01 to +0.06 points) | Yes |
| P8 | Weekly drift score vs weekly MAPE: Spearman below 0.3 | 0.06 over 53 weeks | Yes |

P4 and P5 (against RTE on the real-time series) are tested on Test 2 and the live period.

## What this says (first reading)

- **The usual backtest flatters this model only a little.** One day ahead, a population-weighted
  national temperature forecast is close to what happens, and most of the model's information comes
  from recent consumption. In summer the forecast weather even did slightly better than the observed
  weather, possibly because the model was trained on one weather source (ERA5) and the forecasts
  come from another (ECMWF IFS); this is not checked yet.
- **Monthly retraining is not worth much here, and the input-drift alarm says nothing about errors.**
  The drift score mostly follows the seasons, which the model already expects.
- **Holidays are harder, but less than predicted.**

## Note: two days without a forecast
The archived ECMWF 00 UTC run of 23 June 2026 is empty at the source (all values missing, checked
again on 9 Dec 2026), so the forecasts for 24 and 25 June 2026 could not be made and these two days are
left out of every score. The plan did not provide a fallback (such as an older run), so none was used.

# Model choice, fixed before the test periods (9 Dec 2026)

All numbers here are on the **validation year** (2024-09-01 to 2025-08-31, 365 days, consolidated
target), from `scripts/validate.py` (`results/validation_*.json`). No test period had been opened.

## Settings compared

| Run | Target | Learning rate, max rounds | Rounds used (B1 / M) | M, weather forecast | M, observed weather |
|---|---|---|---|---|---|
| **v1 (chosen)** | ratio to the past week's level | 0.03, 4,000 | 336 / 3,992 | **1.81%** | 1.74% |
| v2 | ratio | 0.08, 6,000 | 623 / 6,000 | 1.86% | 1.79% |
| v3 | raw MW | 0.03, 4,000 | 2,520 / 4,000 | 2.14% | 1.91% |

Daily MAPE, mean over the 365 days. Choice made on the honest column (weather forecast).

## The model used for the tests (v1)

- LightGBM, absolute-error objective, learning rate 0.03, 63 leaves, 50 minimum samples per leaf,
  80% row and column subsampling, L2 penalty 1.0, seed 0 (`src/powerfc/models.py`).
- Target: each half-hour's consumption divided by the mean consumption of days d-8 to d-2
  ("level"); the prediction is multiplied back by the level.
- Features: `FEATURES_WEATHER` and `FEATURES_NO_WEATHER` in `src/powerfc/features.py`.
- Rounds: chosen by early stopping on 2023-09 to 2024-08 while fitting on earlier years. M reached
  the cap (3,992 of 4,000); a larger learning rate with more rounds (v2) was not better on validation,
  so the cap is kept. For the tests the models are refitted on training + validation years with the
  same numbers of rounds (B1: 336, M: 3,992).

## Validation results for reference (v1)

| Forecast | Daily MAPE |
|---|---|
| B0, same day last week | 6.35% |
| B1, no weather | 3.18% |
| M, weather forecast | 1.81% |
| M, observed weather | 1.74% |
| RTE day-ahead, scored on the consolidated series (not comparable, see plan section 2) | 2.63% |

M with the weather forecast: winter 2.21%, summer 1.50%, holidays and bridge days 2.23%, ordinary
weekdays 1.69%. The weather leak on validation was 0.08 points of MAPE (95% interval 0.03 to 0.13),
about 4% of the honest value, below the 10-40% range of prediction P1. The predictions are not
changed: they are tested on T1 as committed.

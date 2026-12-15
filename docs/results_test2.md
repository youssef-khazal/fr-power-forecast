# Test 2 results (2026-09-09 to 2026-12-11), run once on 13 Dec 2026

Rules: `docs/live.md` section 2, committed first (commit `a7ea70e`); `scripts/run_test2.py` refuses to run
otherwise. Raw output: `results/test2/test2.json`, daily scores `results/test2/daily_mape.csv`.
Target: RTE's real-time consumption; model `live_M_v1` (trained on data up to 31 Aug 2026, consolidated
target), inputs exactly as live (consumption hidden after 09:00 on d-1, ECMWF 00 UTC run of d-1).
94 of 94 days scored, none skipped.

| Forecast | Daily MAPE | Mean abs. error | Bias |
|---|---|---|---|
| This model | 1.91% | 995 MW | +14 MW |
| RTE day-ahead forecast (final published value) | 1.48% | 757 MW | +205 MW |

**P4** (RTE more accurate, and this model's MAPE between 1.2 and 2.5 times RTE's): **held**. Ratio 1.29;
RTE better by 0.43 points of daily MAPE (95% interval 0.15 to 0.73, week-block bootstrap). This model was
the more accurate of the two on 37 of the 94 days.

## First reading
- The model trained on consolidated figures shows no level offset on the real-time series (+14 MW on
  average; monthly between -110 and +180 MW): its inputs are recent values of the same series, so the
  difference of about 1 GW between the two measurements (plan section 2) does not carry over.
- RTE's final day-ahead forecast is better, as expected from a professional operator with more inputs
  and later updates.
- Note added 15 Dec 2026: an earlier version of this note compared RTE's final forecast with the value
  recorded at our issue time. That value does not look like RTE's published forecast (deviation 3), so
  the comparison was removed.

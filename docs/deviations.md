# Deviations from the plan

Every change to `docs/plan.md` after its first commit is listed here, with its date, what
changed, why, and whether any test period had been opened at that time.

## 1. Weather stations (9 Dec 2026)
- **Before:** "10 large French cities, combined with fixed population weights (INSEE)".
- **After:** one large city per mainland region (12 cities), weighted by the region's INSEE
  population (populations de reference 2023), listed in `config/cities.json`.
- **Why:** INSEE publishes official population figures by region, but not a ready table of
  city-area populations; one city per region covers the whole country with weights that can
  be checked against one official source.
- **When:** before any weather data was downloaded and before the validation and test periods
  were used.

## 2. Two test days without a weather forecast (9 Dec 2026, data gap, not a plan change)
- The archived ECMWF 00 UTC run of 23 June 2026 is empty at the source (Open-Meteo Single Runs API,
  all values missing; checked again the same day). The forecasts for 24 and 25 June 2026 need it, so
  these two days of Test 1 are left out of every score (363 of 365 days).
- No fallback run was used, because the plan did not provide one. For the live system, a fallback
  rule (use the latest earlier run) will be written in `docs/live.md` before go-live.

## 3. RTE's value at our issue time is not used (15 Dec 2026, live period)
- **Before** (`docs/live.md` section 3): each forecast file keeps RTE's forecast "as published at our
  issue time", and live days are scored against it as well as against RTE's final forecast.
- **After:** the value is still stored, but it is not shown on the page and not used in any comparison.
- **Why:** on the first five live days the values present in `prevision_j1` at 10:00 on d-1 were almost
  never multiples of 100 MW (RTE's final forecast always is) and sat 0.4 to 1.7 GW above the final values
  on average; an archived download from 13:11 on d-1 already held mostly rounded values. At 10:00 the
  dataset therefore seems to hold a provisional series of unknown nature, which RTE replaces later on d-1.
  P5 is scored against RTE's final forecast, as written in the plan; it does not depend on this value.
- **When:** after five live forecasts, before P5 was scored.

## 4. Test 2 run two days after go-live (12-13 Dec 2026)
- `docs/live.md` section 2 says Test 2 is run once at go-live (10 Dec). It was run on 12 Dec (results
  committed in `cfedd79`, 13 Dec), after the first live forecast was visible. The model (`a7ea70e`) and the
  last day (11 Dec, fixed by the rule) were already frozen, so this left no choice open.

## 5. Wording of the write-once rule, and items not implemented (15 Dec 2026)
- `docs/live.md` says a stored forecast "cannot be changed or deleted without first releasing the hold
  (recorded in the audit log)". More exactly: the precondition prevents overwriting and the temporary hold
  prevents accidental change or deletion, but the project owner and the job's service account could
  release the hold, and Cloud Storage Data Access logs are not enabled. The creation time set by Cloud
  Storage is the stronger evidence of timing.
- `docs/live.md` says a day is "missed" after 12:00 and never forecast afterwards; the job marks a later
  run as "late" but does not refuse it. No run has been late or re-run so far.
- The plan lists school holidays among the calendar inputs; no school-holiday feature was built. Validation
  intervals used 2,000 bootstrap resamples rather than the 10,000 of the plan (the tests used 10,000).


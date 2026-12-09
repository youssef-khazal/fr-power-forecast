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

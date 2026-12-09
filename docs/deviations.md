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

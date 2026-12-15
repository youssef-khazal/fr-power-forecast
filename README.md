# fr-power-forecast

**A day-ahead forecast of French electricity demand, running live on Google Cloud and scored every day
against what France consumed and against the official forecast of RTE, the French grid operator.**

Every morning at 10:00 (Paris), a LightGBM model forecasts tomorrow's national consumption of mainland
France, half-hour by half-hour, using only what is known at that time: consumption published up to 09:00
and the ECMWF weather forecast of the night. The forecast is stored before the day happens, written once and
protected against overwriting, and scored the next day. The question is not only how accurate the model is, but how
honestly that accuracy is measured: the usual backtest, with the weather that actually happened, against
a forecast made the way it would be in practice.

**Live page:** [powerfc-web-iy7jm2psya-uc.a.run.app](https://powerfc-web-iy7jm2psya-uc.a.run.app)
(tomorrow's forecast, every scored day; JSON at `/api/summary`). Running since 11 December 2026.

![Test 2: daily error of this model and of RTE's day-ahead forecast, 9 September to 11 December 2026](docs/images/test2_vs_rte.png)

## Results

The plan, the eight predictions and the model choice were committed to git before each test period was
opened; the test scripts refuse to run otherwise. Error = daily MAPE (mean absolute percentage error over
the half-hours of a day), averaged over days.

| | Period | This model | Reference |
|---|---|---|---|
| Validation (model choice) | Sep 2024 - Aug 2025, 365 days | 1.81% | |
| **Test 1** | Sep 2025 - Aug 2026, 363 days | **2.02%** | same day last week 6.41%, no weather 3.32% |
| **Test 2**, against RTE | 9 Sep - 11 Dec 2026, 94 days | **1.91%** | **RTE 1.48%** |
| Live | from 12 Dec 2026 | on the [live page](https://powerfc-web-iy7jm2psya-uc.a.run.app) | RTE, same days |

- **RTE is more accurate, as expected:** by 0.43 points on Test 2 (95% interval 0.15 to 0.73), with a
  ratio of 1.29; this model was the better of the two on 37 of the 94 days. RTE uses more inputs, and
  the value compared is its final day-ahead forecast, which RTE updates after our 10:00 issue time.
- **The usual backtest flatters this model only a little.** Testing with observed weather (ERA5
  reanalysis) instead of the forecast lowers the error by 2.8% of its value (0.06 points), not the 10-40%
  predicted. Part of that small gap comes from switching weather source (the model is trained on ERA5):
  fed same-day ECMWF runs instead, the gain is only 0.4% (exploratory, after the test). One day ahead, a
  population-weighted national temperature forecast is close to reality, and much of the information
  comes from recent consumption.
- **Weather matters:** it cuts the error by 39% compared with the same model without weather.
- **Retraining every month does not help** (1.0% better, within noise), so the live model is not
  retrained. **The input-drift score did not track the errors** (Spearman 0.06 between weekly drift and
  weekly error over 53 weeks), but that score was saturated by the season features almost every week, so
  this is a weak test; without them the correlation is still about zero (exploratory).
- **Holidays and bridge days are harder** (2.96% vs 1.87% on ordinary weekdays, 16 days), but less than
  predicted.
- **Two measurements of the same consumption.** RTE publishes consumption in real time and later
  replaces it with consolidated meter readings, about 1 GW higher on average since 2023. RTE's own
  forecast follows the real-time series, so the comparison with RTE is made only there (Test 2 and live).
  Trained on consolidated data, this model shows no level offset on the real-time series (mean bias
  +14 MW; monthly between -110 and +180 MW), since its inputs are recent values of the same series and it
  forecasts relative to the previous week's level.

![Test 1: average daily error of the baselines and of the model with forecast and with observed weather](docs/images/test1_scores.png)

| Prediction (written before the tests) | Result |
|---|---|
| P1. Observed weather lowers the error by 10-40%, more in winter | **Failed**: 2.8% (winter 5.7%, summer -4.5%) |
| P2. At most half the error of "same day last week" | Held: 0.32 times |
| P3. Weather lowers the error by at least 15% | Held: 39% |
| P4. On the real-time series, RTE is better and this model's error is 1.2-2.5 times RTE's | Held: 1.29 times |
| P5. The same on the first 28 live days | Pending (scored by 9 January 2027) |
| P6. Holidays and bridge days at least twice as hard as ordinary weekdays | **Failed**: 1.59 times (16 days; wide interval) |
| P7. Monthly retraining improves the error by less than 10% | Held: 1.0% |
| P8. Weekly drift score vs weekly error: Spearman below 0.3 | Held: 0.06, but the score was saturated (weak test) |

The commit order is evidence that the plan came first only as far as commit dates can be trusted; the live
forecasts are timestamped by Cloud Storage when they are written. Full write-up, with methods, related work
and limits: **[REPORT.md](REPORT.md)**. The project was audited before publication
([docs/audit_2026-12.md](docs/audit_2026-12.md)).

## How it runs

```mermaid
flowchart LR
    S[Cloud Scheduler<br/>10:00 Paris] --> J[Cloud Run job<br/>daily_job.py]
    RTE[(RTE eCO2mix<br/>real-time)] --> J
    OM[(Open-Meteo<br/>ECMWF 00 UTC run)] --> J
    J -->|write once + hold| B[(Cloud Storage<br/>forecasts, scores, archive)]
    J --> BQ[(BigQuery<br/>forecasts, scores)]
    B --> W[Cloud Run service<br/>FastAPI page + API]
    W --> U((Anyone))
```

1. Download RTE's real-time data and archive a dated copy.
2. Score every past day that has a forecast and complete data: this model, RTE's final forecast, and
   RTE's forecast as recorded at our issue time.
3. Forecast tomorrow with the ECMWF 00 UTC run of today (fallback: yesterday's run, flagged), and store it
   once: the storage call fails if the file exists, and a temporary hold protects it against accidental
   change or deletion (the project owner could still release the hold).
4. Update the public summary.

Missed or late forecasts are counted, never filled in afterwards. One Docker image serves both the job
and the page; the model (`live_M_v1`, SHA-256 prefix `d2a8e2764e11ee03`) is tracked with MLflow.
Infrastructure: `deploy/setup.sh` (separate service accounts for the job and the read-only page, Artifact
Registry with a cleanup policy, Cloud Run, Cloud Scheduler, BigQuery); `deploy/update_page.sh` redeploys
only the page.

## Repository

| Path | Content |
|---|---|
| `src/powerfc/` | Data loading, features (built as of 10:00 on d-1), models and scores, the live cycle, the write-once store, the FastAPI page |
| `scripts/` | Downloads, data check, feature build, validation, Test 1 and Test 2 (guarded: refuse to run on uncommitted code), live training, daily job, figures |
| `docs/` | Plan and predictions, deviations, model choice, live rules, results of each test |
| `results/` | Daily scores and predictions of the tests, validation runs |
| `deploy/`, `Dockerfile` | Google Cloud setup and the container image |
| `tests/` | Unit tests (calendar and clock changes, scores, write-once store), run with a Docker build on every push |

## Run it

Results were produced with Python 3.10 and the versions in `requirements.txt`; the container uses Python
3.12 with the same package versions. Data is downloaded from public APIs (RTE via ODRE, Open-Meteo,
calendrier.api.gouv.fr). RTE keeps real-time data online for only about six weeks, so Test 2 can be
re-scored from the published daily results but not rebuilt from the source after that.

```bash
pip install -r requirements.txt
python scripts/download_rte.py
python scripts/download_weather.py observed
python scripts/download_weather.py forecast --start 2024-08-30 --end 2026-12-11   # resumable
python scripts/build_features.py train
python scripts/build_features.py validation
python scripts/validate.py                       # model choice on the validation year (--tag, --lr, --raw-target)
python scripts/run_test.py build                 # Test 1, in steps (needs a git clone with the plan committed)
python scripts/run_test.py fit
python scripts/run_test.py score
python scripts/run_test.py retrain 0             # ... up to 11
python scripts/run_test.py report
python scripts/train_live.py                     # live model -> data/models/live_M_v1.txt
python scripts/run_test2.py --last-day 2026-12-11
python scripts/figures.py
pytest -q
```

Cloud: open Cloud Shell in a Google Cloud project with billing, upload the repository and run
`bash deploy/setup.sh <project-id>`.

## Data and licences

Code: MIT ([LICENSE](LICENSE)). Consumption and RTE forecasts: RTE eCO2mix via ODRE, Licence Ouverte 2.0.
Weather data by [Open-Meteo.com](https://open-meteo.com/) (CC BY 4.0, free non-commercial API): forecasts
from ECMWF IFS (source: ECMWF); reanalysis from ERA5, containing modified Copernicus Climate Change Service
information (2026). Public holidays: calendrier.api.gouv.fr, Licence Ouverte 2.0. Details:
[DATA_LICENSE.md](DATA_LICENSE.md).

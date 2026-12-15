# Data used in this repository, and its licences

The code of this repository is under the MIT licence (`LICENSE`). The data comes from three public sources;
the raw downloads are not included (they are fetched by the scripts in `scripts/`).

## Sources

- **RTE eCO2mix**, national consumption and RTE's day-ahead forecast, published by RTE (Réseau de transport
  d'électricité) through the ODRE open-data platform (https://odre.opendatasoft.com), datasets
  `eco2mix-national-cons-def` and `eco2mix-national-tr`. **Licence Ouverte / Open Licence 2.0** (Etalab).
  Source: RTE, eCO2mix (data downloaded from 9 to 15 December 2026; the live job downloads it daily).
- **Open-Meteo** (https://open-meteo.com): ECMWF IFS forecasts (Single Runs API) and ERA5 reanalysis
  (Historical Weather API). **CC BY 4.0**. Weather data by [Open-Meteo.com](https://open-meteo.com/).
  The project uses Open-Meteo's free API, which is for non-commercial use.
  - ECMWF IFS forecasts: Source: ECMWF (CC BY 4.0).
  - ERA5: Contains modified Copernicus Climate Change Service information (2026).
- **French public holidays**, calendrier.api.gouv.fr (Etalab). **Licence Ouverte 2.0**.
- Regional populations used as weights in `config/cities.json`: INSEE, populations de référence 2023.
  **Licence Ouverte 2.0**.

## Files of this repository derived from them

| Files | What they contain |
|---|---|
| `results/test1/predictions.parquet`, `results/test1/retrain/*.parquet` | Half-hourly consumption and RTE forecasts (RTE), and this project's forecasts |
| `results/test1/*.csv`, `results/test2/*.csv`, `results/*.json` | Daily scores computed by this project |
| `docs/images/*.png`, `docs/*.md` | Figures and tables of these scores |
| The live page and its API | RTE consumption and forecasts, and this project's forecasts and scores |

These files reuse the sources above under their licences, with the attributions given here. The rest of the
repository (code, documents, the project's own forecasts) is the project's own work.

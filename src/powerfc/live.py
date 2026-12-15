"""The daily live cycle: fetch data, score yesterday, forecast tomorrow.

Rules (docs/live.md):
- The forecast for day d is issued once, on d-1, with consumption published up to 09:00 Paris
  and the ECMWF 00 UTC run of d-1. If that run is missing or empty, the 00 UTC run of d-2 is used
  instead (fallback, recorded in the forecast file).
- A forecast file is written once and never replaced.
- Day d is scored on d+1 against RTE's real-time consumption, together with RTE's own day-ahead
  forecast as finally published (the value present at our issue time is stored but not used: see
  docs/deviations.md, deviation 3).
"""
from __future__ import annotations

import json
import shutil
import time
import urllib.request
from datetime import datetime, timezone

import lightgbm as lgb
import numpy as np
import pandas as pd

from . import data, features, models
from .store import Store

ODRE = "https://odre.opendatasoft.com/api/explore/v2.1/catalog/datasets"
TR_URL = (f"{ODRE}/eco2mix-national-tr/exports/csv?select=date_heure,nature,consommation,"
          "prevision_j1,prevision_j&delimiter=%3B&timezone=UTC")
HOLIDAYS_URL = "https://calendrier.api.gouv.fr/jours-feries/metropole.json"
SINGLE_RUNS = "https://single-runs-api.open-meteo.com/v1/forecast"
CUTOFF_HOUR = 9  # consumption used up to 09:00 Paris on d-1
MODEL_VERSION = "live_M_v1"


def _get(url: str, tries: int = 4) -> bytes:
    for i in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=180) as r:
                return r.read()
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(20 * (i + 1))


# ------------------------------------------------------------------ inputs
def fetch_realtime() -> bytes:
    content = _get(TR_URL)
    (data.RAW).mkdir(parents=True, exist_ok=True)
    (data.RAW / "eco2mix_tr.csv").write_bytes(content)
    return content


def fetch_holidays() -> None:
    (data.RAW / "jours_feries_metropole.json").write_bytes(_get(HOLIDAYS_URL))


def _run_is_complete(raw: bytes) -> bool:
    try:
        j = json.loads(raw)
        return isinstance(j, list) and all(
            all(v is not None for v in loc["hourly"]["temperature_2m"]) for loc in j)
    except Exception:
        return False


def fetch_run(run_day: pd.Timestamp) -> bool:
    """Download the ECMWF 00 UTC run of run_day for the 12 cities. True if complete."""
    folder = data.RAW / "weather" / "forecast"
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / f"run_{run_day:%Y-%m-%d}T00.json"
    if out.exists() and _run_is_complete(out.read_bytes()):
        return True
    c = data.cities()
    url = (f"{SINGLE_RUNS}?latitude={','.join(map(str, c['lat']))}"
           f"&longitude={','.join(map(str, c['lon']))}"
           f"&hourly={','.join(data.WEATHER_VARS)}&models=ecmwf_ifs"
           f"&run={run_day:%Y-%m-%d}T00:00&forecast_days=3&timezone=GMT")
    try:
        raw = _get(url, tries=2)
    except Exception:
        return False
    if not _run_is_complete(raw):
        return False
    out.write_bytes(raw)
    return True


def prepare_weather(d: pd.Timestamp) -> str:
    """Make runs d-1 and d-2 available. Returns the run used for day d (fallback recorded)."""
    run1, run2 = d - pd.Timedelta(days=1), d - pd.Timedelta(days=2)
    ok2 = fetch_run(run2)
    if not ok2:
        # d-2 must exist as an earlier run; try the one before as a stand-in
        earlier = d - pd.Timedelta(days=3)
        if fetch_run(earlier):
            folder = data.RAW / "weather" / "forecast"
            shutil.copy(folder / f"run_{earlier:%Y-%m-%d}T00.json",
                        folder / f"run_{run2:%Y-%m-%d}T00.json")
        else:
            raise RuntimeError("no weather run available for d-2 or d-3")
    if fetch_run(run1):
        return f"{run1:%Y-%m-%d}T00"
    folder = data.RAW / "weather" / "forecast"
    shutil.copy(folder / f"run_{run2:%Y-%m-%d}T00.json", folder / f"run_{run1:%Y-%m-%d}T00.json")
    return f"{run2:%Y-%m-%d}T00 (fallback)"


def realtime_until(cutoff: pd.Timestamp) -> pd.DataFrame:
    """Real-time series as it was known at `cutoff` (consumption after it is hidden)."""
    c = data.consumption("realtime")
    c.loc[c.index >= cutoff, "consommation"] = np.nan
    return c


# ------------------------------------------------------------------ forecast
def load_model(path: str) -> tuple[lgb.Booster, list[str]]:
    return lgb.Booster(model_file=path), features.FEATURES_WEATHER


def make_forecast(d: pd.Timestamp, model, issue_time: pd.Timestamp) -> dict:
    run_used = prepare_weather(d)
    cutoff = (pd.Timestamp(d - pd.Timedelta(days=1)) + pd.Timedelta(hours=CUTOFF_HOUR)
              ).tz_localize(data.TZ).tz_convert("UTC")
    target = realtime_until(cutoff)
    rows = features.build(target, pd.DatetimeIndex([d]), "forecast")
    if rows.empty:
        raise RuntimeError(f"inputs incomplete for {d.date()}")
    pred = models.predict(model, rows)
    return {
        "day": f"{d:%Y-%m-%d}",
        "issued_at_utc": issue_time.tz_convert("UTC").isoformat(),
        "model": MODEL_VERSION,
        "weather_run": run_used,
        "consumption_cutoff_utc": cutoff.isoformat(),
        "half_hours": [
            {"time_utc": t.isoformat(), "forecast_mw": round(float(p), 1),
             "rte_j1_at_issue_mw": None if pd.isna(r) else float(r)}
            for t, p, r in zip(rows["time"], pred, rows["rte_j1"])
        ],
    }


# ------------------------------------------------------------------ score
def score(fc: dict) -> dict | None:
    """Score a stored forecast against real-time consumption. None if the day is incomplete."""
    real = data.consumption("realtime")
    times = pd.to_datetime([h["time_utc"] for h in fc["half_hours"]], utc=True)
    y = real["consommation"].reindex(times).to_numpy()
    if np.isnan(y).any():
        return None
    ours = np.array([h["forecast_mw"] for h in fc["half_hours"]])
    rte_final = real["prevision_j1"].reindex(times).to_numpy()
    rte_issue = np.array([np.nan if h["rte_j1_at_issue_mw"] is None else h["rte_j1_at_issue_mw"]
                          for h in fc["half_hours"]], dtype=float)

    def metrics(p: np.ndarray) -> dict | None:
        if np.isnan(p).any():
            return None
        e = p - y
        return {"mape": round(float(np.mean(np.abs(e) / y) * 100), 3),
                "mae_mw": round(float(np.mean(np.abs(e))), 1),
                "bias_mw": round(float(np.mean(e)), 1),
                "peak_err_mw": round(float(p.max() - y.max()), 1)}

    return {
        "day": fc["day"],
        "scored_at_utc": datetime.now(timezone.utc).isoformat(),
        "model": metrics(ours),
        "rte_final": metrics(rte_final),
        "rte_at_issue": metrics(rte_issue),
        "weather_run": fc["weather_run"],
        "actual_mw": [float(v) for v in y],
        "rte_final_mw": [None if np.isnan(v) else float(v) for v in rte_final],
    }


# ------------------------------------------------------------------ daily cycle
def daily(model_path: str, now: pd.Timestamp | None = None) -> dict:
    """One run of the daily job. Safe to re-run: nothing already written is replaced."""
    st = Store()
    now = now or pd.Timestamp.now(tz=data.TZ)
    today = now.tz_localize(None).normalize()
    log = {"run_at": now.isoformat(), "actions": []}

    tr = fetch_realtime()
    fetch_holidays()
    st.write_bytes(f"archive/eco2mix_tr_{now.tz_convert('UTC'):%Y%m%dT%H%MZ}.csv", tr,
                   content_type="text/csv")

    # score every past day that has a forecast and no score yet
    for path in st.list("forecasts/"):
        day = path.split("/")[-1].removesuffix(".json")
        if pd.Timestamp(day) >= today or st.exists(f"scores/{day}.json"):
            continue
        sc = score(st.read_json(path))
        if sc is None:
            log["actions"].append(f"score {day}: consumption not complete yet")
            continue
        st.write_json(f"scores/{day}.json", sc, once=True)
        st.load_rows("scores", [{"day": day, "weather_run": sc["weather_run"],
                                 **{f"{who}_{k}": (sc[who] or {}).get(k)
                                    for who in ("model", "rte_final", "rte_at_issue")
                                    for k in ("mape", "mae_mw", "bias_mw", "peak_err_mw")}}])
        log["actions"].append(f"scored {day}: model {sc['model']['mape']}%")

    # forecast tomorrow, once
    target_day = today + pd.Timedelta(days=1)
    path = f"forecasts/{target_day:%Y-%m-%d}.json"
    if st.exists(path):
        log["actions"].append(f"forecast {target_day.date()} already issued")
    else:
        late = now.hour * 60 + now.minute > 10 * 60 + 30
        fc = make_forecast(target_day, load_model(model_path), now)
        fc["late"] = bool(late)
        st.write_json(path, fc, once=True)
        st.load_rows("forecasts", [{"day": fc["day"], "issued_at_utc": fc["issued_at_utc"],
                                    "weather_run": fc["weather_run"], "late": fc["late"],
                                    **h} for h in fc["half_hours"]])
        log["actions"].append(f"issued forecast {target_day.date()} (run {fc['weather_run']})")

    publish_summary(st)
    st.write_json(f"logs/{now.tz_convert('UTC'):%Y%m%dT%H%MZ}.json", log)
    return log


def publish_summary(st: Store) -> None:
    """One small file for the public page: all scores and the latest forecast."""
    scores = [st.read_json(p) for p in st.list("scores/")]
    fcs = st.list("forecasts/")
    latest = st.read_json(fcs[-1]) if fcs else None
    last_scored = scores[-1]["day"] if scores else None
    last_scored_fc = st.read_json(f"forecasts/{last_scored}.json") if last_scored else None
    table = [{"day": s["day"], "model": (s["model"] or {}).get("mape"),
              "rte_final": (s["rte_final"] or {}).get("mape"),
              "rte_at_issue": (s["rte_at_issue"] or {}).get("mape"),
              "weather_run": s["weather_run"]} for s in scores]
    both = [t for t in table if t["model"] is not None and t["rte_final"] is not None]
    st.write_json("public/summary.json", {
        "updated_utc": datetime.now(timezone.utc).isoformat(),
        "days_scored": len(table),
        "mean_mape_model": round(float(np.mean([t["model"] for t in both])), 3) if both else None,
        "mean_mape_rte": round(float(np.mean([t["rte_final"] for t in both])), 3) if both else None,
        "scores": table,
        "latest_forecast": latest,
        "last_scored": None if not last_scored else {
            "day": last_scored,
            "times_utc": [h["time_utc"] for h in last_scored_fc["half_hours"]],
            "forecast_mw": [h["forecast_mw"] for h in last_scored_fc["half_hours"]],
            "actual_mw": scores[-1]["actual_mw"],
            "rte_final_mw": scores[-1]["rte_final_mw"],
        },
    })

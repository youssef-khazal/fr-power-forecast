"""Load and align the raw data: consumption, RTE's forecast, weather, calendar.

Everything is kept in UTC internally; "day d" means a calendar day in Europe/Paris time.
"""
from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
# POWERFC_DATA lets the cloud job use a temporary folder; locally it is <repo>/data
RAW = Path(os.environ.get("POWERFC_DATA", ROOT / "data")) / "raw"
TZ = "Europe/Paris"
WEATHER_VARS = ["temperature_2m", "cloud_cover", "shortwave_radiation", "wind_speed_10m"]


def cities() -> pd.DataFrame:
    cfg = json.loads((ROOT / "config" / "cities.json").read_text(encoding="utf-8"))
    df = pd.DataFrame(cfg["cities"])
    df["weight"] = df["population"] / df["population"].sum()
    return df


# ---------------------------------------------------------------- consumption
def _read_eco2mix(name: str) -> pd.DataFrame:
    df = pd.read_csv(RAW / name, sep=";", parse_dates=["date_heure"])
    df = df.rename(columns={"date_heure": "time"}).set_index("time").sort_index()
    df.index = df.index.tz_convert("UTC")
    return df[["consommation", "prevision_j1", "prevision_j"]]


def consumption(series: str) -> pd.DataFrame:
    """Half-hourly consumption and RTE forecasts, UTC index.

    series = "consolidated" (2012 to 31 Aug 2026, consolidated/definitive values) or
    "realtime" (from 1 Sep 2026; values at :00 and :30 of the 15-minute series).
    """
    if series == "consolidated":
        df = _read_eco2mix("eco2mix_cons_def.csv")
    elif series == "realtime":
        df = _read_eco2mix("eco2mix_tr.csv")
    else:
        raise ValueError(series)
    df = df[~df.index.duplicated(keep="last")]
    df = df[df.index.minute.isin([0, 30])]
    full = pd.date_range(df.index.min(), df.index.max(), freq="30min", tz="UTC")
    return df.reindex(full)


# ---------------------------------------------------------------- weather
def _weighted(frames: dict[str, pd.DataFrame]) -> pd.DataFrame:
    w = cities().set_index("city")["weight"]
    out = None
    for city, df in frames.items():
        part = df[WEATHER_VARS] * w[city]
        out = part if out is None else out.add(part, fill_value=np.nan)
    return out


@lru_cache(maxsize=1)
def observed_weather() -> pd.DataFrame:
    """Population-weighted national weather that actually happened (ERA5), hourly, UTC."""
    frames = {}
    for city in cities()["city"]:
        j = json.loads((RAW / "weather" / "observed" / f"{city}.json").read_text())
        df = pd.DataFrame(j["hourly"])
        df.index = pd.to_datetime(df.pop("time")).dt.tz_localize("UTC")
        frames[city] = df
    return _weighted(frames).dropna()


def forecast_run(run_day: pd.Timestamp) -> pd.DataFrame | None:
    """Population-weighted national weather forecast from the ECMWF 00 UTC run of run_day.

    Returns 72 hourly values (UTC) or None if the run is not available.
    """
    path = RAW / "weather" / "forecast" / f"run_{run_day:%Y-%m-%d}T00.json"
    if not path.exists():
        return None
    j = json.loads(path.read_text())
    frames = {}
    for city, loc in zip(cities()["city"], j):
        df = pd.DataFrame(loc["hourly"])
        df.index = pd.to_datetime(df.pop("time")).dt.tz_localize("UTC")
        frames[city] = df
    return _weighted(frames)


# ---------------------------------------------------------------- calendar
@lru_cache(maxsize=1)
def public_holidays() -> pd.DatetimeIndex:
    j = json.loads((RAW / "jours_feries_metropole.json").read_text(encoding="utf-8"))
    return pd.DatetimeIndex(sorted(pd.to_datetime(list(j))))


def day_type(days: pd.DatetimeIndex) -> pd.DataFrame:
    """Calendar flags for local calendar days (naive dates)."""
    hol = public_holidays()
    d = pd.DataFrame(index=days)
    d["holiday"] = d.index.isin(hol).astype(int)
    prev_hol = (d.index - pd.Timedelta(days=1)).isin(hol)
    next_hol = (d.index + pd.Timedelta(days=1)).isin(hol)
    d["after_holiday"] = prev_hol.astype(int)
    d["before_holiday"] = next_hol.astype(int)
    dow = d.index.dayofweek
    # bridge day ("pont"): a Monday before a Tuesday holiday or a Friday after a Thursday holiday
    d["bridge"] = (((dow == 0) & next_hol) | ((dow == 4) & prev_hol)).astype(int)
    # Christmas to New Year period, when demand behaves like a long holiday
    md = d.index.month * 100 + d.index.day
    d["year_end"] = ((md >= 1224) | (md <= 102)).astype(int)
    return d

"""Build one row per half-hour of each target day d, using only what is known at 10:00
Europe/Paris on day d-1.

Consumption is arranged as a table: one row per local calendar day, one column per
half-hour slot of local clock time (slot 0 = 00:00, slot 47 = 23:30). On clock-change days
the missing slot is empty and the repeated slot is averaged.

Weather comes from one of two sources:
  "forecast"  what was forecast at the time: day d and d-1 from the ECMWF 00 UTC run of
              d-1, day d-2 from the run of d-2 (all issued before 10:00 on d-1);
  "observed"  the weather that actually happened (ERA5): the usual, optimistic backtest.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import data

SLOTS = 48
KNOWN_SLOTS_D1 = 18  # consumption of d-1 known up to 08:30 (published by 09:00)


def day_slot_table(series: pd.Series) -> pd.DataFrame:
    """UTC half-hourly series -> table indexed by local date with columns 0..47."""
    local = series.tz_convert(data.TZ)
    frame = pd.DataFrame({
        "date": local.index.tz_localize(None).normalize(),
        "slot": local.index.hour * 2 + local.index.minute // 30,
        "value": local.values,
    })
    table = frame.groupby(["date", "slot"])["value"].mean().unstack("slot")
    return table.reindex(columns=range(SLOTS))


def slot_times(day: pd.Timestamp) -> pd.DatetimeIndex:
    """UTC timestamps of the half-hours of local day `day` (46, 48 or 50 values)."""
    start = pd.Timestamp(day).tz_localize(data.TZ)
    end = (pd.Timestamp(day) + pd.Timedelta(days=1)).tz_localize(data.TZ)
    return pd.date_range(start.tz_convert("UTC"), end.tz_convert("UTC"), freq="30min",
                         inclusive="left")


def _weather_half_hourly(hourly: pd.DataFrame) -> pd.DataFrame:
    full = pd.date_range(hourly.index.min(), hourly.index.max(), freq="30min", tz="UTC")
    return hourly.reindex(full).interpolate(limit=1)


_OBSERVED_CACHE: dict = {}


def _observed_half_hourly() -> pd.DataFrame:
    if "hh" not in _OBSERVED_CACHE:
        _OBSERVED_CACHE["hh"] = _weather_half_hourly(data.observed_weather())
    return _OBSERVED_CACHE["hh"]


def weather_for_day(day: pd.Timestamp, source: str) -> tuple[pd.DataFrame, dict] | None:
    """Half-hourly weather for local day d, plus daily summaries of d, d-1 and d-2."""
    d = pd.Timestamp(day)
    if source == "observed":
        hh = _observed_half_hourly()
        get = {k: hh for k in ("d", "d1", "d2")}
    elif source == "forecast":
        run1 = data.forecast_run(d - pd.Timedelta(days=1))
        run2 = data.forecast_run(d - pd.Timedelta(days=2))
        if run1 is None or run2 is None:
            return None
        get = {"d": _weather_half_hourly(run1), "d1": _weather_half_hourly(run1),
               "d2": _weather_half_hourly(run2)}
    else:
        raise ValueError(source)

    def local_day(frame: pd.DataFrame, k: int) -> pd.DataFrame:
        return frame.reindex(slot_times(d - pd.Timedelta(days=k)))

    wd = local_day(get["d"], 0)
    if wd["temperature_2m"].isna().any():
        return None
    w1 = local_day(get["d1"], 1)["temperature_2m"]
    w2 = local_day(get["d2"], 2)["temperature_2m"]
    if w1.isna().all() or w2.isna().all():
        return None
    t = wd["temperature_2m"]
    daily = {
        "temp_mean_d": t.mean(), "temp_min_d": t.min(), "temp_max_d": t.max(),
        "temp_mean_d1": w1.mean(), "temp_mean_d2": w2.mean(),
        "cloud_mean_d": wd["cloud_cover"].mean(),
        "radiation_sum_d": wd["shortwave_radiation"].sum() / 2,
    }
    return wd, daily


def build(target: pd.DataFrame, days: pd.DatetimeIndex, source: str,
          ratio_target: bool = True) -> pd.DataFrame:
    """Feature rows for every half-hour of each day in `days`.

    target: half-hourly frame from data.consumption() (column "consommation").
    Days whose inputs are incomplete are skipped (reported by the caller).
    """
    table = day_slot_table(target["consommation"])
    rte = target["prevision_j1"]
    cal = data.day_type(pd.DatetimeIndex(sorted(set(days)
                                                | set(days - pd.Timedelta(days=7))
                                                | set(days - pd.Timedelta(days=2)))))
    rows = []
    for d in days:
        d = pd.Timestamp(d)
        prev = {k: d - pd.Timedelta(days=k) for k in (1, 2, 7, 8)}
        if not all(p in table.index for p in prev.values()):
            continue
        week = table.reindex(pd.date_range(d - pd.Timedelta(days=8), d - pd.Timedelta(days=2)))
        level = np.nanmean(week.values)
        lag2, lag7 = table.loc[prev[2]], table.loc[prev[7]]
        morning1 = table.loc[prev[1], :KNOWN_SLOTS_D1 - 1]
        morning8 = table.loc[prev[8], :KNOWN_SLOTS_D1 - 1]
        if (not np.isfinite(level) or morning1.isna().all() or morning8.isna().all()
                or lag2.isna().all() or lag7.isna().all()):
            continue
        w = weather_for_day(d, source)
        if w is None:
            continue
        wd, daily = w
        times = slot_times(d)
        local = times.tz_convert(data.TZ)
        slots = local.hour * 2 + local.minute // 30
        c = cal.loc[d]
        frame = pd.DataFrame({
            "time": times,
            "day": d,
            "slot": slots,
            "dow": d.dayofweek,
            "doy_sin": np.sin(2 * np.pi * d.dayofyear / 365.25),
            "doy_cos": np.cos(2 * np.pi * d.dayofyear / 365.25),
            "holiday": c["holiday"], "bridge": c["bridge"],
            "before_holiday": c["before_holiday"], "after_holiday": c["after_holiday"],
            "year_end": c["year_end"],
            "lag7_holiday": cal.loc[prev[7], "holiday"] | cal.loc[prev[7], "bridge"],
            "lag2_holiday": cal.loc[prev[2], "holiday"] | cal.loc[prev[2], "bridge"],
            "level": level,
            "lag7": lag7.reindex(slots).values / level,
            "lag2": lag2.reindex(slots).values / level,
            "lag2_daymean": np.nanmean(lag2.values) / level,
            "lag7_daymean": np.nanmean(lag7.values) / level,
            "morning_trend": np.nanmean(morning1.values) / np.nanmean(morning8.values),
            "last_known": morning1.dropna().iloc[-1] / level,
            "temp": wd["temperature_2m"].values,
            "cloud": wd["cloud_cover"].values,
            "radiation": wd["shortwave_radiation"].values,
            "wind": wd["wind_speed_10m"].values,
            **daily,
        })
        frame["heating"] = np.clip(15 - frame["temp"], 0, None)
        frame["cooling"] = np.clip(frame["temp"] - 22, 0, None)
        frame["y"] = target["consommation"].reindex(times).values
        frame["rte_j1"] = rte.reindex(times).values
        rows.append(frame)
    out = pd.concat(rows, ignore_index=True)
    out["target"] = out["y"] / out["level"] if ratio_target else out["y"]
    if not ratio_target:
        for col in ["lag7", "lag2", "lag2_daymean", "lag7_daymean", "last_known"]:
            out[col] = out[col] * out["level"]
    return out


FEATURES_NO_WEATHER = [
    "slot", "dow", "doy_sin", "doy_cos", "holiday", "bridge", "before_holiday",
    "after_holiday", "year_end", "lag7_holiday", "lag2_holiday", "lag7", "lag2",
    "lag2_daymean", "lag7_daymean", "morning_trend", "last_known",
]
FEATURES_WEATHER = FEATURES_NO_WEATHER + [
    "temp", "cloud", "radiation", "wind", "temp_mean_d", "temp_min_d", "temp_max_d",
    "temp_mean_d1", "temp_mean_d2", "cloud_mean_d", "radiation_sum_d", "heating", "cooling",
]

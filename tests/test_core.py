"""Unit tests of the calendar handling, the scores and the write-once store (no data download needed)."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from powerfc import data, features, models  # noqa: E402


def test_slot_times_follow_clock_changes():
    assert len(features.slot_times(pd.Timestamp("2026-01-15"))) == 48
    assert len(features.slot_times(pd.Timestamp("2026-03-29"))) == 46  # spring forward
    assert len(features.slot_times(pd.Timestamp("2026-10-25"))) == 50  # fall back
    first = features.slot_times(pd.Timestamp("2026-01-15"))[0]
    assert first == pd.Timestamp("2026-01-14 23:00", tz="UTC")  # local midnight in winter


def test_day_slot_table_has_48_slots_and_averages_the_repeated_hour():
    times = features.slot_times(pd.Timestamp("2026-10-25"))
    series = pd.Series(np.arange(len(times), dtype=float), index=times)
    table = features.day_slot_table(series)
    assert list(table.columns) == list(range(48))
    row = table.loc[pd.Timestamp("2026-10-25")]
    assert row.notna().all()
    # 02:00-02:30 local happens twice that night; the table keeps their mean
    assert row[4] == pytest.approx((series.iloc[4] + series.iloc[6]) / 2)


def test_spring_forward_day_leaves_the_missing_hour_empty():
    times = features.slot_times(pd.Timestamp("2026-03-29"))
    table = features.day_slot_table(pd.Series(1.0, index=times))
    row = table.loc[pd.Timestamp("2026-03-29")]
    assert row.isna().sum() == 2 and row[4:6].isna().all()


def test_daily_scores():
    rows = pd.DataFrame({"day": ["d1"] * 2 + ["d2"] * 2, "y": [100.0, 200.0, 100.0, 100.0]})
    pred = np.array([110.0, 180.0, 100.0, 100.0])
    s = models.daily_scores(rows, pred)
    assert s.loc["d1", "mape"] == pytest.approx(10.0)  # mean of 10% and 10%
    assert s.loc["d1", "mae"] == pytest.approx(15.0)
    assert s.loc["d1", "bias"] == pytest.approx(-5.0)
    assert s.loc["d1", "peak_err"] == pytest.approx(-20.0)  # 180 vs 200
    assert s.loc["d2", "mape"] == 0
    out = models.summary(s)
    assert out["days"] == 2 and out["mape"] == pytest.approx(5.0)


def test_week_block_bootstrap_of_a_constant_is_that_constant():
    idx = pd.date_range("2026-01-05", periods=28, freq="D")
    lo, hi = models.week_block_bootstrap(pd.Series(0.4, index=idx), n=200)
    assert lo == pytest.approx(0.4) and hi == pytest.approx(0.4)


def test_bridge_days_and_holidays(monkeypatch):
    hol = pd.DatetimeIndex(["2026-05-14", "2026-12-25"])  # Ascension (Thursday), Christmas (Friday)
    monkeypatch.setattr(data, "public_holidays", lambda: hol)
    d = data.day_type(pd.date_range("2026-05-13", "2026-05-16"))
    assert d.loc["2026-05-14", "holiday"] == 1
    assert d.loc["2026-05-15", "bridge"] == 1  # Friday after a Thursday holiday
    assert d.loc["2026-05-13", "before_holiday"] == 1
    assert data.day_type(pd.DatetimeIndex(["2026-12-28"])).loc["2026-12-28", "year_end"] == 1


def test_store_writes_a_forecast_only_once(tmp_path, monkeypatch):
    monkeypatch.setenv("POWERFC_STORE", str(tmp_path))
    monkeypatch.delenv("POWERFC_BUCKET", raising=False)
    monkeypatch.delenv("POWERFC_PREFIX", raising=False)
    from powerfc.store import Store
    st = Store()
    st.write_json("forecasts/2026-12-16.json", {"day": "2026-12-16"}, once=True)
    with pytest.raises(FileExistsError):
        st.write_json("forecasts/2026-12-16.json", {"day": "changed"}, once=True)
    assert st.read_json("forecasts/2026-12-16.json")["day"] == "2026-12-16"


def test_incomplete_weather_run_is_rejected():
    from powerfc import live
    ok = [{"hourly": {"temperature_2m": [1.0, 2.0]}}]
    gap = [{"hourly": {"temperature_2m": [1.0, None]}}]
    assert live._run_is_complete(json.dumps(ok).encode())
    assert not live._run_is_complete(json.dumps(gap).encode())
    assert not live._run_is_complete(b"not json")

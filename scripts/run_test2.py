"""Test 2: the live model on RTE's real-time series, against RTE's own day-ahead forecast.
Run once at go-live (docs/live.md section 2). Refuses to run unless everything is committed.

Usage: python scripts/run_test2.py --last-day YYYY-MM-DD
Writes results/test2/test2.json and results/test2/daily_mape.csv
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from powerfc import data, features, live, models  # noqa: E402

ROOT = data.ROOT
RES = ROOT / "results" / "test2"
FIRST_DAY = "2026-09-09"


def guard() -> str:
    import os
    env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}
    run = lambda *a: subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True,
                                    env=env).stdout.strip()
    dirty = run("status", "--porcelain", "--", "src", "scripts", "config", "docs")
    if dirty or not run("ls-files", "docs/live.md", "scripts/run_test2.py"):
        sys.exit("Refusing to run: commit docs/live.md and the code first.\n" + dirty)
    return run("rev-parse", "--short", "HEAD")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--last-day", required=True)
    a = ap.parse_args()
    commit = guard()
    model = (lgb.Booster(model_file=str(ROOT / "data" / "models" / "live_M_v1.txt")),
             features.FEATURES_WEATHER)
    days = pd.date_range(FIRST_DAY, a.last_day, freq="D")
    frames, skipped = [], []
    for d in days:
        cutoff = (d - pd.Timedelta(days=1) + pd.Timedelta(hours=live.CUTOFF_HOUR)
                  ).tz_localize(data.TZ).tz_convert("UTC")
        rows = features.build(live.realtime_until(cutoff), pd.DatetimeIndex([d]), "forecast")
        if rows.empty:
            skipped.append(str(d.date()))
            continue
        real = data.consumption("realtime")
        rows["y"] = real["consommation"].reindex(rows["time"]).to_numpy()
        rows["pred"] = models.predict(model, rows)
        frames.append(rows)
    rows = pd.concat(frames, ignore_index=True)
    ours = models.daily_scores(rows, rows["pred"])
    rte = models.daily_scores(rows, rows["rte_j1"])
    common = ours.index.intersection(rte.index)
    ours, rte = ours.loc[common], rte.loc[common]
    ratio = ours["mape"].mean() / rte["mape"].mean()
    diff = ours["mape"] - rte["mape"]
    out = {
        "commit": commit, "first_day": FIRST_DAY, "last_day": a.last_day,
        "days_scored": int(len(common)), "days_skipped": skipped,
        "model": models.summary(ours), "rte_final": models.summary(rte),
        "P4": {"ratio_model_to_rte": float(ratio),
               "diff_points_ci95": models.week_block_bootstrap(diff),
               "rte_better": bool(rte["mape"].mean() < ours["mape"].mean()),
               "held": bool(rte["mape"].mean() < ours["mape"].mean() and 1.2 <= ratio <= 2.5)},
        "model_better_days": int((diff < 0).sum()),
    }
    RES.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({"model": ours["mape"], "rte_final": rte["mape"]}).to_csv(RES / "daily_mape.csv")
    (RES / "test2.json").write_text(json.dumps(out, indent=2, default=float))
    print(json.dumps(out, indent=2, default=float))


if __name__ == "__main__":
    main()

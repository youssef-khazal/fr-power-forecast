"""Build and save feature tables (data/features/*.parquet).

  python scripts/build_features.py train        2012-01-10 .. 2024-08-31, observed weather
  python scripts/build_features.py validation   2024-09-01 .. 2025-08-31, both weather sources

The test periods are built by scripts/run_test.py only.
"""
import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from powerfc import data, features  # noqa: E402

OUT = data.ROOT / "data" / "features"
PERIODS = {
    "train": ("2012-01-10", "2024-08-31"),
    "validation": ("2024-09-01", "2025-08-31"),
}


def run(name: str, source: str, series: str = "consolidated") -> None:
    start, end = PERIODS[name]
    days = pd.date_range(start, end, freq="D")
    t0 = time.time()
    rows = features.build(data.consumption(series), days, source)
    built = rows["day"].nunique()
    out = OUT / f"{name}_{source}.parquet"
    rows.to_parquet(out)
    print(f"{out.name}: {built} of {len(days)} days, {len(rows)} rows, {time.time() - t0:.0f}s")
    missing = sorted(set(days) - set(pd.to_datetime(rows["day"].unique())))
    if missing:
        print("  days skipped (incomplete inputs):", [d.date().isoformat() for d in missing][:20],
              "..." if len(missing) > 20 else "")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    which = sys.argv[1]
    if which == "train":
        run("train", "observed")
    elif which == "validation":
        run("validation", "observed")
        run("validation", "forecast")

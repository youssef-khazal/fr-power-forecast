"""Download weather for the cities in config/cities.json from Open-Meteo (CC BY 4.0).

Two sources:
  observed   ERA5 reanalysis (archive API): the weather that actually happened, 2012 onwards.
  forecast   ECMWF IFS HRES forecasts as issued (Single Runs API): the 00 UTC run of each day,
             72 hours ahead, from 14 March 2024. The run of day d-1 is what a forecaster issuing
             at 10:00 Paris on d-1 could use.

The script is resumable: files already downloaded are skipped. It stops at the first refusal
(HTTP 429) so the free non-commercial quota (10,000 calls/day) is respected; run it again later.

Usage:
  python scripts/download_weather.py observed
  python scripts/download_weather.py forecast --start 2024-08-30 --end 2026-12-09 [--max-runs 400]
"""
import argparse
import json
import time
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = json.loads((ROOT / "config" / "cities.json").read_text(encoding="utf-8"))
OUT = ROOT / "data" / "raw" / "weather"


def coords() -> tuple[str, str]:
    lats = ",".join(str(c["lat"]) for c in CONFIG["cities"])
    lons = ",".join(str(c["lon"]) for c in CONFIG["cities"])
    return lats, lons


def get(url: str, retries: int = 5, wait: int = 70) -> bytes:
    """Fetch a URL; on HTTP 429 (per-minute limit) wait and try again, then give up."""
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(url, timeout=300) as response:
                return response.read()
        except urllib.error.HTTPError as e:
            if e.code != 429 or attempt == retries:
                raise
            time.sleep(wait)
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            # dropped connection: try again shortly
            if attempt == retries:
                raise
            time.sleep(20)


def observed(start: str, end: str) -> None:
    folder = OUT / "observed"
    folder.mkdir(parents=True, exist_ok=True)
    hourly = ",".join(CONFIG["variables"])
    for c in CONFIG["cities"]:
        out = folder / f"{c['city']}.json"
        if out.exists():
            continue
        url = (
            "https://archive-api.open-meteo.com/v1/archive"
            f"?latitude={c['lat']}&longitude={c['lon']}&start_date={start}&end_date={end}"
            f"&hourly={hourly}&models=era5&timezone=GMT"
        )
        out.write_bytes(get(url))
        print("observed", c["city"], flush=True)
        time.sleep(60)


def forecast(start: date, end: date, max_runs: int) -> None:
    folder = OUT / "forecast"
    folder.mkdir(parents=True, exist_ok=True)
    lats, lons = coords()
    hourly = ",".join(CONFIG["variables"])
    done = 0
    day = start
    while day <= end and done < max_runs:
        out = folder / f"run_{day.isoformat()}T00.json"
        if not out.exists():
            url = (
                "https://single-runs-api.open-meteo.com/v1/forecast"
                f"?latitude={lats}&longitude={lons}&hourly={hourly}"
                f"&models=ecmwf_ifs&run={day.isoformat()}T00:00&forecast_days=3&timezone=GMT"
            )
            try:
                out.write_bytes(get(url))
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    print("quota reached, stopping at", day)
                    return
                body = e.read().decode(errors="replace")[:200]
                (folder / f"missing_{day.isoformat()}T00.txt").write_text(f"{e.code} {body}")
                print("missing run", day, e.code)
            done += 1
            time.sleep(1.5)
        day += timedelta(days=1)
    print("forecast runs downloaded this time:", done, "last day checked:", day - timedelta(days=1))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("source", choices=["observed", "forecast"])
    p.add_argument("--start")
    p.add_argument("--end")
    p.add_argument("--max-runs", type=int, default=10_000)
    a = p.parse_args()
    if a.source == "observed":
        observed(a.start or "2011-12-25", a.end or date.today().isoformat())
    else:
        forecast(date.fromisoformat(a.start), date.fromisoformat(a.end), a.max_runs)

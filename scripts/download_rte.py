"""Download the national eCO2mix data from ODRE (RTE, Licence Ouverte 2.0).

Two datasets:
  eco2mix-national-cons-def  consolidated + definitive data, 2012 onwards, 30-minute steps
  eco2mix-national-tr        real-time data, current months only, 15-minute steps

The real-time dataset only keeps recent months, so every download is also saved under a
dated name (data/raw/archive/) to keep the history that RTE later replaces.

Usage: python scripts/download_rte.py
"""
from datetime import datetime, timezone
from pathlib import Path
import shutil
import urllib.request

BASE = "https://odre.opendatasoft.com/api/explore/v2.1/catalog/datasets"
FIELDS = "date_heure,nature,consommation,prevision_j1,prevision_j"
RAW = Path(__file__).resolve().parents[1] / "data" / "raw"
DATASETS = {
    "eco2mix-national-cons-def": "eco2mix_cons_def.csv",
    "eco2mix-national-tr": "eco2mix_tr.csv",
}


def download(dataset: str, out: Path) -> None:
    url = f"{BASE}/{dataset}/exports/csv?select={FIELDS}&delimiter=%3B&timezone=UTC"
    with urllib.request.urlopen(url, timeout=300) as response, open(out, "wb") as f:
        shutil.copyfileobj(response, f)


if __name__ == "__main__":
    RAW.mkdir(parents=True, exist_ok=True)
    (RAW / "archive").mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%MZ")
    for dataset, name in DATASETS.items():
        out = RAW / name
        download(dataset, out)
        shutil.copy(out, RAW / "archive" / f"{out.stem}_{stamp}.csv")
        print(f"{dataset} -> {out}")

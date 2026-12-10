"""Entry point of the daily cloud job (also runs locally, writing to data/store/).

Environment:
  POWERFC_MODEL        path or gs:// URI of the model file (default data/models/live_M_v1.txt)
  POWERFC_BUCKET       Cloud Storage bucket (cloud mode); unset = local folder data/store/
  POWERFC_BQ_DATASET   BigQuery dataset (optional)
  POWERFC_DATA         working folder for downloads (the cloud job uses /tmp/powerfc)
  POWERFC_NOW          pretend "now" (ISO time, Europe/Paris), for tests only

Usage: python scripts/daily_job.py
"""
import json
import os
import sys
import tempfile
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from powerfc import data, live  # noqa: E402


def model_file() -> str:
    uri = os.environ.get("POWERFC_MODEL", str(data.ROOT / "data" / "models" / "live_M_v1.txt"))
    if not uri.startswith("gs://"):
        return uri
    from google.cloud import storage
    bucket, name = uri[5:].split("/", 1)
    local = Path(tempfile.gettempdir()) / Path(name).name
    storage.Client().bucket(bucket).blob(name).download_to_filename(str(local))
    return str(local)


if __name__ == "__main__":
    now = os.environ.get("POWERFC_NOW")
    now = pd.Timestamp(now).tz_localize(data.TZ) if now else None
    print(json.dumps(live.daily(model_file(), now), indent=1))

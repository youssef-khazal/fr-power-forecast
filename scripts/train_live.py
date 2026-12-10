"""Fit the model used live: M with the settings of docs/model_choice.md, refitted on every day
up to 31 Aug 2026 (training + validation + Test 1 years, consolidated target, observed weather).

The run is recorded with MLflow (parameters, data range, file hash) when MLflow is installed.

Usage: python scripts/train_live.py
Writes data/models/live_M_v1.txt
"""
import hashlib
import os
import shutil
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from powerfc import data, models  # noqa: E402

FEAT = data.ROOT / "data" / "features"
OUT = data.ROOT / "data" / "models" / "live_M_v1.txt"
ROUNDS = 3992  # docs/model_choice.md


def main() -> None:
    parts = [pd.read_parquet(FEAT / f) for f in
             ("train_observed.parquet", "validation_observed.parquet", "test1_observed.parquet")]
    rows = pd.concat(parts, ignore_index=True).dropna(subset=["target"])
    model, cols = models.fit(rows, True, ROUNDS)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    model.save_model(str(OUT))
    digest = hashlib.sha256(OUT.read_bytes()).hexdigest()[:16]
    info = {"rows": len(rows), "first_day": str(rows["day"].min().date()),
            "last_day": str(rows["day"].max().date()), "rounds": ROUNDS, "sha256_16": digest}
    print(info)
    try:
        import mlflow
    except ImportError:
        print("MLflow not installed: run not recorded")
        return
    # MLFLOW_DIR: where the tracking database lives (default: the repository). SQLite needs to
    # delete its journal files; where that is not allowed, use a temporary folder and copy back.
    track = Path(os.environ.get("MLFLOW_DIR", data.ROOT))
    mlflow.set_tracking_uri(f"sqlite:///{(track / 'mlflow.db').as_posix()}")
    if mlflow.get_experiment_by_name("fr-power-forecast") is None:
        mlflow.create_experiment("fr-power-forecast",
                                 artifact_location=(track / "mlartifacts").as_uri())
    mlflow.set_experiment("fr-power-forecast")
    with mlflow.start_run(run_name="live_M_v1"):
        mlflow.log_params({**models.PARAMS, **info, "features": ",".join(cols)})
        mlflow.log_artifact(str(OUT))
        for f in ("validation_v1.json",):
            mlflow.log_artifact(str(data.ROOT / "results" / f))
    print("recorded in MLflow:", track)


if __name__ == "__main__":
    main()

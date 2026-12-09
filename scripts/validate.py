"""Model choices on the validation year (2024-09-01 .. 2025-08-31). Never touches the tests.

Steps:
  1. choose the number of boosting rounds by early stopping on the last training year
     (2023-09 .. 2024-08), fitting on the years before;
  2. refit on all training years with that number of rounds;
  3. score B0, B1, M and RTE on the validation year, with M fed the weather forecast
     (honest) and the weather that actually happened (the usual backtest).

Usage: python scripts/validate.py [--tag NAME] [--raw-target]
Writes results/validation_<tag>.json
"""
import argparse
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from powerfc import data, models  # noqa: E402

FEAT = data.ROOT / "data" / "features"
RES = data.ROOT / "results"


def to_raw(rows: pd.DataFrame) -> pd.DataFrame:
    rows = rows.copy()
    for col in ["lag7", "lag2", "lag2_daymean", "lag7_daymean", "last_known"]:
        rows[col] = rows[col] * rows["level"]
    rows["target"] = rows["y"]
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="v1")
    ap.add_argument("--raw-target", action="store_true")
    ap.add_argument("--lr", type=float, default=None)
    ap.add_argument("--max-rounds", type=int, default=4000)
    a = ap.parse_args()
    ratio = not a.raw_target
    params = {"learning_rate": a.lr} if a.lr else None

    train = pd.read_parquet(FEAT / "train_observed.parquet").dropna(subset=["target"])
    v_obs = pd.read_parquet(FEAT / "validation_observed.parquet")
    v_fc = pd.read_parquet(FEAT / "validation_forecast.parquet")
    if not ratio:
        train, v_obs, v_fc = to_raw(train), to_raw(v_obs), to_raw(v_fc)
    days = sorted(set(v_fc["day"]) & set(v_obs["day"]))
    v_obs = v_obs[v_obs["day"].isin(days)].reset_index(drop=True)
    v_fc = v_fc[v_fc["day"].isin(days)].reset_index(drop=True)

    inner_cut = pd.Timestamp("2023-09-01")
    fit_part, inner = train[train["day"] < inner_cut], train[train["day"] >= inner_cut]
    results = {"tag": a.tag, "ratio_target": ratio, "params": params,
               "max_rounds": a.max_rounds, "validation_days": len(days)}
    preds = {"B0": models.b0_same_day_last_week(v_fc)}
    for name, weather in (("B1", False), ("M", True)):
        rounds = models.best_rounds(fit_part, inner, weather, params, a.max_rounds)
        model = models.fit(train, weather, rounds, params)
        results[f"rounds_{name}"] = int(rounds)
        if weather:
            preds["M_forecast_weather"] = models.predict(model, v_fc, ratio)
            preds["M_observed_weather"] = models.predict(model, v_obs, ratio)
            imp = pd.Series(model[0].feature_importance("gain"), index=model[1])
            results["M_top_features"] = (imp / imp.sum()).sort_values(ascending=False).head(10).round(3).to_dict()
        else:
            preds["B1"] = models.predict(model, v_fc, ratio)
    preds["RTE_vs_consolidated"] = v_fc["rte_j1"].to_numpy()

    daily = {k: models.daily_scores(v_fc, p) for k, p in preds.items()}
    results["scores"] = {k: models.summary(d) for k, d in daily.items()}
    cal = data.day_type(pd.DatetimeIndex(days))
    m = daily["M_forecast_weather"]["mape"]
    winter = m.index.month.isin([12, 1, 2])
    summer = m.index.month.isin([6, 7, 8])
    special = (cal["holiday"] | cal["bridge"]).reindex(m.index).astype(bool)
    weekday = (~special) & (m.index.dayofweek < 5)
    results["M_forecast_mape_by_group"] = {
        "winter": round(m[winter].mean(), 3), "summer": round(m[summer].mean(), 3),
        "holiday_or_bridge": round(m[special].mean(), 3), "ordinary_weekday": round(m[weekday].mean(), 3),
    }
    leak = daily["M_forecast_weather"]["mape"] - daily["M_observed_weather"]["mape"]
    results["leak_mape_points"] = round(leak.mean(), 3)
    results["leak_ci95"] = [round(x, 3) for x in models.week_block_bootstrap(leak, n=2000)]
    RES.mkdir(exist_ok=True)
    (RES / f"validation_{a.tag}.json").write_text(json.dumps(results, indent=2, default=str))
    print(json.dumps(results, indent=2, default=str))


if __name__ == "__main__":
    main()

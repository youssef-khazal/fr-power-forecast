"""Test 1 (2025-09-01 .. 2026-08-31, consolidated target), run once with the committed plan
and model choice. Steps, run in order:

  python scripts/run_test.py build      features for T1 (weather forecast and observed weather)
  python scripts/run_test.py fit        refit B1 and M on training + validation years
  python scripts/run_test.py score      scores, predictions P1, P2, P3, P6
  python scripts/run_test.py retrain K  P7: M refitted with all data before month K (0..11)
  python scripts/run_test.py report     P7 and P8, final summary

Every step refuses to run if the code, plan or model choice have uncommitted changes.
"""
import json
import subprocess
import sys
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
from scipy.stats import spearmanr

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from powerfc import data, features, models  # noqa: E402

ROOT = data.ROOT
FEAT, RES, MOD = ROOT / "data" / "features", ROOT / "results" / "test1", ROOT / "data" / "models"
T1 = ("2025-09-01", "2026-08-31")
ROUNDS = {"B1": 336, "M": 3992}  # fixed in docs/model_choice.md


def guard() -> str:
    env = {"GIT_OPTIONAL_LOCKS": "0"}
    run = lambda *a: subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True,
                                    env={**__import__("os").environ, **env}).stdout.strip()
    dirty = run("status", "--porcelain", "--", "src", "scripts", "config", "docs")
    tracked = run("ls-files", "docs/model_choice.md", "docs/plan.md", "scripts/run_test.py")
    if dirty or len(tracked.splitlines()) < 3:
        sys.exit("Refusing to run: commit the plan, model choice and code first.\n" + dirty)
    return run("rev-parse", "--short", "HEAD")


def training_rows() -> pd.DataFrame:
    parts = [pd.read_parquet(FEAT / "train_observed.parquet"),
             pd.read_parquet(FEAT / "validation_observed.parquet")]
    return pd.concat(parts, ignore_index=True).dropna(subset=["target"])


def load_t1(source: str) -> pd.DataFrame:
    return pd.read_parquet(FEAT / f"test1_{source}.parquet")


def common_days(a: pd.DataFrame, b: pd.DataFrame):
    days = sorted(set(a["day"]) & set(b["day"]))
    return (a[a["day"].isin(days)].reset_index(drop=True),
            b[b["day"].isin(days)].reset_index(drop=True))


def booster(name: str):
    m = lgb.Booster(model_file=str(MOD / f"t1_{name}.txt"))
    cols = features.FEATURES_WEATHER if name == "M" else features.FEATURES_NO_WEATHER
    return m, cols


def step_build() -> None:
    days = pd.date_range(*T1, freq="D")
    target = data.consumption("consolidated")
    for source in ("forecast", "observed"):
        rows = features.build(target, days, source)
        rows.to_parquet(FEAT / f"test1_{source}.parquet")
        print(source, rows["day"].nunique(), "of", len(days), "days")


def step_fit() -> None:
    MOD.mkdir(parents=True, exist_ok=True)
    train = training_rows()
    for name, weather in (("B1", False), ("M", True)):
        model, _ = models.fit(train, weather, ROUNDS[name])
        model.save_model(str(MOD / f"t1_{name}.txt"))
        print("fitted", name)


def step_score(commit: str) -> None:
    RES.mkdir(parents=True, exist_ok=True)
    fc, obs = common_days(load_t1("forecast"), load_t1("observed"))
    preds = {
        "B0": models.b0_same_day_last_week(fc),
        "B1": models.predict(booster("B1"), fc),
        "M_forecast_weather": models.predict(booster("M"), fc),
        "M_observed_weather": models.predict(booster("M"), obs),
        "RTE_vs_consolidated": fc["rte_j1"].to_numpy(),
    }
    daily = {k: models.daily_scores(fc, p) for k, p in preds.items()}
    pd.DataFrame({k: d["mape"] for k, d in daily.items()}).to_csv(RES / "daily_mape.csv")
    out = fc[["time", "day", "y", "rte_j1"]].copy()
    for k in ("B0", "B1", "M_forecast_weather", "M_observed_weather"):
        out[k] = preds[k]
    out.to_parquet(RES / "predictions.parquet")

    m = daily["M_forecast_weather"]["mape"]
    m_obs = daily["M_observed_weather"]["mape"]
    b0, b1 = daily["B0"]["mape"], daily["B1"]["mape"]
    idx = m.index
    winter, summer = idx.month.isin([12, 1, 2]), idx.month.isin([6, 7, 8])
    cal = data.day_type(pd.DatetimeIndex(idx))
    special = (cal["holiday"] | cal["bridge"]).astype(bool).to_numpy()
    weekday = (~special) & (idx.dayofweek < 5)
    leak = m - m_obs
    rel = lambda a, b: float((a.mean() - b.mean()) / a.mean())
    r = {
        "commit": commit, "days": len(m),
        "scores": {k: models.summary(d) for k, d in daily.items()},
        "M_by_group": {"winter": m[winter].mean(), "summer": m[summer].mean(),
                       "holiday_or_bridge": m[special].mean(), "ordinary_weekday": m[weekday].mean()},
    }
    leak_rel = rel(m, m_obs)
    leak_w, leak_s = rel(m[winter], m_obs[winter]), rel(m[summer], m_obs[summer])
    r["P1"] = {"overstatement_relative": leak_rel, "winter": leak_w, "summer": leak_s,
               "points": leak.mean(), "points_ci95": models.week_block_bootstrap(leak),
               "held": bool(0.10 <= leak_rel <= 0.40 and leak_w > leak_s)}
    r["P2"] = {"ratio_M_to_B0": m.mean() / b0.mean(), "held": bool(m.mean() <= 0.5 * b0.mean())}
    r["P3"] = {"reduction_vs_B1": rel(b1, m), "diff_ci95": models.week_block_bootstrap(b1 - m),
               "held": bool(rel(b1, m) >= 0.15)}
    hb, wd = m[special].mean(), m[weekday].mean()
    r["P6"] = {"holiday_or_bridge": hb, "ordinary_weekday": wd, "ratio": hb / wd,
               "n_special_days": int(special.sum()), "held": bool(hb >= 2 * wd)}
    (RES / "test1.json").write_text(json.dumps(r, indent=2, default=float))
    print(json.dumps(r, indent=2, default=float))


def step_retrain(k: int) -> None:
    month = pd.Timestamp(T1[0]) + pd.DateOffset(months=k)
    nxt = month + pd.DateOffset(months=1)
    train = training_rows()
    t1_obs = load_t1("observed").dropna(subset=["target"])
    train = pd.concat([train, t1_obs[t1_obs["day"] < month]], ignore_index=True)
    model = models.fit(train, True, ROUNDS["M"])
    fc = load_t1("forecast")
    part = fc[(fc["day"] >= month) & (fc["day"] < nxt)].reset_index(drop=True)
    out = part[["time", "day", "y"]].copy()
    out["M_monthly"] = models.predict(model, part)
    (RES / "retrain").mkdir(parents=True, exist_ok=True)
    out.to_parquet(RES / "retrain" / f"month_{k:02d}.parquet")
    print("month", month.date(), "rows", len(out))


def psi(ref: np.ndarray, cur: np.ndarray, bins: int = 10) -> float:
    edges = np.unique(np.quantile(ref, np.linspace(0, 1, bins + 1)))
    if len(edges) < 3:
        return 0.0
    edges[0], edges[-1] = -np.inf, np.inf
    p = np.histogram(ref, edges)[0] / len(ref)
    q = np.histogram(cur, edges)[0] / len(cur)
    p, q = np.clip(p, 1e-4, None), np.clip(q, 1e-4, None)
    return float(np.sum((q - p) * np.log(q / p)))


def step_report() -> None:
    r = json.loads((RES / "test1.json").read_text())
    preds = pd.read_parquet(RES / "predictions.parquet")
    monthly = pd.concat([pd.read_parquet(p) for p in sorted((RES / "retrain").glob("month_*.parquet"))])
    if monthly["day"].nunique() != preds["day"].nunique():
        sys.exit("retrain step incomplete")
    merged = preds.merge(monthly[["time", "M_monthly"]], on="time")
    static = models.daily_scores(merged, merged["M_forecast_weather"])["mape"]
    retr = models.daily_scores(merged, merged["M_monthly"])["mape"]
    gain = float((static.mean() - retr.mean()) / static.mean())
    r["P7"] = {"static": static.mean(), "monthly_retrain": retr.mean(), "relative_gain": gain,
               "diff_ci95": models.week_block_bootstrap(static - retr), "held": bool(gain < 0.10)}

    ref = training_rows()
    cur = load_t1("forecast")
    cols = [c for c in features.FEATURES_WEATHER if c != "dow"]
    weeks = cur.groupby(pd.Grouper(key="day", freq="W-SUN"))
    score = {}
    for wk, g in weeks:
        if len(g):
            score[wk] = max(psi(ref[c].to_numpy(), g[c].to_numpy()) for c in cols)
    score = pd.Series(score)
    weekly_mape = static.groupby(pd.Grouper(freq="W-SUN")).mean().reindex(score.index)
    rho = spearmanr(score, weekly_mape).statistic
    r["P8"] = {"spearman": float(rho), "weeks": int(len(score)), "held": bool(rho < 0.3)}
    r["P8_weekly"] = {str(k.date()): [round(score[k], 3), round(weekly_mape[k], 3)] for k in score.index}
    (RES / "test1.json").write_text(json.dumps(r, indent=2, default=float))
    print(json.dumps({k: r[k] for k in ("P1", "P2", "P3", "P6", "P7", "P8")}, indent=2, default=float))


if __name__ == "__main__":
    commit = guard()
    step = sys.argv[1]
    if step == "build":
        step_build()
    elif step == "fit":
        step_fit()
    elif step == "score":
        step_score(commit)
    elif step == "retrain":
        step_retrain(int(sys.argv[2]))
    elif step == "report":
        step_report()

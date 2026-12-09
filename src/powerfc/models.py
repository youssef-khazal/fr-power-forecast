"""Baselines, the LightGBM model, and the scores used in the plan."""
from __future__ import annotations

import lightgbm as lgb
import numpy as np
import pandas as pd

from .features import FEATURES_NO_WEATHER, FEATURES_WEATHER

PARAMS = dict(
    objective="l1",          # absolute error, close to the MAPE used for scoring
    learning_rate=0.03,
    num_leaves=63,
    min_child_samples=50,
    subsample=0.8,
    subsample_freq=1,
    colsample_bytree=0.8,
    reg_lambda=1.0,
    verbose=-1,
    seed=0,
)


def b0_same_day_last_week(rows: pd.DataFrame) -> np.ndarray:
    return (rows["lag7"] * rows["level"]).to_numpy()


def fit(train: pd.DataFrame, weather: bool, rounds: int, params: dict | None = None):
    cols = FEATURES_WEATHER if weather else FEATURES_NO_WEATHER
    p = {**PARAMS, **(params or {})}
    ds = lgb.Dataset(train[cols], train["target"], categorical_feature=["dow"],
                     free_raw_data=False)
    return lgb.train(p, ds, num_boost_round=rounds), cols


def best_rounds(train: pd.DataFrame, inner_val: pd.DataFrame, weather: bool,
                params: dict | None = None, max_rounds: int = 4000) -> int:
    """Number of boosting rounds chosen on an inner validation year (early stopping)."""
    cols = FEATURES_WEATHER if weather else FEATURES_NO_WEATHER
    p = {**PARAMS, **(params or {})}
    dtr = lgb.Dataset(train[cols], train["target"], categorical_feature=["dow"])
    dva = lgb.Dataset(inner_val[cols], inner_val["target"], reference=dtr)
    booster = lgb.train(p, dtr, num_boost_round=max_rounds, valid_sets=[dva],
                        callbacks=[lgb.early_stopping(200, verbose=False)])
    return booster.best_iteration


def predict(model_cols, rows: pd.DataFrame, ratio_target: bool = True) -> np.ndarray:
    model, cols = model_cols
    pred = model.predict(rows[cols])
    return pred * rows["level"].to_numpy() if ratio_target else pred


# ---------------------------------------------------------------- scores
def daily_scores(rows: pd.DataFrame, pred: np.ndarray) -> pd.DataFrame:
    """One line per day: MAPE (%), MAE (MW), bias (MW), peak error (MW)."""
    df = pd.DataFrame({"day": rows["day"].to_numpy(), "y": rows["y"].to_numpy(),
                       "p": np.asarray(pred, dtype=float)}).dropna()
    df["ape"] = (df["p"] - df["y"]).abs() / df["y"]
    df["err"] = df["p"] - df["y"]
    g = df.groupby("day")
    out = pd.DataFrame({
        "mape": g["ape"].mean() * 100,
        "mae": g["err"].apply(lambda e: e.abs().mean()),
        "bias": g["err"].mean(),
        "peak_err": g.apply(lambda x: x["p"].max() - x["y"].max(), include_groups=False),
    })
    return out


def summary(daily: pd.DataFrame) -> dict:
    return {
        "days": int(len(daily)),
        "mape": round(float(daily["mape"].mean()), 3),
        "mae_mw": round(float(daily["mae"].mean()), 1),
        "bias_mw": round(float(daily["bias"].mean()), 1),
        "peak_abs_err_mw": round(float(daily["peak_err"].abs().mean()), 1),
    }


def week_block_bootstrap(diff: pd.Series, n: int = 10_000, seed: int = 0) -> tuple[float, float]:
    """95% interval of the mean of a daily series, resampling whole weeks."""
    rng = np.random.default_rng(seed)
    weeks = pd.Series(diff.to_numpy(), index=pd.DatetimeIndex(diff.index)).groupby(
        pd.Grouper(freq="W-SUN"))
    blocks = [g.to_numpy() for _, g in weeks if len(g)]
    k = len(blocks)
    means = np.empty(n)
    for i in range(n):
        pick = rng.integers(0, k, k)
        means[i] = np.concatenate([blocks[j] for j in pick]).mean()
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))

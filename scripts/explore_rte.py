"""Data check run before the plan was written (9 Dec 2026).

Downloads nothing: reads the two eCO2mix exports saved in data/raw/ and prints
coverage, missing values, and the error of RTE's own day-ahead forecast (prevision_j1)
against each version of the measured consumption.

No model is fitted here. These numbers describe the data and RTE's forecast only.

Usage: python scripts/explore_rte.py
Inputs (see scripts/download_rte.py):
  data/raw/eco2mix_cons_def.csv   consolidated + definitive data, 2012 onwards (30 min)
  data/raw/eco2mix_tr.csv         real-time data, current months only (15 min)
"""
from pathlib import Path

import pandas as pd

RAW = Path(__file__).resolve().parents[1] / "data" / "raw"


def load(name: str) -> pd.DataFrame:
    df = pd.read_csv(RAW / name, sep=";", parse_dates=["date_heure"])
    return df.sort_values("date_heure").set_index("date_heure")


def describe(label: str, df: pd.DataFrame) -> None:
    print(f"\n=== {label}: {df.index.min()} -> {df.index.max()}")
    print(df.reset_index().groupby("nature")["date_heure"].agg(["min", "max", "count"]))
    cons = df["consommation"].dropna()
    print("most common step between consumption values:",
          cons.index.to_series().diff().value_counts().index[0])
    both = df.dropna(subset=["consommation", "prevision_j1"])
    err = both["prevision_j1"] - both["consommation"]
    table = pd.DataFrame({
        "bias_MW": err.resample("YE").mean(),
        "MAE_MW": err.abs().resample("YE").mean(),
        "MAPE_%": (err.abs() / both["consommation"]).resample("YE").mean() * 100,
    }).round(1)
    table.index = table.index.year
    print("RTE day-ahead forecast vs this consumption series (by year):")
    print(table.tail(8).to_string())
    monthly = pd.DataFrame({
        "bias_MW": err.resample("ME").mean(),
        "MAPE_%": (err.abs() / both["consommation"]).resample("ME").mean() * 100,
    }).round(1)
    monthly.index = monthly.index.strftime("%Y-%m")
    print("by month (last 20):")
    print(monthly.tail(20).to_string())


if __name__ == "__main__":
    describe("consolidated + definitive", load("eco2mix_cons_def.csv"))
    describe("real-time", load("eco2mix_tr.csv"))

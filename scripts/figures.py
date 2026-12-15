"""Draw the README figures from the saved test results (no model is run here).

Usage: python scripts/figures.py
Reads results/test1/test1.json, results/test2/daily_mape.csv; writes docs/images/*.png.
"""
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "images"
BLUE, ORANGE, GREY = "#257de0", "#f47230", "#9c9c9c"
TEXT, TEXT2, GRID = "#191919", "#666666", "#e6e6e6"

plt.rcParams.update({
    "font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": TEXT2,
    "xtick.color": TEXT2, "ytick.color": TEXT2, "axes.titlecolor": TEXT,
    "axes.titlesize": 11, "axes.titleweight": "bold", "axes.titlelocation": "left",
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "axes.grid.axis": "y", "grid.color": GRID, "grid.linewidth": 0.8,
    "savefig.dpi": 160, "savefig.bbox": "tight", "figure.facecolor": "white",
})


def test1_scores():
    s = json.loads((ROOT / "results" / "test1" / "test1.json").read_text())["scores"]
    rows = [("Same day last week", s["B0"]["mape"], GREY),
            ("LightGBM, no weather", s["B1"]["mape"], GREY),
            ("LightGBM + weather forecast (honest)", s["M_forecast_weather"]["mape"], BLUE),
            ("LightGBM + weather that happened", s["M_observed_weather"]["mape"], "#9ec5f2")]
    fig, ax = plt.subplots(figsize=(7.5, 2.8))
    labels, vals, cols = zip(*rows)
    ys = range(len(rows))[::-1]
    ax.barh(list(ys), vals, color=cols, height=0.6, zorder=3)
    for y, v in zip(ys, vals):
        ax.text(v + 0.08, y, f"{v:.2f}%", va="center", fontsize=9, color=TEXT)
    ax.set_yticks(list(ys), labels)
    ax.tick_params(axis="y", length=0)
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", visible=True)
    ax.set_xlim(0, 7.3)
    ax.xaxis.set_major_formatter(lambda x, _: f"{x:.0f}%")
    ax.set_title("Test 1 (Sep 2025 - Aug 2026, 363 days): average daily error (MAPE)")
    fig.savefig(OUT / "test1_scores.png")
    plt.close(fig)


def test2_vs_rte():
    d = pd.read_csv(ROOT / "results" / "test2" / "daily_mape.csv", parse_dates=["day"]).set_index("day")
    fig, ax = plt.subplots(figsize=(8, 3.4))
    for col, color, name in (("model", BLUE, "This model"), ("rte_final", ORANGE, "RTE day-ahead (final)")):
        ax.plot(d.index, d[col], color=color, lw=0, marker="o", ms=3, alpha=0.35, zorder=2)
        roll = d[col].rolling(7, center=True, min_periods=4).mean()
        ax.plot(d.index, roll, color=color, lw=2, zorder=3)
        ax.annotate(f"{name}: {d[col].mean():.2f}%", (d.index[-1], roll.dropna().iloc[-1]), xytext=(6, 0),
                    textcoords="offset points", va="center", fontsize=9, color=TEXT)
    ax.set_ylim(0, None)
    ax.yaxis.set_major_formatter(lambda y, _: f"{y:.0f}%")
    ax.set_title("Test 2 (9 Sep - 11 Dec 2026, real-time series): daily error, this model vs RTE")
    fig.text(0.01, -0.02, "Dots: each day's MAPE; lines: 7-day average; label: mean over the 94 days. "
             "Data: RTE eCO2mix (Licence Ouverte), Open-Meteo (CC BY 4.0).", fontsize=8, color=TEXT2)
    fig.savefig(OUT / "test2_vs_rte.png")
    plt.close(fig)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    test1_scores()
    test2_vs_rte()
    print("written:", sorted(p.name for p in OUT.glob("*.png")))

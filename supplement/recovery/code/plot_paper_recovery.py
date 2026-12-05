#!/usr/bin/env python3
"""Turn the frozen-cohort recovery files into two manuscript figures."""
import argparse
from pathlib import Path

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("n5", type=Path)
parser.add_argument("n3", type=Path)
parser.add_argument("figures", type=Path)
args = parser.parse_args()
args.figures.mkdir(parents=True, exist_ok=True)
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False, "pdf.fonttype": 42})
colors = ["#082a45", "#a65a25", "#296857", "#725579"]
paths = pd.read_csv(args.n5 / "fit_window_daily_paths.csv", parse_dates=["date_utc", "fit_start", "fit_end"])
fig, ax = plt.subplots(figsize=(7.6, 3.35), layout="constrained")
ax.axhline(0, color=".6", linewidth=.8)
ax.axvspan(pd.Timestamp("2024-07-18"), pd.Timestamp("2024-07-24"), color="#819fae", alpha=.19)
for color, ((start, end), group) in zip(colors, paths.groupby(["fit_start", "fit_end"], sort=False)):
    group = group.loc[group.date_utc.ge("2024-07-18")].sort_values("date_utc")
    ax.plot(group.date_utc, group.gap_account_days.cumsum(), color=color, lw=1.6,
            label=f"{start.strftime('%b %d')}–{end.strftime('%b %d')}")
ax.set(ylabel="Cumulative active account-days", xlabel="Date (UTC)")
ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
ax.legend(title="Synthetic fit window", loc="lower right", ncols=2, frameon=False, fontsize=8)
fig.savefig(args.figures / "fig_persistence.pdf")
plt.close(fig)

rates = pd.read_csv(args.n3 / "recovery_strata_phases.csv")
labels = ["Fixed restoration", "First mobile week", "Following week", "Later follow-up"]
fig, ax = plt.subplots(figsize=(7.6, 3.1), layout="constrained")
ax.axhline(100, color=".6", linewidth=.8)
for color, marker, stratum in zip(colors, ["o", "D", "s"], ["4–7 days", "8–19 days", "20+ days"]):
    series = rates.loc[rates.stratum.eq(stratum)].set_index("phase").reindex(labels).pct_of_reference
    ax.plot(range(4), series, color=color, lw=1.6, marker=marker, label=stratum)
ax.set(ylabel="Percent of own May–June weekday rate",
       xticks=range(4), xticklabels=["Jul 24–27", "Jul 28–Aug 3", "Aug 6–12", "Aug 13–Sep 4"])
ax.set_ylim(48, 131)
ax.legend(title="Active days, Jan–Apr", frameon=False, ncols=3, fontsize=8, loc="upper left")
fig.savefig(args.figures / "fig_recovery_strata.pdf")

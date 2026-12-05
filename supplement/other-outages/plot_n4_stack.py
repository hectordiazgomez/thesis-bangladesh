"""Plot the equally weighted descriptive comparison across three outages."""
import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
daily = pd.read_csv(args.input).query("-28 <= event_day <= 28")
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False, "pdf.fonttype": 42})
fig, ax = plt.subplots(figsize=(7.6, 3.1), layout="constrained")
ax.axhline(100, color=".65", lw=.8)
ax.axvline(0, color=".55", lw=1, ls="--")
ax.plot(daily.event_day, daily.treated_index_pct_of_own_prefit, color="#082a45", lw=1.6, label="Outage countries")
ax.plot(daily.event_day, daily.comparison_index_pct_of_own_prefit, color="#a65a25", lw=1.6, label="Calendar comparisons")
for index, day in enumerate((18, 22)):
    label = "Renewed outages in Venezuela" if index == 0 else None
    ax.axvline(day, color="#70445f", lw=1.1, ls=":", label=label)
    ax.annotate(f"+{day}", (day, 1), xycoords=ax.get_xaxis_transform(),
                xytext=(0, 3), textcoords="offset points", ha="center", va="bottom",
                fontsize=8, color="#70445f")
ax.set(ylabel="Activity (pre-period mean = 100)", xlabel="Days from onset")
ax.legend(loc="lower left", frameon=False)
fig.savefig(args.output)

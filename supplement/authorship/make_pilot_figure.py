"""Render the expanded N6 descriptive fixed-weight comparison from verified CSV output."""

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--daily", required=True, type=Path)
    parser.add_argument("--refitted-daily", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    rows = pd.read_csv(args.daily, parse_dates=["author_date"])
    supported = rows.dropna(subset=["bangladesh", "n5_fixed_weighted_comparator"])
    if supported.empty:
        raise ValueError("No days with complete lookup horizons are ready to plot")

    plt.rcParams.update({"font.family": "DejaVu Serif", "pdf.fonttype": 42})
    fig, ax = plt.subplots(figsize=(8.0, 3.8))
    ax.plot(rows["author_date"], rows["bangladesh"], color="#1f4e79", label="Bangladesh", lw=1.6)
    if args.refitted_daily:
        refitted = pd.read_csv(args.refitted_daily, parse_dates=["author_date"])
        ax.plot(
            refitted["author_date"], refitted["author_time_refitted_comparator"],
            color="#a95239", linestyle="--", lw=1.35, label="Author-date synthetic control",
        )
    ax.plot(
        rows["author_date"], rows["n5_fixed_weighted_comparator"], color="#666666",
        label="Fixed N5-weight comparator", linestyle=":", lw=1.25,
    )
    ax.axvspan(pd.Timestamp("2024-07-18"), pd.Timestamp("2024-07-24"), color="#e1e1e1",
               label="Main shutdown window", linewidth=0, zorder=0)
    ax.set_xlim(supported.author_date.min(), supported.author_date.max())
    ax.set_ylim(bottom=0)
    ax.set_ylabel("Observable commits per 1,000\neligible accounts")
    ax.set_xlabel("Git author date (UTC)")
    ax.grid(axis="y", color="#dadada", linewidth=0.55)
    ax.spines[["top", "right"]].set_visible(False)
    ax.xaxis.set_major_locator(mdates.AutoDateLocator(minticks=5, maxticks=9))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1.02), borderaxespad=0,
              frameon=False, ncol=2, fontsize=8)
    fig.tight_layout()
    fig.savefig(args.output, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    main()

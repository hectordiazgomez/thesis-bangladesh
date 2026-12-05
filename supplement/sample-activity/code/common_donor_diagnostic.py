"""Compare activity definitions under a shared set of donor countries."""
import argparse
from pathlib import Path

import pandas as pd

from estimate import (FIT_END, FIT_START, LEGACY_COUNTRIES, SHUTDOWN_END,
                      SHUTDOWN_START, fit, summarize)

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--legacy-panel", type=Path, required=True)
parser.add_argument("--n5", type=Path, required=True)
parser.add_argument("--output", type=Path, required=True)
args = parser.parse_args()

legacy = pd.read_parquet(args.legacy_panel, columns=["country", "date", "active_rate_pp"])
legacy.country = legacy.country.replace(LEGACY_COUNTRIES)
legacy = legacy.rename(columns={"date": "date_utc"})
frozen = pd.read_csv(args.n5 / "country_day_panel.csv", parse_dates=["date_utc"])
official = pd.read_csv(args.n5 / "weights.csv")
donors = [country for country in official.country if country in set(legacy.country)]
rows = []
for label, values in [("May–July eligibility", legacy), ("January–April eligibility", frozen)]:
    panel = values.pivot(index="date_utc", columns="country", values="active_rate_pp").sort_index()
    path, weights = fit(panel, "BD", donors, FIT_START, FIT_END)
    stats = summarize(path, SHUTDOWN_START, SHUTDOWN_END, FIT_START, FIT_END)
    early_july = path.loc["2024-07-01":"2024-07-13"].observed_rate_pp.mean()
    july_2 = path.loc["2024-07-02", "observed_rate_pp"]
    rows.append(dict(design=label, candidate_donors=" ".join(donors), **stats,
                     early_july_rate_pct=early_july, july_2_rate_pct=july_2,
                     **{f"weight_{country}": value for country, value in weights.items()}))
pd.DataFrame(rows).to_csv(args.output, index=False)

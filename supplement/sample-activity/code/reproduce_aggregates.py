#!/usr/bin/env python3
"""Verify and rebuild activity and recovery results from published counts."""
import argparse
from pathlib import Path
import subprocess
import sys

from pandas.testing import assert_frame_equal
import pandas as pd

from analyze_timing import plot as plot_timing, summarize as summarize_timing
from estimate import OWN_BASELINES, estimate, persistence_totals

ROOT = Path(__file__).resolve().parents[1]
RECOVERY = ROOT.parent / "recovery"


def expected_weekdays(daily, start, end):
    reference = daily.loc[start:end]
    groups = reference.groupby(reference.index.day_of_week)
    return pd.DataFrame({
        "reference_dates": groups.size(),
        "active_account_days": groups.sum(),
        "expected_active_accounts": groups.mean(),
    }).rename_axis("weekday_monday_zero")


def rebuild_own_weekdays(country_day):
    daily = country_day.loc[country_day.country.eq("BD")].set_index("date_utc").active_accounts
    supports, paths, summary = [], [], []
    for label, start, end in OWN_BASELINES:
        support = expected_weekdays(daily, start, end)
        supports.append(support.reset_index().assign(baseline=label))
        result = pd.DataFrame({
            "observed_active_accounts": daily,
            "expected_active_accounts": daily.index.day_of_week.map(support.expected_active_accounts),
        })
        result["gap_account_days"] = result.observed_active_accounts - result.expected_active_accounts
        result["trailing_7day_mean_gap"] = result.gap_account_days.rolling(7).mean()
        post = result.loc["2024-07-18":].copy()
        post["cumulative_gap_account_days"] = post.gap_account_days.cumsum()
        crossing = post.loc["2024-07-24":, "trailing_7day_mean_gap"].ge(0)
        first = crossing.index[crossing].min()
        summary.append({
            "baseline": label, "baseline_start": start, "baseline_end": end,
            "first_7day_mean_at_baseline": None if pd.isna(first) else first.date().isoformat(),
            **persistence_totals(post.gap_account_days),
        })
        paths.append(post.assign(baseline=label).reset_index())
    return pd.DataFrame(summary), pd.concat(paths, ignore_index=True), pd.concat(supports, ignore_index=True)


def rebuild_strata(published_counts, country_day):
    keys = ["date_utc", "stratum", "active", "eligible"]
    strata = published_counts[keys].copy()
    bd = country_day.loc[country_day.country.eq("BD")].set_index("date_utc").active_accounts
    assert strata.groupby("date_utc").active.sum().eq(bd).all()
    strata["rate_pct"] = 100 * strata.active / strata.eligible
    strata["weekday"] = strata.date_utc.dt.day_of_week
    reference_rows = strata.loc[strata.date_utc.le("2024-06-30")]
    groups = reference_rows.groupby(["stratum", "weekday"])
    reference = groups.rate_pct.mean().rename("reference_pct")
    support = groups.agg(reference_dates=("active", "size"),
                         active_account_days=("active", "sum"),
                         eligible=("eligible", "first")).join(reference).reset_index()
    strata = strata.join(reference, on=["stratum", "weekday"])
    strata["gap_pp"] = strata.rate_pct - strata.reference_pct
    return strata, support


def against_published(path, published):
    got, expected = pd.read_csv(path), pd.read_csv(published)
    assert_frame_equal(got, expected, check_dtype=False, check_exact=False, rtol=1e-7, atol=1e-7,
                       obj=published.name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Write reproduced aggregates and figures here.")
    args = parser.parse_args()
    output = args.output
    output.mkdir(parents=True, exist_ok=False)
    activity, recovery = ROOT / "data", RECOVERY / "data"
    countries = pd.read_csv(activity / "sample_counts.csv")
    panel = pd.read_csv(activity / "country_day_panel.csv", parse_dates=["date_utc"])
    assert (100 * panel.active_accounts / panel.eligible_accounts).round(11).eq(
        panel.active_rate_pp.round(11)).all()
    assert panel.groupby("country").eligible_accounts.first().eq(countries.set_index("country").eligible_accounts).all()
    matrix = panel.pivot(index="date_utc", columns="country", values="active_rate_pp")
    primary = countries.loc[countries.included_donor, "country"].to_list()
    broad = countries.loc[countries.country.ne("BD") & countries.passes_minimum &
                          countries.connectivity_status.ne("documented_national_outage"), "country"].to_list()
    n_bd = int(countries.loc[countries.country.eq("BD"), "eligible_accounts"].item())
    fitted = estimate(matrix, primary, n_bd)
    broad_fit = estimate(matrix, broad, n_bd)
    legacy = pd.read_parquet(activity / "legacy_country_day_rates.parquet")
    legacy = legacy.pivot(index="date", columns="country", values="active_rate_pp").sort_index()
    legacy.index.name = "date_utc"
    legacy_size = int(pd.read_csv(activity / "sample_comparison.csv").set_index("country").loc["BD", "legacy_eligible"])
    legacy_fit = estimate(legacy, legacy.columns.drop("BD").to_list(), legacy_size)
    tables = {
        **fitted,
        **{f"broader_screen_{key}": broad_fit[key] for key in
           ("summary", "weights", "daily_path", "persistence_fit_windows")},
        "legacy_summary": legacy_fit["summary"],
        "legacy_persistence_fit_windows": legacy_fit["persistence_fit_windows"],
    }
    tables["primary_legacy_comparison"] = pd.concat([
        legacy_fit["summary"].assign(design="legacy"), fitted["summary"].assign(design="N5"),
    ], ignore_index=True)
    tables["persistence_own_baseline"], tables["own_baseline_daily_paths"], tables["own_weekday_support"] = (
        rebuild_own_weekdays(panel)
    )

    counts = pd.read_csv(activity / "hourly_country_counts.csv", parse_dates=["hour_utc"])
    hourly = counts.assign(rate_pct=100 * counts.active / counts.eligible)
    hourly = hourly.pivot(index="hour_utc", columns="country", values="rate_pct")
    weights = fitted["weights"].set_index("country").weight
    hourly["synthetic"] = hourly[weights.index].dot(weights)
    hourly = hourly.rename(columns={"BD": "bangladesh"})
    tables["hourly_activity"] = hourly.reset_index()
    original_strata = pd.read_csv(recovery / "recovery_strata_daily.csv", parse_dates=["date_utc"])
    strata, tables["strata_weekday_support"] = rebuild_strata(original_strata, panel)
    tables["recovery_strata_daily"] = strata
    summarize_timing(fitted["daily_path"].set_index("date_utc"), hourly, strata, output)
    for name, table in tables.items():
        table.to_csv(output / f"{name}.csv", index=False)

    panel.to_csv(output / "country_day_panel.csv", index=False)
    common = output / "common_donor_diagnostic.csv"
    subprocess.run([sys.executable, str(ROOT / "code/common_donor_diagnostic.py"),
                    "--legacy-panel", str(activity / "legacy_country_day_rates.parquet"),
                    "--n5", str(output), "--output", str(common)], check=True)
    names = (*tables, "phase_table", "cutoff_hour_comparison", "recovery_strata_phases", "common_donor_diagnostic")
    for name in names:
        released = activity / f"{name}.csv"
        if not released.exists():
            released = recovery / f"{name}.csv"
        against_published(output / f"{name}.csv", released)
    subprocess.run([sys.executable, str(RECOVERY / "code/plot_paper_recovery.py"),
                    str(output), str(output), str(output)], check=True)
    plot_timing(fitted["daily_path"].set_index("date_utc"), hourly, output)
    print(f"Verified {len(names)} reproduced activity and recovery tables against the released aggregates.")


if __name__ == "__main__":
    main()

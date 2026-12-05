"""Reproduce the public authorship analyses from grouped count inputs, offline."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

import comparison_methods as comparison
import historical_methods as historical


BASE = Path(__file__).resolve().parent


def load_counts(name, total):
    table = pd.read_parquet(BASE / "count_inputs" / name)
    if not table["count"].gt(0).all() or table["count"].sum() != total:
        raise ValueError(f"Unexpected total or nonpositive group count in {name}")
    return table.loc[table.index.repeat(table["count"])].drop(columns="count").reset_index(drop=True)


def checked_csv(actual, source, output):
    expected = pd.read_csv(source)
    actual = actual.copy()
    for field in actual.select_dtypes(include=["datetime"]).columns:
        actual[field] = actual[field].dt.strftime("%Y-%m-%d")
    pd.testing.assert_frame_equal(
        actual.reset_index(drop=True), expected, check_dtype=False, rtol=2e-8, atol=1e-8,
    )
    actual.to_csv(output / source.name, index=False)


def historical_benchmark(output):
    reference = BASE / "census"
    rows = load_counts("historical_counts.parquet", 203_544).rename(
        columns={"push_hour_utc": "push_time", "author_hour_utc": "authored_time"}
    )
    rows["push_day_utc"] = rows.push_time.dt.floor("D")
    comparisons, daily = [], []
    known = rows[rows.strict_observed]
    for policy, limit in historical.POLICIES.items():
        scope = rows if limit is None else rows[rows.within_14_days_if_known]
        observed = known if limit is None else known[known.within_14_days_if_known]
        dates, cohorts = historical.metric_rows(scope, observed, limit)
        daily.extend([{"followup": policy, **row} for row in dates])
        comparisons.extend([{"followup": policy, **row} for row in cohorts])
    result = {
        "historical_ipw_benchmark.csv": historical.old_benchmark(rows),
        "daily_authorship_observation_bounds.csv": daily,
        "matched_duration_comparisons.csv": comparisons,
    }
    for name, table in result.items():
        checked_csv(pd.DataFrame(table), reference / name, output)
    complement = rows.loc[~rows.in_legacy_master]
    if (len(complement), int(complement.found.sum()), int(complement.strict_observed.sum())) != (117_479, 96_727, 82_190):
        raise ValueError("Historical complement counts disagree with the released census.")
    print("Historical census and matched-duration results verified.")


def comparative_benchmark(output):
    reference = BASE / "comparison"
    rows = load_counts("comparative_counts.parquet", 71_426)
    rows["push_time"] = rows.push_date.dt.tz_localize("UTC")
    rows["metadata_authored_time"] = rows.author_date_utc + pd.to_timedelta(
        15 * rows.july18_onset_or_later.astype("int8"), unit="h",
    )
    rows["weighted_resolved"] = rows.design_weight.where(rows.status.eq("found"), 0.0)
    rows["weighted_known"] = rows.design_weight.where(rows.known_in_scope, 0.0)
    rows["weighted_strict"] = rows.design_weight.where(rows.strict, 0.0)
    rows["weighted_attempted"] = rows.design_weight.where(rows.lookup_attempted, 0.0)
    config = json.loads((reference / "weighted-pilot-status.json").read_text(encoding="utf-8"))
    weights = pd.Series(config["n5_fixed_donor_weights"], name="weight")
    countries = ["BD", *weights.index]
    eligible = pd.Series(config["stable_eligible_by_country"], name="n5_stable_eligible")
    coverage = comparison.push_coverage(reference, countries, rows)
    panel = comparison.country_author_panel(coverage, eligible, countries, rows)
    fixed, summary = comparison.fixed_comparison(panel, weights)
    refitted_weights = comparison.refit_author_weights(panel, weights.index)
    expected_weights = pd.Series(config["author_time_refitted_donor_weights"]).reindex(weights.index)
    np.testing.assert_allclose(refitted_weights, expected_weights, rtol=2e-8, atol=1e-8)
    refitted, refitted_summary = comparison.fixed_comparison(panel, refitted_weights)
    refitted_columns = {
        "n5_fixed_weighted_comparator": "author_time_refitted_comparator",
        "gap_bd_minus_fixed": "gap_bd_minus_refitted",
    }
    result = {
        "author-date-weighted-pilot.csv": panel,
        "author-date-fixed-weight-pilot.csv": fixed,
        "author-date-refitted-pilot.csv": refitted.rename(columns=refitted_columns),
        "author-date-phase-pilot.csv": summary,
        "author-date-refitted-phase-pilot.csv": refitted_summary.rename(columns=refitted_columns),
        "author-date-fit-window-sensitivity.csv": comparison.author_fit_window_sensitivity(panel, refitted_weights),
        "author-date-fixed-design-se.csv": comparison.fixed_phase_standard_errors(
            summary, rows, panel, weights,
        ),
        "author-date-half-sample-sensitivity.csv": comparison.half_sample_sensitivity(
            coverage, eligible, countries, rows, weights,
        ),
        "push-day-observability-by-phase.csv": comparison.summarize_push_observability(reference, coverage),
        "author-date-backlog-pilot.csv": pd.DataFrame(comparison.weighted_backlog(panel, rows)),
    }
    for name, table in result.items():
        checked_csv(table, reference / name, output)
    print("Comparative authorship, backlog, variance, half-draw and fit-window checks verified.")


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--output", required=True, type=Path)
    output = args.parse_args().output
    output.mkdir(parents=True, exist_ok=False)
    historical_benchmark(output)
    comparative_benchmark(output)


if __name__ == "__main__":
    main()

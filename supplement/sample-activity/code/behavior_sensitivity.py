#!/usr/bin/env python3
"""Sensitivity excluding extreme Jan–Apr timing patterns, separately from N5."""

import argparse
from pathlib import Path

import duckdb
import pandas as pd

from estimate import (ANALYSIS_END, ELIGIBILITY_TYPES, FIT_START, MIN_DONOR_USERS,
                      PRIMARY_TYPES, TREATED, estimate, sha, write_outputs)


THRESHOLDS = {
    "minimum_actions": 1200,
    "minimum_active_hours": 365,
    "hours_per_near_continuous_day": 22,
    "minimum_near_continuous_days": 10,
    "actions_per_busy_minute": 4,
    "minimum_busy_minutes": 500,
    "minimum_days_with_activity_in_all_six_4h_utc_blocks": 10,
}


def timing_flags(features, roster):
    with duckdb.connect() as db:
        db.execute("SET memory_limit = '850MiB'")
        db.execute("SET threads = 2")
        db.execute("SET TimeZone = 'UTC'")
        db.register("frozen_roster", roster[["country", "actor_id"]].dropna())
        flags = db.execute("""
            WITH distinct_events AS (
              SELECT e.actor_id, event_id, MIN(created_at) AS ts
              FROM read_parquet(?) AS e
              JOIN frozen_roster AS r ON e.actor_id = r.actor_id AND e.country = r.country
              WHERE date_utc BETWEEN DATE '2024-01-01' AND DATE '2024-04-30'
                AND created_at >= TIMESTAMP '2024-01-01 00:00:00'
                AND created_at < TIMESTAMP '2024-05-01 00:00:00'
                AND event_type IN (SELECT UNNEST(?)) AND event_id IS NOT NULL
              GROUP BY e.actor_id, event_id
            ), minutes AS (
              SELECT actor_id, DATE_TRUNC('minute', ts) AS utc_minute, COUNT(*) AS actions
              FROM distinct_events GROUP BY 1, 2
            ), dates AS (
              SELECT actor_id, CAST(utc_minute AS DATE) AS utc_date,
                     CAST(SUM(actions) AS BIGINT) AS daily_actions,
                     COUNT(DISTINCT EXTRACT(HOUR FROM utc_minute)) AS active_hours,
                     COUNT(DISTINCT FLOOR(EXTRACT(HOUR FROM utc_minute) / 4)) AS active_four_hour_blocks,
                     COUNT(*) FILTER (WHERE actions >= ?) AS busy_minutes
              FROM minutes GROUP BY 1, 2
            ), account AS (
              SELECT actor_id, CAST(SUM(daily_actions) AS BIGINT) AS actions,
                     CAST(SUM(active_hours) AS BIGINT) AS active_hours,
                     COUNT(*) FILTER (WHERE active_hours >= ?) AS near_continuous_days,
                     CAST(SUM(busy_minutes) AS BIGINT) AS busy_minutes,
                     COUNT(*) FILTER (WHERE active_four_hour_blocks = 6) AS full_four_hour_block_days
              FROM dates GROUP BY 1
            ), candidates AS (
              SELECT *, active_hours >= ? AND near_continuous_days >= ? AS continuous_rule,
                        busy_minutes >= ? AND full_four_hour_block_days >= ? AS burst_rule
              FROM account WHERE actions >= ?
            )
            SELECT r.country, candidates.*
            FROM candidates JOIN frozen_roster AS r USING (actor_id)
            WHERE continuous_rule OR burst_rule
            ORDER BY r.country, candidates.actor_id
        """, [
            str(features), sorted(ELIGIBILITY_TYPES), THRESHOLDS["actions_per_busy_minute"],
            THRESHOLDS["hours_per_near_continuous_day"], THRESHOLDS["minimum_active_hours"],
            THRESHOLDS["minimum_near_continuous_days"], THRESHOLDS["minimum_busy_minutes"],
            THRESHOLDS["minimum_days_with_activity_in_all_six_4h_utc_blocks"], THRESHOLDS["minimum_actions"],
        ]).fetch_df()
        db.register("flagged", flags[["country", "actor_id"]])
        removed_active = db.execute("""
            SELECT flagged.country, e.date_utc, COUNT(DISTINCT e.actor_id) AS removed_active
            FROM read_parquet(?) AS e JOIN flagged USING (actor_id)
            WHERE date_utc BETWEEN CAST(? AS DATE) AND CAST(? AS DATE)
              AND event_type IN (SELECT UNNEST(?))
            GROUP BY flagged.country, e.date_utc
        """, [str(features), FIT_START, ANALYSIS_END, sorted(PRIMARY_TYPES)]).fetch_df()
    return flags, removed_active


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--features", type=Path, required=True)
    parser.add_argument("--n5", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error(f"Output already exists: {args.output}")

    roster_path = args.n5 / "eligible_accounts.parquet"
    roster = pd.read_parquet(roster_path, columns=["country", "actor_id"])
    flags, active_removed = timing_flags(args.features, roster)
    countries = pd.read_csv(args.n5 / "sample_counts.csv").set_index("country")
    countries["timing_outliers"] = flags.groupby("country").size().reindex(countries.index, fill_value=0)
    countries["behavior_eligible"] = countries.eligible_accounts - countries.timing_outliers
    panel = pd.read_csv(args.n5 / "country_day_panel.csv", parse_dates=["date_utc"])
    active_removed["date_utc"] = pd.to_datetime(active_removed.date_utc)
    panel = panel.merge(active_removed, on=["country", "date_utc"], how="left", validate="one_to_one")
    panel["active_accounts"] -= panel.removed_active.fillna(0).astype(int)
    panel["eligible_accounts"] = panel.country.map(countries.behavior_eligible)
    if panel.active_accounts.lt(0).any() or panel.active_accounts.gt(panel.eligible_accounts).any():
        raise ValueError("The behavioral removal is inconsistent with the frozen N5 actor counts.")
    if panel.eligible_accounts.eq(0).any():
        raise ValueError("A country has no remaining eligible accounts after the sensitivity.")
    panel["active_rate_pp"] = 100 * panel.active_accounts / panel.eligible_accounts
    matrix = panel.pivot(index="date_utc", columns="country", values="active_rate_pp")
    supported = (countries.index != TREATED) & countries.behavior_eligible.ge(MIN_DONOR_USERS)
    pools = {
        "strict": countries.index[supported & countries.connectivity_status.eq("clear")].tolist(),
        "broad": countries.index[supported & countries.connectivity_status.ne("documented_national_outage")].tolist(),
    }
    tables = {"sensitivity_counts": countries.reset_index(), "timing_outliers": flags}
    for scope, donors in pools.items():
        current = estimate(matrix, donors, int(countries.loc[TREATED, "behavior_eligible"]))
        for key in ("summary", "weights", "persistence_fit_windows"):
            tables[f"behavior_{scope}_{key}"] = current[key]
        before_file = "summary.csv" if scope == "strict" else "broader_screen_summary.csv"
        before = pd.read_csv(args.n5 / before_file)
        tables[f"comparison_{scope}"] = pd.concat([
            before.assign(specification="N5 explicit account identity rule"),
            current["summary"].assign(specification="N5 excluding pre-period timing outliers"),
        ], ignore_index=True)
    write_outputs(args.output, tables, {
        "feature_sha256": sha(args.features), "frozen_roster_sha256": sha(roster_path),
        "rule_window": ["2024-01-01", "2024-04-30"], "thresholds": THRESHOLDS,
        "accounts_flagged": len(flags), "stable_id_coverage": int(roster.actor_id.notna().sum()),
        "donor_pools": pools,
    })
    print(f"Behavioral timing sensitivity removed {len(flags)} accounts: {args.output}")


if __name__ == "__main__":
    main()

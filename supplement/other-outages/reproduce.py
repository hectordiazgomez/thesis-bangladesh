#!/usr/bin/env python3
"""Rebuild the central-phase comparisons and event-time indices for three outages."""

import argparse
import csv
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from statistics import mean

import numpy as np
from scipy.optimize import minimize


HERE = Path(__file__).resolve().parent


PRODUCTIVE = {
    "PushEvent", "PullRequestEvent", "PullRequestReviewEvent", "PullRequestReviewCommentEvent",
    "IssuesEvent", "ReleaseEvent", "CreateEvent",
}


COMMON_SIX = PRODUCTIVE - {"PullRequestReviewEvent"}


ELIGIBILITY_COMMENTS = {"IssueCommentEvent", "CommitCommentEvent"}


CASES = {
    "IR": {
        "case": "iran-2019", "export": "n4-iran", "onset": "2019-11-16T18:45:00+00:00",
        "phases": [
            ("core_outage", "2019-11-17", "2019-11-20"),
            ("first_network_return", "2019-11-21", "2019-11-22"),
            ("partial_fixed_return", "2019-11-23", "2019-11-26"),
            ("later_observed", "2019-11-27", "2019-12-06"),
        ],
    },
    "KZ": {
        "case": "kazakhstan-2022", "export": "n4-kazakhstan", "onset": "2022-01-05T10:30:00+00:00",
        "phases": [
            ("core_outage_with_short_returns", "2022-01-06", "2022-01-10"),
            ("regular_network_first_week", "2022-01-11", "2022-01-17"),
            ("later_observed", "2022-01-18", "2022-01-26"),
        ],
    },
    "VE": {
        "case": "venezuela-2019", "export": "n4-venezuela", "onset": "2019-03-07T20:55:00+00:00",
        "phases": [
            ("core_two_power_waves", "2019-03-08", "2019-03-11"),
            ("partial_network_return", "2019-03-12", "2019-03-12"),
            ("first_week_after_partial_return", "2019-03-13", "2019-03-19"),
            ("later_observed", "2019-03-20", "2019-03-22"),
        ],
    },
}


def dates(start, end):
    for offset in range((end - start).days + 1):
        yield start + timedelta(days=offset)


def save_csv(out, name, rows):
    with (out / name).open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


MIN_DONOR_SIZE = 1000


WINDOWS = {case: datetime.fromisoformat(config["onset"]).date() for case, config in CASES.items()}


def quoted(values):
    return ", ".join(f"'{value}'" for value in sorted(values))


def known_gaps():
    known = {case: set() for case in CASES}
    with (HERE / "archive_hour_checks.csv").open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            if row["http_status"] == "404":
                known[row["country"]].add(date.fromisoformat(row["date_utc"]))
    return known


def read_control_status(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return {(r["case"], r["country"]): r for r in csv.DictReader(stream)}


def daily_counts(con, path, gaps, common_six):
    con.read_parquet(str(path)).create_view("input_n4")
    onsets = ", ".join(f"('{case}', DATE '{onset}')" for case, onset in WINDOWS.items())
    missing = ", ".join(f"('{case}', DATE '{day}')" for case, days in gaps.items() for day in sorted(days))
    if not missing:
        raise ValueError("Expected known missing days to be frozen in the archive audit")
    con.execute(f"CREATE VIEW onsets AS SELECT * FROM (VALUES {onsets}) v(case_code, onset)")
    con.execute(f"CREATE VIEW known_missing AS SELECT * FROM (VALUES {missing}) v(case_code, day)")
    prod = COMMON_SIX if common_six else PRODUCTIVE
    con.execute(f"""
        CREATE TEMP TABLE pre_selection AS
        SELECT n4_case AS case_code, candidate_key, min(country) AS country,
               count(DISTINCT country) AS country_count,
               count(DISTINCT CAST(date_utc AS DATE)) AS eligible_days,
               bool_or(coalesce(is_explicit_bot, false) OR lower(coalesce(actor_type, '')) = 'bot') AS bot
        FROM input_n4 AS raw
        JOIN onsets AS o ON o.case_code = raw.n4_case
        WHERE CAST(date_utc AS DATE) BETWEEN o.onset - 198 AND o.onset - 79
          AND event_type IN ({quoted(prod | ELIGIBILITY_COMMENTS)})
          AND country IS NOT NULL AND candidate_key IS NOT NULL
          AND NOT EXISTS (SELECT 1 FROM known_missing AS m
              WHERE m.case_code = raw.n4_case AND m.day = CAST(date_utc AS DATE))
        GROUP BY 1, 2
    """)
    con.execute("""
        CREATE TEMP TABLE cohort AS SELECT case_code, candidate_key, country, bot
        FROM pre_selection WHERE country_count = 1 AND eligible_days >= 4
    """)
    denominators = dict(con.execute("""
        SELECT (case_code, country), (count(*) FILTER (WHERE NOT bot), count(*))
        FROM cohort GROUP BY case_code, country
    """).fetchall())
    observed_days = set(con.execute("""
        SELECT DISTINCT n4_case, CAST(date_utc AS DATE) FROM input_n4
    """).fetchall())
    pre_ambiguities = con.execute("""
        SELECT case_code, count(*) FILTER (WHERE country_count > 1),
               count(*) FILTER (WHERE country_count > 1 AND eligible_days >= 4)
        FROM pre_selection GROUP BY case_code ORDER BY case_code
    """).fetchall()
    post_disagreements = con.execute("""
        SELECT e.n4_case, count(DISTINCT e.candidate_key), count(DISTINCT e.event_id)
        FROM input_n4 e
        JOIN cohort u ON e.n4_case = u.case_code AND e.candidate_key = u.candidate_key
        JOIN onsets o ON o.case_code = e.n4_case
        WHERE NOT u.bot AND CAST(e.date_utc AS DATE) >= o.onset - 78 AND e.country != u.country
        GROUP BY e.n4_case ORDER BY e.n4_case
    """).fetchall()
    counts = dict(con.execute(f"""
        SELECT (e.n4_case, u.country, CAST(e.date_utc AS DATE)),
               (count(DISTINCT u.candidate_key) FILTER (WHERE NOT u.bot), count(DISTINCT u.candidate_key))
        FROM input_n4 e
        JOIN cohort u ON e.n4_case = u.case_code AND e.candidate_key = u.candidate_key
        JOIN onsets o ON o.case_code = e.n4_case
        WHERE CAST(e.date_utc AS DATE) BETWEEN o.onset - 78 AND o.onset + 28
          AND e.event_type IN ({quoted(prod)})
        GROUP BY 1
    """).fetchall())
    return denominators, observed_days, counts, pre_ambiguities, post_disagreements


def panel(denoms, observed, counts, gaps, screen):
    outcomes = {}
    rows = []
    for case, onset in WINDOWS.items():
        countries = sorted({country for c, country in screen if c == case} | {case})
        for country in countries:
            n, n_all = denoms.get((case, country), (0, 0))
            for day in dates(onset - timedelta(days=78), onset + timedelta(days=28)):
                seen = day not in gaps[case] and (case, day) in observed
                users, users_all = counts.get((case, country, day), (0, 0))
                rate = 100 * users / n if seen and n else None
                event_day = (day - onset).days
                outcomes[case, country, event_day] = rate
                rows.append({
                    "case": case, "country": country, "date_utc": day.isoformat(), "event_day": event_day,
                    "n_fixed": n, "n_fixed_including_explicit_bots": n_all,
                    "common_utc_source_available": seen,
                    "productive_users": users if seen else None,
                    "rate_pct": rate,
                    "rate_pct_including_explicit_bots": 100 * users_all / n_all if seen and n_all else None,
                })
    return outcomes, rows


def weights(target, donor):
    n = donor.shape[1]
    start = np.full(n, 1 / n)

    def error(w):
        diff = donor @ w - target
        return float(np.mean(diff ** 2)), 2 * donor.T @ diff / len(diff)

    result = minimize(error, start, method="SLSQP", jac=True, bounds=[(0.0, 1.0)] * n,
                      constraints=[{"type": "eq", "fun": lambda w: np.sum(w) - 1}],
                      options={"ftol": 1e-10, "maxiter": 1000})
    if not result.success or not np.isclose(sum(result.x), 1.0):
        raise RuntimeError(result.message)
    return result.x


def comparison_cases(outcomes, denoms, screen):
    entries, series, weight_rows, support = [], [], [], []
    for case, onset in WINDOWS.items():
        for pair, row in screen.items():
            if pair[0] != case:
                continue
            size = denoms.get(pair, (0, 0))
            support.append({**row, "historical_n_fixed": size[0], "historical_with_explicit_bots": size[1],
                            "donor_size_minimum_met": size[0] >= MIN_DONOR_SIZE})
        for variant, omit_before, clean_status in (
            ("verified_scope_only", -1, "strict"),
            ("exploratory_unknown", -1, "relaxed"),
            ("exploratory_omit_day_minus_1", -2, "relaxed"),
            ("exploratory_drop_any_STOP_flag", -1, "avoid_flags"),
        ):
            donors = []
            for pair, row in screen.items():
                if pair[0] != case or denoms.get(pair, (0, 0))[0] < MIN_DONOR_SIZE:
                    continue
                if row["coverage_classification"].startswith("excluded"):
                    continue
                if clean_status == "strict" and row["negative_screen_verified"].casefold() != "true":
                    continue
                if clean_status == "avoid_flags" and row["STOP_any_report_flag"].casefold() == "true":
                    continue
                donors.append(pair[1])
            fit_days = [k for k in range(-78, omit_before + 1)
                        if all(outcomes.get((case, c, k)) is not None for c in [case, *donors])]
            summary = {"case": case, "variant": variant, "n_treated": denoms.get((case, case), (0, 0))[0],
                       "n_donors": len(donors), "n_fit_days": len(fit_days),
                       "donors": " ".join(donors), "pre_RMSPE_pp": None, "holdout_pre_RMSPE_pp": None,
                       "core_first": CASES[case]["phases"][0][1], "core_last": CASES[case]["phases"][0][2],
                       "core_actual_pct": None, "core_comparison_pct": None, "core_gap_pp_exploratory": None,
                       "core_equal_weight_DiD_pp_exploratory": None, "status": "unavailable"}
            entries.append(summary)
            if len(donors) < 2 or len(fit_days) < 40:
                continue
            y = np.array([outcomes[case, case, k] for k in fit_days])
            x = np.array([[outcomes[case, c, k] for c in donors] for k in fit_days])
            w = weights(y, x)
            train = np.array([k <= -22 for k in fit_days])
            holdout = ~train
            if sum(train) >= 28 and sum(holdout) >= 10:
                head = weights(y[train], x[train])
                summary["holdout_pre_RMSPE_pp"] = float(np.sqrt(np.mean((y[holdout] - x[holdout] @ head) ** 2)))
            summary["pre_RMSPE_pp"] = float(np.sqrt(np.mean((y - x @ w) ** 2)))
            pre_equal_gap = float(np.mean(y - x.mean(axis=1)))
            summary["status"] = "exploratory_fixed_support_no_causal_interpretation"
            first = date.fromisoformat(summary["core_first"])
            last = date.fromisoformat(summary["core_last"])
            core_rows = []
            for offset in range(-78, 29):
                actual = outcomes[case, case, offset]
                values = [outcomes[case, country, offset] for country in donors]
                comparison = float(np.array(values) @ w) if all(v is not None for v in values) else None
                equal = float(np.mean(values)) if comparison is not None else None
                row = {"case": case, "variant": variant, "event_day": offset,
                       "date_utc": (onset + timedelta(days=offset)).isoformat(), "actual_pct": actual,
                       "comparison_pct": comparison, "equal_mean_pct": equal,
                       "gap_pp_exploratory": actual - comparison if None not in (actual, comparison) else None}
                series.append(row)
                if first <= onset + timedelta(days=offset) <= last and row["gap_pp_exploratory"] is not None:
                    core_rows.append(row)
            if len(core_rows) == (last - first).days + 1:
                summary["core_actual_pct"] = float(np.mean([entry["actual_pct"] for entry in core_rows]))
                summary["core_comparison_pct"] = float(np.mean([entry["comparison_pct"] for entry in core_rows]))
                summary["core_gap_pp_exploratory"] = float(np.mean([entry["gap_pp_exploratory"] for entry in core_rows]))
                summary["core_equal_weight_DiD_pp_exploratory"] = float(np.mean([
                    entry["actual_pct"] - entry["equal_mean_pct"] for entry in core_rows
                ])) - pre_equal_gap
            weight_rows.extend({"case": case, "variant": variant, "donor": c, "weight": float(weight)}
                               for c, weight in zip(donors, w))
    return entries, series, weight_rows, support


def aggregate_panel(path):
    """Read the public country-day rates and the frozen denominators."""
    outcomes, denominators = {}, {}
    with path.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            pair = row["case"], row["country"]
            count = int(row["n_fixed"]), int(row["n_fixed_including_explicit_bots"])
            if pair in denominators and denominators[pair] != count:
                raise ValueError(f"Cohort denominator changed for {pair}")
            denominators[pair] = count
            key = (*pair, int(row["event_day"]))
            if key in outcomes:
                raise ValueError(f"Duplicate case-country-day {key}")
            outcomes[key] = float(row["rate_pct"]) if row["rate_pct"] else None
    return outcomes, denominators


def stack_event_time(series, out):
    """Normalize each path by its own baseline and take equal case weights."""
    rows = [row for row in series if row["variant"] == "exploratory_omit_day_minus_1"]
    prefits = defaultdict(list)
    for row in rows:
        if -78 <= int(row["event_day"]) <= -2 and None not in (row["actual_pct"], row["comparison_pct"]):
            prefits[row["case"]].append((float(row["actual_pct"]), float(row["comparison_pct"])))
    scale = {case: (mean(a for a, _ in raw), mean(s for _, s in raw)) for case, raw in prefits.items()}
    series = defaultdict(dict)
    for row in rows:
        if None not in (row["actual_pct"], row["comparison_pct"]):
            relative = int(row["event_day"])
            case = row["case"]
            actual, comparison = scale[case]
            series[relative][case] = 100 * float(row["actual_pct"]) / actual, 100 * float(row["comparison_pct"]) / comparison
    daily = []
    for offset, values in sorted(series.items()):
        complete = set(values) == set(CASES)
        actual = mean(a for a, _ in values.values()) if complete else None
        comparison = mean(s for _, s in values.values()) if complete else None
        daily.append({
            "event_day": offset, "cases_observed": len(values), "cases_expected": len(CASES),
            "treated_index_pct_of_own_prefit": actual, "comparison_index_pct_of_own_prefit": comparison,
            "descriptive_index_gap": actual - comparison if complete else None,
        })
    save_csv(out, "stacked_descriptive_indices.csv", daily)
    summary = []
    for label, start, end in (("aligned_early_outage", 1, 4), ("aligned_later_followup", 8, 14)):
        paired = [r for r in daily if start <= r["event_day"] <= end and r["descriptive_index_gap"] is not None]
        if len(paired) != end - start + 1:
            raise ValueError(f"Incomplete overlap for {label}")
        summary.append({"window": label, "first_relative_day": start, "last_relative_day": end,
                        "cases": len(CASES), "days": len(paired),
                        "treated_index": mean(r["treated_index_pct_of_own_prefit"] for r in paired),
                        "comparison_index": mean(r["comparison_index_pct_of_own_prefit"] for r in paired),
                        "descriptive_index_gap": mean(r["descriptive_index_gap"] for r in paired)})
    save_csv(out, "stacked_descriptive_summary.csv", summary)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE / "reconstructed")
    parser.add_argument("--seven-types", action="store_true", help="Use the legacy seven-type basket")
    parser.add_argument("--events", type=Path, help="Optional independently collected event export")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    screen = read_control_status(HERE / "n4_control_screen_frozen.csv")
    if args.events:
        import duckdb

        temp = args.out / "duckdb-temps"
        temp.mkdir(exist_ok=True)
        gaps = known_gaps()
        with duckdb.connect(config={"memory_limit": "850MB", "threads": "2", "temp_directory": str(temp)}) as con:
            denoms, observed, counts, _, _ = daily_counts(con, args.events, gaps, not args.seven_types)
        outcomes, rows = panel(denoms, observed, counts, gaps, screen)
        save_csv(args.out, "calendar_country_day.csv", rows)
    else:
        variant = "expanded" if args.seven_types else "expanded-common-six"
        outcomes, denoms = aggregate_panel(HERE / variant / "calendar_country_day.csv")
    entries, series, weights_table, support = comparison_cases(outcomes, denoms, screen)
    save_csv(args.out, "calendar_comparison_summary.csv", entries)
    save_csv(args.out, "calendar_control_support.csv", support)
    if series:
        save_csv(args.out, "calendar_comparison_paths.csv", series)
        save_csv(args.out, "calendar_exploratory_weights.csv", weights_table)
        if not args.seven_types:
            stack_event_time(series, args.out)


if __name__ == "__main__":
    main()

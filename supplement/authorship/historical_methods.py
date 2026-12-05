"""Historical matched-duration and observation-bound calculations."""

import numpy as np
import pandas as pd


PUSH_START = pd.Timestamp("2024-07-01T00:00:00Z")
CALENDAR_START = pd.Timestamp("2024-07-18T00:00:00Z")
ONSET = pd.Timestamp("2024-07-18T15:00:00Z")
RESTORATION = pd.Timestamp("2024-07-24T00:00:00Z")
ARCHIVE_END = pd.Timestamp("2024-08-11T00:00:00Z")
DAY = pd.Timedelta(days=1)
COHORTS = {"july_18_23": CALENDAR_START, "from_july_18_1500": ONSET}
POLICIES = {"same_archive_cutoff": None, "fixed_14day_followup": pd.Timedelta(days=14)}


def admissible_unknown(rows, followup):
    rows = rows[rows.strict_unresolved]
    earliest = rows.push_time - followup if followup is not None else pd.Series(PUSH_START, index=rows.index)
    earliest = earliest.where(rows.authored_time.isna() | earliest.gt(rows.authored_time), rows.authored_time)
    latest = rows.push_time.where(rows.authored_time.isna() | rows.push_time.lt(rows.authored_time),
                                 rows.authored_time)
    viable = earliest.le(latest)
    return earliest[viable], latest[viable], rows.loc[viable, "push_time"]


def member(time, start, end):
    return time.ge(start) & time.lt(end)


def capacity(earliest, latest, start, end):
    return earliest.lt(end) & latest.ge(start)


def max_baseline_contribution(earliest, latest, windows):
    """Assign each unresolved pair to at most one time across overlapping windows."""
    limits = sorted({edge for window in windows for edge in window})
    weights = np.zeros(len(earliest), dtype=np.int8)
    for start, end in zip(limits, limits[1:]):
        overlap = sum(lower <= start < upper for lower, upper in windows)
        viable = capacity(earliest, latest, start, end).to_numpy()
        weights = np.maximum(weights, np.where(viable, overlap, 0))
    return float(weights.sum() / len(windows))


def metric_rows(rows, observed, followup):
    earliest, latest, unresolved_push = admissible_unknown(rows, followup)
    daily = []
    for start in pd.date_range(PUSH_START, ARCHIVE_END, inclusive="left"):
        if followup is not None and start + DAY + followup > ARCHIVE_END:
            continue
        known = int(member(observed.authored_time, start, start + DAY).sum())
        uncertain = int(capacity(earliest, latest, start, start + DAY).sum())
        daily.append({
            "author_date_utc": start.date().isoformat(),
            "strict_observed": known,
            "unresolved_pairs_admissible_on_this_date": uncertain,
            "strict_possible_upper": known + uncertain,
        })

    comparisons = []
    for cohort, start in COHORTS.items():
        windows = [(day + (start - CALENDAR_START), day + 6 * DAY)
                   for day in pd.date_range(PUSH_START, periods=6)]
        baseline = float(np.mean([member(observed.authored_time, a, b).sum() for a, b in windows]))
        baseline_upper = baseline + max_baseline_contribution(earliest, latest, windows)
        post = member(observed.authored_time, start, RESTORATION)
        known = int(post.sum())
        known_delayed = int((post & observed.push_time.ge(RESTORATION)).sum())
        possible = capacity(earliest, latest, start, RESTORATION)
        extra_delayed = int((possible & unresolved_push.ge(RESTORATION)).sum())
        extra_not_delayed = int((possible & unresolved_push.lt(RESTORATION)).sum())
        possible_upper = known + extra_delayed + extra_not_delayed
        comparison = {
            "cohort": cohort,
            "duration_days": (RESTORATION - start) / DAY,
            "strict_observed": known,
            "strict_possible_upper": possible_upper,
            "baseline_average_strict_observed": baseline,
            "baseline_average_strict_possible_upper": baseline_upper,
            "observed_only_decline_pct": 100 * (1 - known / baseline) if baseline else None,
            "decline_possible_lower_pct": 100 * (1 - possible_upper / baseline) if baseline else None,
            "decline_possible_upper_pct": 100 * (1 - known / baseline_upper) if baseline_upper else None,
            "strict_observed_delayed": known_delayed,
            "strict_possible_upper_delayed": known_delayed + extra_delayed,
            "observed_only_backlog_share_pct": 100 * known_delayed / known if known else None,
            "backlog_share_possible_lower_pct": (
                100 * known_delayed / (known + extra_not_delayed) if known + extra_not_delayed else None
            ),
            "backlog_share_possible_upper_pct": (
                100 * (known_delayed + extra_delayed) / (known + extra_delayed) if known + extra_delayed else None
            ),
            "observed_only_backlog_pct_of_baseline": 100 * known_delayed / baseline if baseline else None,
            "backlog_pct_of_baseline_possible_lower": (
                100 * known_delayed / baseline_upper if baseline_upper else None
            ),
            "backlog_pct_of_baseline_possible_upper": (
                100 * (known_delayed + extra_delayed) / baseline if baseline else None
            ),
        }
        comparisons.append(comparison)
    return daily, comparisons


def old_benchmark(rows):
    prior = rows[rows.in_legacy_master & rows.strict_observed].copy()
    targets = rows[rows.in_legacy_master].groupby("push_day_utc").size()
    prior["historical_weight"] = prior.push_day_utc.map(rows.groupby("push_day_utc").size() / targets)
    checks = []
    for cohort, start in COHORTS.items():
        windows = [(day + (start - CALENDAR_START), day + 6 * DAY)
                   for day in pd.date_range(PUSH_START, periods=6)]
        baseline = float(np.mean([
            prior.loc[member(prior.authored_time, a, b), "historical_weight"].sum()
            for a, b in windows
        ]))
        current = prior[member(prior.authored_time, start, RESTORATION)]
        delayed = int(current.push_time.ge(RESTORATION).sum())
        checks.append({
            "cohort": cohort, "strict_observed": len(current), "strict_observed_delayed": delayed,
            "legacy_ipw_baseline": baseline, "legacy_ipw_decline_pct": 100 * (1 - len(current) / baseline),
            "legacy_ipw_backlog_pct_of_baseline": 100 * delayed / baseline,
        })
    if [c["strict_observed"] for c in checks] != [2932, 1097] or [
        c["strict_observed_delayed"] for c in checks
    ] != [829, 752] or not np.isclose(checks[1]["legacy_ipw_decline_pct"], 96.347990606, atol=1e-5):
        raise ValueError("The separate historical benchmark failed to reproduce archived N6 totals.")
    return checks

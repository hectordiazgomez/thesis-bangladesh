"""Daily author-date comparison and design-only sampling variance."""

from math import sqrt

import numpy as np
import pandas as pd
from scipy.optimize import minimize, nnls


AUTHOR_START = "2024-05-01"
AUTHOR_END = "2024-09-04"
AUTHOR_FIT_END = "2024-07-17"
PRE_SUSPENSION_FIT_END = "2024-06-28"
PUSH_END = "2024-09-22"
HORIZON = 18
CUT = pd.Timestamp("2024-07-18T15:00:00Z")
RESTORE = pd.Timestamp("2024-07-24T00:00:00Z")
BD = "BD"
PUSH_KEYS = ["country", "push_date"]
PHASES = (
    ("fit_may_1_jul_17", "2024-05-01", "2024-07-17"),
    ("before_july_break", "2024-05-01", "2024-06-30"),
    ("july_before_shutdown", "2024-07-01", "2024-07-17"),
    ("shutdown_calendar", "2024-07-18", "2024-07-23"),
    ("shutdown_interior", "2024-07-19", "2024-07-22"),
    ("after_mobile_return", "2024-07-28", "2024-08-03"),
    ("recovery_through_sep_4", "2024-07-24", "2024-09-04"),
)


def simplex_weights(y, X):
    scale = 1e6 * max(1.0, float(np.abs(X).max()))
    try:
        w, _ = nnls(np.vstack([X, scale * np.ones(X.shape[1])]),
                    np.append(y, scale), maxiter=100 * X.shape[1])
        if np.isclose(w.sum(), 1, rtol=0, atol=1e-8):
            return w / w.sum()
    except (RuntimeError, np.linalg.LinAlgError, ValueError):
        pass
    # Exact simplex constraints recover degenerate fits when augmented NNLS stalls.
    def objective(w):
        residual = X @ w - y
        return 0.5 * np.mean(residual**2), X.T @ residual / len(y)

    constraint = {"type": "eq", "fun": lambda w: w.sum() - 1, "jac": lambda w: np.ones(len(w))}
    result = minimize(objective, np.full(X.shape[1], 1 / X.shape[1]), jac=True,
                      bounds=[(0, 1)] * X.shape[1], constraints=constraint,
                      method="SLSQP", options={"ftol": 1e-12, "maxiter": 2000})
    if not result.success or not np.isclose(result.x.sum(), 1, atol=1e-8, rtol=0):
        raise RuntimeError(f"Synthetic-control optimization failed: {result.message}")
    return result.x



def day(column):
    return pd.to_datetime(column, utc=True).dt.floor("D").dt.tz_localize(None)


def push_coverage(directory, countries, all_pairs):
    plan = pd.read_csv(directory / "sampling-plan.csv", parse_dates=["push_date"]).set_index(PUSH_KEYS)
    dates = pd.date_range(AUTHOR_START, PUSH_END, freq="D")
    expected = pd.MultiIndex.from_product([countries, dates], names=PUSH_KEYS)
    plan = plan.reindex(expected, fill_value=0)
    progress_fields = {
        "attempted_rows": ("lookup_attempted", "sum"),
        "unique_sampled_or_cached_rows": ("status", "size"),
        "weighted_attempted": ("weighted_attempted", "sum"),
        "weighted_resolved": ("weighted_resolved", "sum"),
        "weighted_known": ("weighted_known", "sum"),
        "weighted_strict": ("weighted_strict", "sum"),
    }
    observed = all_pairs.groupby(PUSH_KEYS).agg(**progress_fields)
    table = plan.join(observed).fillna(0.0)
    expected_n = table["sample_size"] + table["certainty_cached_pairs"]
    if not expected_n.eq(table["unique_sampled_or_cached_rows"]).all():
        raise ValueError("Number of sampled/cached rows disagrees with the frozen plan")
    table["completed"] = table["attempted_rows"].eq(expected_n)
    total = table["all_first_complete_pairs"].where(table["all_first_complete_pairs"].gt(0))
    table["known_author_metadata_fraction"] = table["weighted_known"] / total
    table["resolved_object_fraction"] = table["weighted_resolved"] / total
    return table.reset_index()


def country_author_panel(coverage, eligible, countries, all_pairs):
    strict = all_pairs[all_pairs["strict"]].copy()
    strict["author_date"] = day(strict["metadata_authored_time"])
    author = strict.groupby(["country", "author_date"])["weighted_strict"].sum()
    groups = coverage.set_index(PUSH_KEYS)["completed"]
    rows = []
    for country in countries:
        for current in pd.date_range(AUTHOR_START, AUTHOR_END, freq="D"):
            window = groups.loc[country].loc[current:current + pd.Timedelta(days=HORIZON)]
            complete = len(window) == HORIZON + 1 and bool(window.all())
            amount = float(author.get((country, current), 0.0)) if complete else None
            size = int(eligible.loc[country])
            rows.append({
                "country": country, "author_date": current, "n5_stable_eligible": size,
                "full_18_day_sampling_followup_attempted": complete,
                "weighted_known_qualifying_public_commits": amount,
                "weighted_known_commits_per_1000_stable_accounts": amount * 1000 / size if complete else None,
            })
    return pd.DataFrame(rows)


def fixed_comparison(panel, weights):
    outcome = panel.pivot(
        index="author_date", columns="country", values="weighted_known_commits_per_1000_stable_accounts"
    )
    donor_values = outcome.loc[:, weights.index]
    synthetic = donor_values.mul(weights, axis="columns").sum(axis=1, min_count=len(weights))
    comparison = pd.DataFrame({
        "bangladesh": outcome[BD],
        "n5_fixed_weighted_comparator": synthetic,
    })
    comparison["gap_bd_minus_fixed"] = comparison["bangladesh"] - synthetic
    active = comparison["gap_bd_minus_fixed"].notna()
    comparison.loc[~active] = float("nan")
    rows = []
    for label, start, end in PHASES:
        phase = comparison.loc[start:end]
        total_days = len(phase)
        with_data = phase.dropna()
        complete = len(with_data) == total_days
        means = with_data.mean() if complete else {}
        bd_mean = means.get("bangladesh")
        synthetic_mean = means.get("n5_fixed_weighted_comparator")
        rows.append({
            "phase": label, "start": start, "end": end,
            "planned_days": total_days, "all_countries_complete_days": len(with_data),
            **{key: means.get(key) for key in comparison},
            "relative_gap_percent": 100 * (bd_mean / synthetic_mean - 1) if synthetic_mean else None,
            "rmspe_commits_per_1000": sqrt(with_data["gap_bd_minus_fixed"].pow(2).mean()) if complete else None,
        })
    return comparison.reset_index(), pd.DataFrame(rows)


def refit_author_weights(panel, donors, fit_end=AUTHOR_FIT_END):
    levels = panel.pivot(
        index="author_date", columns="country", values="weighted_known_commits_per_1000_stable_accounts"
    ).loc[AUTHOR_START:fit_end, [BD, *donors]]
    if not levels.index.equals(pd.date_range(AUTHOR_START, fit_end)) or levels.isna().any().any():
        return None
    fitted = simplex_weights(levels[BD].to_numpy(), levels.loc[:, donors].to_numpy())
    return pd.Series(fitted, index=donors, name="weight")


def author_fit_window_sensitivity(panel, full_weights):
    early_weights = refit_author_weights(panel, full_weights.index, PRE_SUSPENSION_FIT_END)
    if early_weights is None:
        raise ValueError("The author-date panel lacks complete pre-suspension fitting dates.")
    rows = []
    for fit_end, weights in ((AUTHOR_FIT_END, full_weights), (PRE_SUSPENSION_FIT_END, early_weights)):
        _, phases = fixed_comparison(panel, weights)
        shutdown = phases.set_index("phase").loc["shutdown_calendar"]
        rows.append({
            "fit_start_utc": AUTHOR_START,
            "fit_end_utc": fit_end,
            "fit_days": len(pd.date_range(AUTHOR_START, fit_end)),
            "latest_publication_date_utc": (pd.Timestamp(fit_end) + pd.Timedelta(days=HORIZON)).date().isoformat(),
            "bangladesh_shutdown_rate": shutdown.bangladesh,
            "synthetic_shutdown_rate": shutdown.n5_fixed_weighted_comparator,
            "relative_shutdown_gap_pct": shutdown.relative_gap_percent,
            **{f"weight_{country}": weight for country, weight in weights.items()},
        })
    return pd.DataFrame(rows)


def ht_variance_by_country(sample, values):
    """Conditional variance for stratified expansion of a realized lookup outcome."""
    strata = sample.assign(response=values).groupby(PUSH_KEYS).agg(
        population=("frame_count", "first"),
        planned=("sample_count", "first"),
        attempted=("lookup_attempted", "sum"),
        response_variance=("response", "var"),
    )
    if not strata["planned"].eq(strata["attempted"]).all():
        raise ValueError("HT variance requires complete lookup attempts in relevant strata")
    fraction = strata["planned"] / strata["population"]
    variance = strata["population"].pow(2) * (1 - fraction) * strata["response_variance"].fillna(0.0)
    return (variance / strata["planned"]).groupby(level="country").sum()


def fixed_phase_standard_errors(summary, pairs, panel, weights):
    rows = []
    sample = pairs[pairs["origin"].eq("requires_live_api")]
    eligible = panel.groupby("country")["n5_stable_eligible"].first()
    for phase in summary.itertuples(index=False):
        if phase.all_countries_complete_days != phase.planned_days:
            continue
        start = pd.Timestamp(phase.start)
        end = pd.Timestamp(phase.end)
        push_window = sample[sample["push_date"].between(start, end + pd.Timedelta(days=HORIZON))]
        qualifies = push_window["strict"] & day(push_window["metadata_authored_time"]).between(start, end)
        variance = ht_variance_by_country(push_window, qualifies.astype(float))
        variance = (variance * (1000 / (eligible * phase.planned_days)).pow(2)).fillna(0.0)
        v_bd = variance.get(BD, 0.0)
        v_synth = (weights.pow(2) * variance.reindex(weights.index, fill_value=0.0)).sum()
        denom = phase.n5_fixed_weighted_comparator
        relative_se = None
        if denom:
            relative_se = 100 * sqrt(v_bd / denom**2 + phase.bangladesh**2 * v_synth / denom**4)
        rows.append({
            "phase": phase.phase,
            "bangladesh_design_se_per_1000": sqrt(v_bd),
            "fixed_comparator_design_se_per_1000": sqrt(v_synth),
            "gap_design_se_per_1000": sqrt(v_bd + v_synth),
            "relative_gap_design_se_pct_points": relative_se,
        })
    return pd.DataFrame(rows)


def half_sample_sensitivity(coverage, eligible, countries, pairs, fixed):
    if not pairs["lookup_attempted"].all():
        return pd.DataFrame()
    rows = []
    all_sample = pairs["origin"].eq("requires_live_api")
    census_stratum = pairs["frame_count"].eq(pairs["sample_count"])
    for parity in (1, 0):
        sampled_half = all_sample & ~census_stratum & pairs["draw_number"].mod(2).eq(parity)
        sample = pairs.loc[sampled_half | ~all_sample | census_stratum].copy()
        split = sample["origin"].eq("requires_live_api") & ~sample["frame_count"].eq(sample["sample_count"])
        n_half = sample.loc[split].groupby(PUSH_KEYS)["status"].transform("size")
        sample.loc[split, "weighted_strict"] = (
            sample.loc[split, "strict"].astype(float) * sample.loc[split, "frame_count"] / n_half
        )
        panel = country_author_panel(coverage, eligible, countries, sample)
        author_weights = refit_author_weights(panel, fixed.index)
        if author_weights is None:
            raise ValueError("Half-sample pre-treatment author-time series is incomplete")
        for name, weight in [("fixed_n5", fixed), ("refitted_author_time", author_weights)]:
            _, phases = fixed_comparison(panel, weight)
            phases = phases.rename(columns={
                "n5_fixed_weighted_comparator": "comparator_mean", "gap_bd_minus_fixed": "gap_bd_minus_comparator",
            })
            phases = phases.assign(half="odd" if parity else "even", comparator=name)
            for country in weight.index:
                phases[f"weight_{country}"] = weight.loc[country]
            rows.append(phases)
    return pd.concat(rows, ignore_index=True)


def summarize_push_observability(directory, coverage):
    payload = pd.read_csv(directory / "push-day-payload-coverage.csv", parse_dates=["push_date"])
    stats = coverage.merge(payload, on=PUSH_KEYS, how="left", validate="one_to_one")
    rows = []
    for label, start, end in PHASES:
        period = stats[stats["push_date"].between(start, end)]
        for country, country_period in period.groupby("country"):
            totals = country_period.sum(numeric_only=True)
            push_positive = totals["complete_positive_push_events"] + totals["incomplete_positive_push_events"]
            completed = bool(country_period["completed"].all())
            frame = totals["all_first_complete_pairs"]
            rows.append({
                "phase": label, "country": country, "all_sampled_metadata_attempted": completed,
                "complete_positive_push_events": int(totals["complete_positive_push_events"]),
                "recorded_positive_push_events": int(push_positive),
                "complete_share_of_recorded_positive_push_events": totals["complete_positive_push_events"] / push_positive if push_positive else None,
                "first_complete_repo_sha": int(frame),
                "weighted_resolved_object_share": totals["weighted_resolved"] / frame if completed and frame else None,
                "weighted_linked_author_valid_timestamp_share": totals["weighted_known"] / frame if completed and frame else None,
            })
    return pd.DataFrame(rows)


def weighted_backlog(panel, all_pairs):
    days = panel[panel.country.eq(BD)].set_index("author_date")
    required = days.loc["2024-07-18":"2024-07-23", "full_18_day_sampling_followup_attempted"]
    if len(required) != 6 or not required.all():
        return []
    strict = all_pairs[all_pairs["strict"] & all_pairs["country"].eq(BD)]
    rows = []
    for label, start in (("calendar", pd.Timestamp("2024-07-18T00:00:00Z")), ("onset", CUT)):
        cohort = strict[strict["metadata_authored_time"].ge(start) & strict["metadata_authored_time"].lt(RESTORE)]
        observed = cohort["design_weight"].sum()
        delayed = cohort.loc[cohort["push_time"].ge(RESTORE), "design_weight"].sum()
        fraction = delayed / observed if observed else None
        share_se = None
        if fraction is not None:
            needed = all_pairs["push_date"].between("2024-07-18", "2024-08-10")
            sample = all_pairs[needed & all_pairs["country"].eq(BD) & all_pairs["origin"].eq("requires_live_api")]
            qualifying = sample["strict"] & sample["metadata_authored_time"].ge(start) & sample["metadata_authored_time"].lt(RESTORE)
            delayed_samples = qualifying & sample["push_time"].ge(RESTORE)
            contrast = delayed_samples.astype(float) - fraction * qualifying.astype(float)
            share_se = 100 * sqrt(ht_variance_by_country(sample, contrast).get(BD, 0.0)) / observed
        rows.append({
            "cohort": label, "weighted_known_qualifying_public_commits": observed,
            "weighted_known_first_public_push_after_july_23": delayed,
            "weighted_delayed_fraction_among_known_qualifying": fraction,
            "delay_share_conditional_design_se_pct_points": share_se,
            "unweighted_qualifying_observations": len(cohort),
        })
    return rows

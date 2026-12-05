#!/usr/bin/env python3
"""Rebuild the fixed GH Archive cohort and estimate the N5/N2 comparisons."""

from __future__ import annotations

import argparse
from collections import Counter
from hashlib import file_digest
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from scipy.optimize import minimize, nnls


TREATED = "BD"
ELIGIBILITY_START, ELIGIBILITY_END = "2024-01-01", "2024-04-30"
FIT_START, FIT_END = "2024-05-01", "2024-07-17"
SHUTDOWN_START, SHUTDOWN_END = "2024-07-18", "2024-07-23"
CORE_START, CORE_END = "2024-07-19", "2024-07-22"
RECOVERY_START, ANALYSIS_END = "2024-07-24", "2024-09-04"
PRIMARY_TYPES = {
    "PushEvent", "PullRequestEvent", "PullRequestReviewEvent",
    "PullRequestReviewCommentEvent", "IssuesEvent", "ReleaseEvent", "CreateEvent",
}
ELIGIBILITY_TYPES = PRIMARY_TYPES | {"IssueCommentEvent", "CommitCommentEvent"}
MIN_DAYS, MIN_DONOR_USERS = 4, 1000
REQUIRED_FIELDS = ["country", "login", "actor_id", "date_utc", "event_type",
                   "actor_type", "is_explicit_bot"]
SCREEN_STATUSES = {"clear", "documented_national_outage", "unknown"}
FIT_WINDOWS = [
    (FIT_START, FIT_END), (FIT_START, "2024-06-30"),
    ("2024-06-20", FIT_END), ("2024-07-01", FIT_END),
]
OWN_BASELINES = [("May-June", FIT_START, "2024-06-30"),
                 ("Full pre-period", FIT_START, FIT_END),
                 ("July 1-17", "2024-07-01", FIT_END)]
LEGACY_COUNTRIES = {
    "Bangladesh": "BD", "Ghana": "GH", "Indonesia": "ID", "Jordan": "JO",
    "Kenya": "KE", "Malaysia": "MY", "Morocco": "MA", "Nepal": "NP",
    "Nigeria": "NG", "Pakistan": "PK", "Philippines": "PH", "Sri Lanka": "LK",
    "Thailand": "TH", "Tunisia": "TN", "Vietnam": "VN",
}
KEY = ["country", "account_key"]


def between(series, start, end):
    return series.between(pd.Timestamp(start), pd.Timestamp(end))


def assert_coverage(observed, start, end):
    expected = pd.date_range(start, end, freq="D")
    missing = expected.difference(pd.DatetimeIndex(observed))
    if len(missing):
        examples = ", ".join(missing[:8].strftime("%Y-%m-%d"))
        raise ValueError(f"Input has no event rows on {len(missing)} required UTC dates ({examples}).")


def normalize_events(raw, include_followup):
    events = raw[REQUIRED_FIELDS].copy()
    events["country"] = events.country.astype("string").str.strip().str.upper()
    events["login"] = events.login.astype("string").str.strip().str.lower().replace("", pd.NA)
    events["actor_id"] = events.actor_id.astype("string").str.strip().replace("", pd.NA)
    events["date_utc"] = pd.to_datetime(events.date_utc, utc=True).dt.tz_localize(None).dt.normalize()
    end = ANALYSIS_END if include_followup else ELIGIBILITY_END
    events = events.loc[between(events.date_utc, ELIGIBILITY_START, end)].copy()
    if not events.country.str.fullmatch("[A-Z]{2}", na=False).all():
        raise ValueError("The feature input must use ISO2 countries.")
    if not events.actor_id.dropna().str.fullmatch("[0-9]+").all():
        raise ValueError("Nonempty actor IDs must be numeric strings.")
    explicit_type = events.actor_type.astype("string").str.strip().str.lower().eq("bot")
    explicit_flag = events.is_explicit_bot.astype("string").str.lower().isin({"true", "1"})
    events["explicit_bot"] = explicit_type.fillna(False) | explicit_flag | events.login.str.endswith("[bot]", na=False)
    return events


def assign_accounts(events):
    """Use actor IDs when known and auditable login matches for missing IDs."""
    login_key = ["country", "login"]
    known = events.dropna(subset=["actor_id"])
    if known.groupby("actor_id").country.nunique().gt(1).any():
        raise ValueError("At least one actor ID appears across multiple frozen roster countries.")
    pre_period = between(events.date_utc, ELIGIBILITY_START, ELIGIBILITY_END)
    prior_known = known.loc[pre_period].dropna(subset=["login"])
    prior_counts = prior_known.groupby(login_key).actor_id.nunique()
    unique_prior_id = prior_known.drop_duplicates(login_key).set_index(login_key).actor_id.loc[prior_counts.eq(1)]
    login_index = pd.MultiIndex.from_frame(events[login_key])
    inferred = pd.Series(pd.array(unique_prior_id.reindex(login_index), dtype="string"), index=events.index)
    prior_matches = prior_counts.reindex(login_index).fillna(0).to_numpy()
    full_counts = known.dropna(subset=["login"]).groupby(login_key).actor_id.nunique()
    reused_login = np.where(pre_period, prior_matches, full_counts.reindex(login_index).fillna(0)) > 1
    actor_id = events.actor_id.fillna(inferred.mask(reused_login))
    login_only_pre = pd.MultiIndex.from_frame(events.loc[pre_period & (prior_matches == 0), login_key])
    prior_actor_ids = known.loc[pre_period, "actor_id"]
    # Follow-up metadata can locate an already frozen login-only key, but cannot change its pre-May membership.
    followup_login_match = (
        ~pre_period & ~reused_login & login_index.isin(login_only_pre)
        & ~events.actor_id.isin(prior_actor_ids)
    )
    actor_id = actor_id.mask(followup_login_match)
    events["account_key"] = ("id:" + actor_id).fillna("login:" + events.login.mask(reused_login))
    identity_checks = {
        "rows_without_resolvable_identity": int(events.account_key.isna().sum()),
        "rows_joined_by_unique_login_to_actor_id": int((events.actor_id.isna() & actor_id.notna()).sum()),
        "rows_with_login_only_identity": int(events.account_key.str.startswith("login:", na=False).sum()),
        "followup_rows_assigned_to_frozen_login_key": int(followup_login_match.sum()),
    }
    return events.dropna(subset=["account_key"]), identity_checks


def make_cohort(events):
    pre = events.loc[between(events.date_utc, ELIGIBILITY_START, ELIGIBILITY_END)]
    any_type = pre.loc[pre.event_type.isin(ELIGIBILITY_TYPES)]
    days = any_type.groupby(KEY, as_index=False).agg(eligible_window_days=("date_utc", "nunique"))
    bot_keys = pre.loc[pre.explicit_bot, KEY].drop_duplicates().assign(explicit_bot=True)
    accounts = days.merge(bot_keys, on=KEY, how="left", validate="one_to_one")
    accounts["explicit_bot"] = accounts.explicit_bot.eq(True)
    accounts["four_day_candidate"] = accounts.eligible_window_days.ge(MIN_DAYS)
    accounts["eligible"] = accounts.four_day_candidate & ~accounts.explicit_bot
    accounts["eligible_candidate_bot"] = accounts.four_day_candidate & accounts.explicit_bot
    counts = accounts.groupby("country").agg(
        observed_accounts=("account_key", "size"), four_day_candidates=("four_day_candidate", "sum"),
        explicit_bots_removed=("eligible_candidate_bot", "sum"), eligible_accounts=("eligible", "sum"),
    )
    ids = accounts.account_key.where(accounts.account_key.str.startswith("id:")).str.removeprefix("id:")
    cohort = accounts.loc[accounts.eligible, [*KEY, "eligible_window_days"]].assign(actor_id=ids)
    # Record aliases observed by April, before any estimated outcome.
    aliases = pre.dropna(subset=["login"])[[*KEY, "login"]].drop_duplicates()
    preferred = aliases.sort_values("login").drop_duplicates(KEY)
    return cohort.merge(preferred, on=KEY, how="left", validate="one_to_one"), counts, aliases


def freeze_donors(counts, source_countries, screen_path):
    screen = pd.DataFrame(columns=["country", "connectivity_status"])
    if screen_path:
        screen = pd.read_csv(screen_path, dtype="string").fillna("")
        screen["country"] = screen.country.str.strip().str.upper()
        screen["connectivity_status"] = screen.connectivity_status.str.strip().str.lower()
        if (screen.country.duplicated().any() or not screen.country.str.fullmatch("[A-Z]{2}").all()
                or not screen.connectivity_status.isin(SCREEN_STATUSES).all()):
            raise ValueError("Donor screen requires one ISO2 row per country with a documented status.")
    screen = screen.set_index("country")
    all_countries = pd.Index(sorted(set(counts.index) | set(screen.index) | set(source_countries)), name="country")
    inventory = counts.reindex(all_countries, fill_value=0).join(screen)
    inventory["connectivity_status"] = inventory.connectivity_status.fillna("unknown")
    inventory["passes_minimum"] = inventory.eligible_accounts.ge(MIN_DONOR_USERS)
    inventory["included_donor"] = (inventory.index != TREATED) & inventory.passes_minimum & inventory.connectivity_status.eq("clear")
    inventory["role"] = np.where(
        inventory.index == TREATED, "treated", np.where(inventory.included_donor, "donor", "outside design"),
    )
    return inventory


def outcome_panel(events, cohort):
    follows_primary = between(events.date_utc, FIT_START, ANALYSIS_END) & events.event_type.isin(PRIMARY_TYPES)
    active = (
        events.loc[follows_primary, [*KEY, "date_utc"]].drop_duplicates()
        .merge(cohort[KEY], on=KEY, how="inner", validate="many_to_one")
    )
    denom = cohort.groupby("country").size().rename("eligible_accounts")
    grid = pd.MultiIndex.from_product([pd.date_range(FIT_START, ANALYSIS_END), denom.index],
                                      names=["date_utc", "country"])
    daily = active.groupby(["date_utc", "country"]).size().reindex(grid, fill_value=0).rename("active_accounts")
    panel = daily.reset_index().merge(denom, on="country", validate="many_to_one")
    panel["active_rate_pp"] = 100 * panel.active_accounts / panel.eligible_accounts
    return panel, active


def weights(y, X):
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


def fit(panel, unit, donors, start, end):
    pre = panel.loc[start:end]
    w = pd.Series(weights(pre[unit].to_numpy(), pre[donors].to_numpy()), index=donors, name="weight")
    path = pd.DataFrame({"observed_rate_pp": panel[unit], "synthetic_rate_pp": panel[donors] @ w})
    path["gap_pp"] = path.observed_rate_pp - path.synthetic_rate_pp
    return path, w


def summarize(path, start, end, before_start, before_end):
    window = path.loc[start:end]
    pre = path.loc[before_start:before_end, "gap_pp"]
    gap = float(window.gap_pp.mean())
    synth = float(window.synthetic_rate_pp.mean())
    rmspe_before = float(np.sqrt(np.mean(pre**2)))
    rmspe_after = float(np.sqrt(np.mean(window.gap_pp**2)))
    return {
        "observed_rate_pp": float(window.observed_rate_pp.mean()), "synthetic_rate_pp": synth,
        "gap_pp": gap, "relative_effect_pct": 100 * gap / synth if synth > 0 else None,
        "pre_rmspe_pp": rmspe_before, "window_rmspe_pp": rmspe_after,
        "rmspe_ratio": rmspe_after / rmspe_before if rmspe_before > 1e-12 else None,
    }


def window_total(gap, start, end):
    return float(gap.loc[start:end].sum())


def persistence_totals(gap):
    shutdown = window_total(gap, SHUTDOWN_START, SHUTDOWN_END)
    recovery = window_total(gap, RECOVERY_START, ANALYSIS_END)
    return {"shutdown_account_days": shutdown, "recovery_account_days": recovery,
            "net_account_days": shutdown + recovery,
            "offset_percent_of_shutdown_loss": 100 * recovery / (-shutdown) if shutdown < 0 else None}


def weekday_comparison(panel, active, cohort):
    observed = panel.loc[panel.country.eq(TREATED)].set_index("date_utc").active_accounts
    treated_accounts = cohort.loc[cohort.country.eq(TREATED), "account_key"]
    treated_days = active.loc[active.country.eq(TREATED)].copy()
    treated_days["weekday"] = treated_days.date_utc.dt.day_of_week
    weekday_grid = pd.MultiIndex.from_product([treated_accounts, range(7)], names=["account_key", "weekday"])
    paths, summary = [], []
    for label, start, end in OWN_BASELINES:
        baseline_dates = pd.date_range(start, end)
        n_dates_per_weekday = pd.Series(baseline_dates.day_of_week).value_counts().sort_index()
        baseline_rows = treated_days.loc[between(treated_days.date_utc, start, end)]
        active_days = baseline_rows.groupby(["account_key", "weekday"]).size().reindex(weekday_grid, fill_value=0)
        expected = (active_days / n_dates_per_weekday.reindex(active_days.index.get_level_values("weekday")).to_numpy())
        expected = expected.groupby("weekday").sum()
        result = pd.DataFrame({"observed_active_accounts": observed,
                               "expected_active_accounts": observed.index.day_of_week.map(expected)})
        result["gap_account_days"] = result.observed_active_accounts - result.expected_active_accounts
        result["trailing_7day_mean_gap"] = result.gap_account_days.rolling(7).mean()
        post = result.loc[SHUTDOWN_START:].copy()
        post["cumulative_gap_account_days"] = post.gap_account_days.cumsum()
        crossing = post.loc[RECOVERY_START:, "trailing_7day_mean_gap"].ge(0)
        first = crossing.index[crossing].min()
        summary.append({"baseline": label, "baseline_start": start, "baseline_end": end,
                        "first_7day_mean_at_baseline": None if pd.isna(first) else first.date().isoformat(),
                        **persistence_totals(post.gap_account_days)})
        paths.append(post.assign(baseline=label).reset_index())
    return pd.DataFrame(summary), pd.concat(paths, ignore_index=True)


def rank(placebo_scores, treated_score):
    return None if pd.isna(treated_score) or placebo_scores.isna().any() else float(
        (placebo_scores >= treated_score - 1e-10).mean()
    )


def estimate(panel, donors, n_treated):
    path, main_weights = fit(panel, TREATED, donors, FIT_START, FIT_END)
    main = summarize(path, SHUTDOWN_START, SHUTDOWN_END, FIT_START, FIT_END)
    core = summarize(path, CORE_START, CORE_END, FIT_START, FIT_END)
    path["gap_account_days"] = path.gap_pp * n_treated / 100
    after = path.index >= pd.Timestamp(SHUTDOWN_START)
    path.loc[after, "cumulative_gap_account_days"] = path.loc[after, "gap_account_days"].cumsum()
    placebos, omissions = [{"country": TREATED, **main}], []
    for omitted in donors:
        alternative = [country for country in donors if country != omitted]
        if not alternative:
            continue
        placebo, _ = fit(panel, omitted, alternative, FIT_START, FIT_END)
        holdout, _ = fit(panel, TREATED, alternative, FIT_START, FIT_END)
        placebos.append({"country": omitted, **summarize(placebo, SHUTDOWN_START, SHUTDOWN_END, FIT_START, FIT_END)})
        omissions.append({"omitted_country": omitted, **summarize(holdout, SHUTDOWN_START, SHUTDOWN_END, FIT_START, FIT_END)})
    in_space = pd.DataFrame(placebos)
    rank_att, rank_rmspe = None, None
    if len(in_space) > 1:
        rank_att = rank(in_space.gap_pp.abs(), abs(main["gap_pp"]))
        rank_rmspe = rank(in_space.rmspe_ratio, main["rmspe_ratio"])
    fit_windows, weight_windows, fit_paths = [], [], []
    for start, end in FIT_WINDOWS:
        alt, fit_weights = fit(panel, TREATED, donors, start, end)
        alt["gap_account_days"] = alt.gap_pp * n_treated / 100
        fit_windows.append({"fit_start": start, "fit_end": end,
                            **summarize(alt, SHUTDOWN_START, SHUTDOWN_END, start, end),
                            **persistence_totals(alt.gap_account_days)})
        weight_windows.append(fit_weights.rename_axis("country").reset_index().assign(fit_start=start, fit_end=end))
        fit_paths.append(alt.reset_index().assign(fit_start=start, fit_end=end))
    pseudo = []
    pseudo_end = pd.Timestamp(FIT_END)
    while (pseudo_start := pseudo_end - pd.Timedelta(days=5)) >= pd.Timestamp(FIT_START) + pd.Timedelta(days=28):
        train_end = pseudo_start - pd.Timedelta(days=1)
        pseudo_path, _ = fit(panel, TREATED, donors, FIT_START, train_end)
        pseudo.append({"window_start": pseudo_start, "window_end": pseudo_end,
                       **summarize(pseudo_path, pseudo_start, pseudo_end, FIT_START, train_end)})
        pseudo_end -= pd.Timedelta(days=6)
    did = float((panel[TREATED] - panel[donors].mean(axis=1)).loc[SHUTDOWN_START:SHUTDOWN_END].mean()
                - (panel[TREATED] - panel[donors].mean(axis=1)).loc[FIT_START:FIT_END].mean())
    return {
        "summary": pd.DataFrame([
            {"window": "calendar", **main, "rank_p_abs_gap": rank_att, "rank_p_rmspe_ratio": rank_rmspe,
             "equal_weight_did_pp": did, "treated_eligible": n_treated, "donor_count": len(donors)},
            {"window": "interior", **core, "treated_eligible": n_treated, "donor_count": len(donors)},
        ]),
        "weights": main_weights.rename_axis("country").reset_index(),
        "daily_path": path.reset_index(),
        "placebo_in_space": in_space,
        "placebo_in_time": pd.DataFrame(pseudo).sort_values("window_start"),
        "leave_one_out": pd.DataFrame(omissions),
        "persistence_fit_windows": pd.DataFrame(fit_windows),
        "fit_window_weights": pd.concat(weight_windows, ignore_index=True),
        "fit_window_daily_paths": pd.concat(fit_paths, ignore_index=True),
    }


def legacy_inputs(roster_path, panel_path, cohort, aliases):
    roster = pd.read_parquet(roster_path, columns=["country", "login"])
    roster["country"] = roster.country.replace(LEGACY_COUNTRIES)
    roster["login"] = roster.login.astype("string").str.strip().str.lower()
    roster = roster.drop_duplicates(["country", "login"])
    overlap = cohort[KEY].merge(aliases, on=KEY, how="inner", validate="one_to_many")
    overlap = overlap.merge(roster, on=["country", "login"], how="inner", validate="many_to_one")
    comparison = pd.concat([
        roster.groupby("country").size().rename("legacy_eligible"),
        cohort.groupby("country").size().rename("new_eligible"),
        overlap.drop_duplicates(KEY).groupby("country").size().rename("new_accounts_with_legacy_login"),
    ], axis=1).fillna(0).astype(int).rename_axis("country").reset_index()
    if panel_path is None:
        return comparison, None
    daily = pd.read_parquet(panel_path, columns=["country", "date", "active_rate_pp"])
    daily["country"] = daily.country.replace(LEGACY_COUNTRIES)
    daily["date"] = pd.to_datetime(daily.date)
    panel = daily.pivot(index="date", columns="country", values="active_rate_pp").sort_index()
    panel.index.name = "date_utc"
    old_donors = [country for country in panel.columns if country != TREATED]
    return comparison, estimate(panel, old_donors, int(roster.country.eq(TREATED).sum()))


def sha(path):
    with path.open("rb") as input_file:
        return file_digest(input_file, "sha256").hexdigest()


def build_local_data(feature_path, scratch, include_followup):
    """Stage compact daily event flags on disk and process one country at a time."""
    limit = ANALYSIS_END if include_followup else ELIGIBILITY_END
    with TemporaryDirectory(dir=scratch) as tmp, duckdb.connect(str(Path(tmp) / "grouped.duckdb")) as db:
        db.execute("SET memory_limit = '850MiB'")
        db.execute("SET threads = 2")
        db.execute("SET preserve_insertion_order = false")
        dates = db.execute(
            "SELECT DISTINCT date_utc FROM read_parquet(?) WHERE date_utc BETWEEN ? AND ?",
            [str(feature_path), ELIGIBILITY_START, limit],
        ).fetchnumpy()["date_utc"]
        assert_coverage(dates, ELIGIBILITY_START, limit)
        db.execute("""
            CREATE TABLE daily_rows AS
            SELECT UPPER(TRIM(country)) AS country, LOWER(TRIM(login)) AS login,
                   actor_id, date_utc, event_type,
                   CASE WHEN BOOL_OR(LOWER(TRIM(actor_type)) = 'bot') THEN 'Bot'
                        ELSE MAX(actor_type) END AS actor_type,
                   BOOL_OR(is_explicit_bot) AS is_explicit_bot,
                   COUNT(actor_type) AS source_actor_type_rows
            FROM read_parquet(?)
            WHERE date_utc BETWEEN ? AND ?
            GROUP BY 1, 2, 3, 4, 5
        """, [str(feature_path), ELIGIBILITY_START, limit])
        db.execute("""
            CREATE TABLE actor_geography AS
            SELECT actor_id,
                   COUNT(DISTINCT country) FILTER (WHERE date_utc <= DATE '2024-04-30') AS pre_country_count,
                   ANY_VALUE(country) FILTER (WHERE date_utc <= DATE '2024-04-30') AS pre_country,
                   COUNT(DISTINCT country) AS all_country_count
            FROM daily_rows WHERE actor_id IS NOT NULL
            GROUP BY actor_id
        """)
        uncertain_counts = db.execute("""
            SELECT country, COUNT(DISTINCT actor_id), COUNT(*)
            FROM daily_rows JOIN actor_geography USING (actor_id)
            WHERE pre_country_count > 1
            GROUP BY country ORDER BY country
        """).fetchall()
        reassignments = db.execute("""
            SELECT country, pre_country, COUNT(DISTINCT actor_id), COUNT(*)
            FROM daily_rows JOIN actor_geography USING (actor_id)
            WHERE date_utc > DATE '2024-04-30' AND pre_country_count = 1 AND country != pre_country
            GROUP BY country, pre_country ORDER BY country, pre_country
        """).fetchall()
        ambiguous_counts = {
            "excluded_preperiod_cross_country_actor_ids": db.execute(
                "SELECT COUNT(*) FROM actor_geography WHERE pre_country_count > 1").fetchone()[0],
            "ambiguity_by_country": {
                country: {"actor_ids": ids, "compact_rows": rows}
                for country, ids, rows in uncertain_counts
            },
            "postperiod_geographic_alias_labels": [
                {"source_country": source, "frozen_country": frozen, "actor_ids": ids, "compact_rows": rows}
                for source, frozen, ids, rows in reassignments
            ],
            "excluded_followup_only_cross_country_actor_ids": db.execute("""
                SELECT COUNT(*) FROM actor_geography WHERE pre_country_count = 0 AND all_country_count > 1
            """).fetchone()[0],
        }
        print(f"Excluded {ambiguous_counts['excluded_preperiod_cross_country_actor_ids']} pre-period cross-country IDs",
              flush=True)
        db.execute("""
            CREATE VIEW frozen_rows AS
            SELECT COALESCE(g.pre_country, d.country) AS country, d.* EXCLUDE (country)
            FROM daily_rows AS d LEFT JOIN actor_geography AS g USING (actor_id)
            WHERE g.pre_country_count = 1 OR g.pre_country_count IS NULL
               OR (g.pre_country_count = 0 AND g.all_country_count = 1)
        """)
        countries = [row[0] for row in db.execute("SELECT DISTINCT country FROM daily_rows ORDER BY 1").fetchall()]
        observed_types = db.execute("SELECT SUM(source_actor_type_rows) FROM daily_rows").fetchone()[0]
        cohort_parts, count_parts, alias_parts, panel_parts = [], [], [], []
        coverage_checks = Counter()
        treated_active = None
        for country in countries:
            raw = db.execute("SELECT * FROM frozen_rows WHERE country = ?", [country]).fetch_df()
            events = normalize_events(raw, include_followup)
            events, checks = assign_accounts(events)
            coverage_checks.update(checks)
            eligible, counts, aliases = make_cohort(events)
            cohort_parts.append(eligible)
            count_parts.append(counts)
            alias_parts.append(aliases)
            if include_followup and not eligible.empty:
                panel, active = outcome_panel(events, eligible)
                panel_parts.append(panel)
                if country == TREATED:
                    treated_active = active
            print(f"{country}: {len(eligible):,} eligible", flush=True)
    panel = pd.concat(panel_parts, ignore_index=True) if panel_parts else None
    return (
        pd.concat(cohort_parts, ignore_index=True), pd.concat(count_parts), pd.concat(alias_parts, ignore_index=True),
        countries, panel, treated_active,
        {"utc_dates_with_source_rows": len(dates), "events_with_explicit_actor_type": int(observed_types or 0),
         **ambiguous_counts,
         "identity_checks_on_compact_account_day_event_type_rows": dict(coverage_checks)},
    )


def write_outputs(directory, dataframes, metadata):
    if directory.exists():
        raise FileExistsError(f"Output already exists: {directory}")
    directory.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=directory.parent) as temp:
        working = Path(temp) / "result"
        working.mkdir()
        for name, table in dataframes.items():
            if name == "eligible_accounts":
                table.to_parquet(working / f"{name}.parquet", index=False)
            else:
                table.to_csv(working / f"{name}.csv", index=False)
        (working / "run.json").write_text(json.dumps(metadata, indent=2, allow_nan=False) + "\n")
        working.rename(directory)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--events", required=True, type=Path)
    cli.add_argument("--donor-screen", type=Path)
    cli.add_argument("--legacy-roster", type=Path)
    cli.add_argument("--legacy-panel", type=Path)
    cli.add_argument("--output", required=True, type=Path)
    cli.add_argument("--cohort-only", action="store_true")
    cli.add_argument("--broader-screen-sensitivity", action="store_true",
                     help="Also fit the supported pool including unresolved connectivity reviews.")
    args = cli.parse_args()
    if args.legacy_panel and not args.legacy_roster:
        cli.error("--legacy-panel requires --legacy-roster.")
    if not args.cohort_only and not args.donor_screen:
        cli.error("Provide the independently verified --donor-screen for estimation.")
    if args.output.exists():
        cli.error(f"Output already exists: {args.output}")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    eligible, counts, aliases, source_countries, panel, active, coverage = build_local_data(
        args.events, args.output.parent, not args.cohort_only,
    )
    metadata = {"input_sha256": sha(args.events), "input_rows": pq.ParquetFile(args.events).metadata.num_rows,
                "eligibility_window": [ELIGIBILITY_START, ELIGIBILITY_END],
                "fit_window": [FIT_START, FIT_END], "shutdown_window": [SHUTDOWN_START, SHUTDOWN_END],
                "core_window": [CORE_START, CORE_END], "minimum_eligible_window_days": MIN_DAYS,
                "minimum_donor_accounts": MIN_DONOR_USERS, "cohort_only": args.cohort_only}
    screen = freeze_donors(counts, source_countries, args.donor_screen)
    metadata["included_donors"] = screen.index[screen.included_donor].tolist()
    eligible["analysis_member"] = eligible.country.isin([TREATED, *metadata["included_donors"]])
    metadata["coverage"] = {
        **coverage,
        "eligible_accounts_all_rosters": len(eligible),
        "eligible_accounts_in_primary_design": int(eligible.analysis_member.sum()),
    }
    if args.donor_screen:
        metadata["donor_screen_sha256"] = sha(args.donor_screen)
    tables = {"eligible_accounts": eligible, "sample_counts": screen.reset_index()}
    if args.legacy_roster:
        tables["sample_comparison"], old = legacy_inputs(args.legacy_roster, args.legacy_panel, eligible, aliases)
        if old is not None:
            for key in ("summary", "persistence_fit_windows"):
                tables[f"legacy_{key}"] = old[key]
    if not args.cohort_only:
        if TREATED not in counts.index or not int(counts.loc[TREATED, "eligible_accounts"]):
            raise ValueError("Bangladesh has no eligible accounts with the frozen pre-period rule.")
        donors = metadata["included_donors"]
        tables["country_day_panel"] = panel
        tables["persistence_own_baseline"], tables["own_baseline_daily_paths"] = weekday_comparison(panel, active, eligible)
        matrix = panel.pivot(index="date_utc", columns="country", values="active_rate_pp")
        if donors:
            tables.update(estimate(matrix, donors, int(counts.loc[TREATED, "eligible_accounts"])))
            print(tables["weights"].to_string(index=False), flush=True)
            if "legacy_summary" in tables:
                tables["primary_legacy_comparison"] = pd.concat([
                    tables["legacy_summary"].assign(design="legacy"),
                    tables["summary"].assign(design="N5"),
                ], ignore_index=True)
        else:
            metadata["synthetic_control_status"] = "No independently cleared country met donor support."
        if args.broader_screen_sensitivity:
            broad_pool = screen.index[(screen.index != TREATED) & screen.passes_minimum
                                      & screen.connectivity_status.ne("documented_national_outage")].tolist()
            metadata["broader_screen_donors"] = broad_pool
            if broad_pool:
                broad = estimate(matrix, broad_pool, int(counts.loc[TREATED, "eligible_accounts"]))
                for key in ("summary", "weights", "daily_path", "persistence_fit_windows"):
                    tables[f"broader_screen_{key}"] = broad[key]
    write_outputs(args.output, tables, metadata)
    print(json.dumps({"output": str(args.output), "eligible_accounts": len(eligible),
                      "included_donors": metadata["included_donors"]}))


if __name__ == "__main__":
    main()

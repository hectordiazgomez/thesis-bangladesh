#!/usr/bin/env python3
"""Frozen Venezuela exploratory fits with and without expanded Colombia."""
import argparse
import csv
from datetime import date, timedelta
from hashlib import file_digest
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path

import numpy as np


HERE = Path(__file__).resolve().parent
PUBLIC = HERE.parent.parent / "other-outages"
ONSET = date(2019, 3, 7)
CALENDAR = list(range(-78, 29))
ORIGINAL_DONORS = ("ID", "KE", "NG", "PE", "PH", "PK", "TH", "VN")
MIN_COLOMBIA_N = 1000
OMITTED_ELIGIBILITY_DATES = ("2018-10-21", "2018-10-22")
METRICS = ("pre_RMSPE_pp", "holdout_pre_RMSPE_pp", "core_gap_pp", "core_comparison_pct",
           "core_equal_weight_DiD_pp")
INCREMENT_PAIRS = (
    ("original_eight", "expanded_with_colombia"),
    ("original_eight_omit_march6", "expanded_with_colombia_omit_march6"),
    ("peru_only", "peru_and_colombia"),
)
PHASES = (
    ("onset_day", 0, 0),
    ("central_outage", 1, 4),
    ("partial_return", 5, 5),
    ("first_week_after_partial_return", 6, 12),
    ("subsequent_dates_before_renewed_national_outages", 13, 17),
    ("mixed_later_period_with_renewed_national_outages", 18, 28),
)


def date_utc(relative):
    return (ONSET + timedelta(days=relative)).isoformat()


def read_rows(path):
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write_rows(path, rows):
    fields = list(dict.fromkeys(field for row in rows for field in row))
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def sha256(path):
    with path.open("rb") as handle:
        return file_digest(handle, "sha256").hexdigest()


def load_published_method(path):
    spec = spec_from_file_location("released_n4_method", path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read_calendar_counts(rows, label):
    data = {}
    sizes = set()
    for row in rows:
        try:
            stamp = date.fromisoformat(row["date_utc"])
            active = int(row["productive_users"])
            n_fixed = int(row["n_fixed"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"{label} requires ISO date_utc, integer productive_users and integer n_fixed.") from exc
        if "common_utc_source_available" in row and row["common_utc_source_available"].casefold() not in {"true", "1"}:
            raise ValueError(f"{label} source coverage is missing on {stamp}.")
        day = (stamp - ONSET).days
        if day in data:
            raise ValueError(f"Duplicate {label} row for {stamp}.")
        if not 0 <= active <= n_fixed or n_fixed < 1:
            raise ValueError(f"Invalid {label} count on {stamp}: {active} / {n_fixed}.")
        rate = 100.0 * active / n_fixed
        if "event_day" in row and int(row["event_day"]) != day:
            raise ValueError(f"{label} event day disagrees with UTC date {stamp}.")
        if "rate_pct" in row and not np.isclose(float(row["rate_pct"]), rate, atol=1e-9, rtol=0):
            raise ValueError(f"{label} released rate disagrees with its counts on {stamp}.")
        data[day] = rate
        sizes.add(n_fixed)
    if set(data) != set(CALENDAR):
        raise ValueError(f"{label} must cover each date from 2018-12-19 through 2019-04-04 exactly once.")
    if len(sizes) != 1:
        raise ValueError(f"The {label} cohort denominator must be constant.")
    return data, sizes.pop()


def solve(published, target, donors):
    if donors.shape[1] == 1:
        return np.ones(1)
    return published.weights(target, donors)


def rms(gaps):
    return float(np.sqrt(np.mean(gaps ** 2)))


def fit(published, outcomes, variant, donors, end, role, blocked_reason):
    fit_dates = list(range(-78, end + 1))
    training = [i for i, day in enumerate(fit_dates) if day <= -22]
    holdout = [i for i, day in enumerate(fit_dates) if day >= -21]
    summary = {
        "variant": variant,
        "role": role,
        "status": blocked_reason or "exploratory",
        "donors": " ".join(donors),
        "n_donors": len(donors),
        "fit_first": date_utc(fit_dates[0]),
        "fit_last": date_utc(end),
        "n_fit_days": len(fit_dates),
        "holdout_training_last": date_utc(-22),
        "holdout_first": date_utc(-21),
        "holdout_last": date_utc(end),
        "n_holdout_days": len(holdout),
        "core_first": date_utc(1),
        "core_last": date_utc(4),
    }
    if blocked_reason:
        return summary, [], [], []
    all_y = np.array([outcomes["VE"][t] for t in CALENDAR], dtype=float)
    all_x = np.array([[outcomes[c][t] for c in donors] for t in CALENDAR], dtype=float)
    if not np.isfinite(all_y).all() or not np.isfinite(all_x).all():
        raise ValueError(f"Missing required outcome for {variant}; the windows must remain comparable.")
    y = all_y[:len(fit_dates)]
    x = all_x[:len(fit_dates)]
    w = solve(published, y, x)
    w_train = solve(published, y[training], x[training])
    fit_rate = all_x @ w
    gap = all_y - fit_rate
    equal_gap = all_y - all_x.mean(axis=1)
    core = [i for i, day in enumerate(CALENDAR) if 1 <= day <= 4]
    summary.update(
        pre_RMSPE_pp=rms(y - x @ w),
        holdout_pre_RMSPE_pp=rms(y[holdout] - x[holdout] @ w_train),
        pre_mean_gap_pp=float(np.mean(y - x @ w)),
        holdout_mean_gap_pp=float(np.mean(y[holdout] - x[holdout] @ w_train)),
        core_actual_pct=float(np.mean(all_y[core])),
        core_comparison_pct=float(np.mean(fit_rate[core])),
        core_gap_pp=float(np.mean(gap[core])),
        core_equal_weight_DiD_pp=float(np.mean(equal_gap[core]) - np.mean(equal_gap[:len(fit_dates)])),
        colombia_fit_weight=float(w[donors.index("CO")]) if "CO" in donors else 0.0,
        colombia_holdout_training_weight=float(w_train[donors.index("CO")]) if "CO" in donors else 0.0,
    )
    weight_rows = [
        {"variant": variant, "donor": donor, "fit_weight": float(value), "holdout_training_weight": float(training_value)}
        for donor, value, training_value in zip(donors, w, w_train)
    ]
    series = [
        {"variant": variant, "event_day": day, "date_utc": date_utc(day), "actual_pct": float(all_y[i]),
         "comparison_pct": float(fit_rate[i]), "gap_pp": float(gap[i]),
         "holdout_comparison_pct": float(all_x[i] @ w_train) if -21 <= day <= end else None}
        for i, day in enumerate(CALENDAR)
    ]
    phases = []
    for phase, first, last in PHASES:
        indexes = [i for i, day in enumerate(CALENDAR) if first <= day <= last]
        phases.append({"variant": variant, "phase": phase, "first_utc": date_utc(first), "last_utc": date_utc(last),
                       "days": len(indexes), "actual_pct": float(np.mean(all_y[indexes])),
                       "comparison_pct": float(np.mean(fit_rate[indexes])), "gap_pp": float(np.mean(gap[indexes]))})
    return summary, weight_rows, series, phases


def verify_baseline(fit_summaries, path):
    released = {row["variant"]: row for row in read_rows(path) if row["case"] == "VE"}
    for name, reference in (("original_eight", "exploratory_unknown"),
                            ("original_eight_omit_march6", "exploratory_omit_day_minus_1")):
        observed = fit_summaries[name]
        expected = released[reference]
        for result_key, source_key in (
            ("pre_RMSPE_pp", "pre_RMSPE_pp"),
            ("holdout_pre_RMSPE_pp", "holdout_pre_RMSPE_pp"),
            ("core_actual_pct", "core_actual_pct"),
            ("core_comparison_pct", "core_comparison_pct"),
            ("core_gap_pp", "core_gap_pp_exploratory"),
            ("core_equal_weight_DiD_pp", "core_equal_weight_DiD_pp_exploratory"),
        ):
            if not np.isclose(observed[result_key], float(expected[source_key]), atol=1e-7, rtol=0):
                raise RuntimeError(f"Unexpected result for {name} / {result_key}; verify the released inputs.")


def plot_comparison(path, series):
    import matplotlib.dates as mdates
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(8.2, 3.7), layout="constrained")
    group = [row for row in series if row["variant"] == "original_eight"]
    dates = [date.fromisoformat(row["date_utc"]) for row in group]
    ax.plot(dates, [row["actual_pct"] for row in group], label="Venezuela", color="#15334f", lw=1.35)
    ax.plot(dates, [row["comparison_pct"] for row in group], label="Original comparison", color="#765f52", lw=1.15)
    group = [row for row in series if row["variant"] == "expanded_with_colombia"]
    if group:
        ax.plot(dates, [row["comparison_pct"] for row in group], label="Comparison with Colombia",
                color="#287567", lw=1.25, ls="--")
    ax.axvspan(date(2019, 3, 8), date(2019, 3, 12), color="#9daeb8", alpha=.3, label="Central outage dates")
    ax.axvspan(date(2019, 3, 25), date(2019, 4, 5), color="#c8a17f", alpha=.14, label="Renewed outage period")
    ax.set(ylabel="Eligible accounts active (%)", xlabel="UTC date")
    ax.spines[["top", "right"]].set_visible(False)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
    ax.legend(frameon=False, ncol=3, loc="lower center", bbox_to_anchor=(0.5, 1.01), fontsize=8)
    fig.savefig(path)
    plt.close(fig)


def compare_cohort(published, outcomes, ve_n, col_n, network_screen):
    excluded = None
    if col_n < MIN_COLOMBIA_N:
        excluded = "blocked_below_1000_frozen_accounts"
    elif network_screen == "excluded":
        excluded = "blocked_by_connectivity_screen"
    expanded = tuple(sorted((*ORIGINAL_DONORS, "CO")))
    designs = (
        ("original_eight", ORIGINAL_DONORS, -1, "reference", None),
        ("expanded_with_colombia", expanded, -1, "primary_sensitivity", excluded),
        ("original_eight_omit_march6", ORIGINAL_DONORS, -2, "date_sensitivity", None),
        ("expanded_with_colombia_omit_march6", expanded, -2, "date_sensitivity", excluded),
        ("peru_only", ("PE",), -1, "regional_secondary", None),
        ("peru_and_colombia", ("CO", "PE"), -1, "regional_secondary", excluded),
    )
    summary, weights, paths, phases = [], [], [], []
    for config in designs:
        result, fitted_weights, series, phase_table = fit(published, outcomes, *config)
        result.update(venezuela_n_fixed=ve_n, colombia_n_fixed=col_n)
        summary.append(result)
        weights.extend(fitted_weights)
        paths.extend(series)
        phases.extend(phase_table)
    by_fit = {row["variant"]: row for row in summary}
    comparisons = []
    for original, augmented in INCREMENT_PAIRS:
        old, new = by_fit[original], by_fit[augmented]
        comparison = {"reference": original, "with_colombia": augmented, "status": new["status"]}
        if not excluded:
            for metric in METRICS:
                comparison[f"change_in_{metric}"] = new[metric] - old[metric]
            comparison["colombia_fit_weight"] = new["colombia_fit_weight"]
        comparisons.append(comparison)
    return {
        "summary": summary,
        "weights": weights,
        "daily_paths": paths,
        "phase_summary": phases,
        "changes_from_adding_colombia": comparisons,
    }


def october_panel(path, colombia_path):
    countries = ("VE", *ORIGINAL_DONORS)
    by_country = {country: [] for country in countries}
    for row in read_rows(path):
        if row["case"] == "VE" and row["country"] in by_country:
            by_country[row["country"]].append(row)
    outcomes, sizes = {}, {}
    for country, rows in by_country.items():
        outcomes[country], sizes[country] = read_calendar_counts(rows, f"October panel {country}")
    if any(sizes[country] < MIN_COLOMBIA_N for country in ORIGINAL_DONORS):
        raise ValueError("The supplied October panel must preserve support for the same eight original donors.")
    outcomes["CO"], sizes["CO"] = read_calendar_counts(read_rows(colombia_path), "October Colombia")
    return outcomes, sizes


def pair_cohort_results(official, october, key_fields, metrics):
    # Results may omit fitted metrics when Colombia is ineligible in either branch.
    def key(row):
        return tuple(row[name] for name in key_fields)

    by_key = {key(row): row for row in october}
    rows = []
    for base in official:
        sensitivity = by_key[key(base)]
        row = {name: base[name] for name in key_fields}
        row.update(official_status=base["status"], omit_october_status=sensitivity["status"])
        for name in metrics:
            original, alternate = base.get(name), sensitivity.get(name)
            row[f"official_{name}"] = original
            row[f"omit_october_{name}"] = alternate
            row[f"difference_{name}"] = alternate - original if original is not None and alternate is not None else None
        rows.append(row)
    return rows


def write_comparisons(path, tables, receipt, make_figure):
    path.mkdir(parents=True, exist_ok=False)
    for name, rows in tables.items():
        write_rows(path / f"{name}.csv", rows)
    (path / "run.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    if make_figure:
        plot_comparison(path / "fig_venezuela_comparisons.pdf", tables["daily_paths"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--colombia", type=Path, help="Expanded date_utc,productive_users,n_fixed CSV.")
    source.add_argument("--published-colombia-fixture", action="store_true", help="Use the released 199-account panel.")
    parser.add_argument("--published", type=Path, default=PUBLIC, help="Other-outages supplement directory.")
    parser.add_argument("--omit-october-panel", type=Path, help="Archived pool recalculated omitting Oct 21–22, 2018.")
    parser.add_argument("--omit-october-colombia", type=Path, help="Colombian cohort recalculated with the same omission.")
    parser.add_argument("--network-screen", choices=["unresolved", "eligible", "excluded"], default="unresolved",
                        help="Colombia connectivity classification. An excluded case cannot enter any fit.")
    parser.add_argument("--network-screen-source", help="Evidence citation for a decision other than unresolved.")
    parser.add_argument("--out", type=Path, required=True, help="New output directory.")
    parser.add_argument("--figure", action="store_true")
    args = parser.parse_args()
    if bool(args.omit_october_panel) != bool(args.omit_october_colombia):
        parser.error("--omit-october-panel and --omit-october-colombia must be supplied together.")
    if args.network_screen != "unresolved" and not args.network_screen_source:
        parser.error("--network-screen-source is required when classifying Colombia as eligible or excluded.")
    if args.out.exists():
        parser.error(f"Output already exists: {args.out}")

    reference_dir = args.published / "expanded-common-six"
    reference_panel = reference_dir / "calendar_country_day.csv"
    source_summary = reference_dir / "calendar_comparison_summary.csv"
    method_path = args.published / "reproduce.py"
    published = load_published_method(method_path)
    case_rates, denominators = published.aggregate_panel(reference_panel)
    outcomes = {country: {day: case_rates["VE", country, day] for day in CALENDAR}
                for country in ("VE", *ORIGINAL_DONORS)}
    if args.colombia:
        col_rows = read_rows(args.colombia)
        col_source = args.colombia
    else:
        col_rows = [r for r in read_rows(reference_panel) if r["case"] == "VE" and r["country"] == "CO"]
        col_source = reference_panel
    outcomes["CO"], col_n = read_calendar_counts(col_rows, "Colombia")
    tables = compare_cohort(published, outcomes, denominators["VE", "VE"][0], col_n, args.network_screen)
    by_fit = {row["variant"]: row for row in tables["summary"]}
    verify_baseline(by_fit, source_summary)
    status = by_fit["expanded_with_colombia"]["status"]
    receipt = {
        "design_sha256": sha256(HERE / "DESIGN.md"),
        "cohort_definition": "published_eligibility_calendar",
        "published_panel_sha256": sha256(reference_panel),
        "published_summary_sha256": sha256(source_summary),
        "published_method_sha256": sha256(method_path),
        "colombia_input_sha256": sha256(col_source),
        "uses_published_colombia_fixture": args.published_colombia_fixture,
        "colombia_n_fixed": col_n,
        "colombia_minimum_n_fixed": MIN_COLOMBIA_N,
        "colombia_connectivity_screen": args.network_screen,
        "colombia_connectivity_screen_source": args.network_screen_source,
        "colombia_in_expanded_variants": status == "exploratory",
        "baseline_reproduced_against_released_summary": True,
    }
    if args.omit_october_panel:
        alternate_outcomes, sizes = october_panel(args.omit_october_panel, args.omit_october_colombia)
        alternate = compare_cohort(published, alternate_outcomes, sizes["VE"], sizes["CO"], args.network_screen)
        alternate_status = next(row["status"] for row in alternate["summary"]
                                if row["variant"] == "expanded_with_colombia")
        alternate_receipt = {
            **receipt,
            "cohort_definition": "omit_october_incomplete_eligibility_dates",
            "omitted_eligibility_dates_utc": OMITTED_ELIGIBILITY_DATES,
            "comparator_panel_sha256": sha256(args.omit_october_panel),
            "october_sensitivity_design_sha256": sha256(HERE / "OCTOBER_SENSITIVITY.md"),
            "colombia_input_sha256": sha256(args.omit_october_colombia),
            "uses_published_colombia_fixture": False,
            "archived_pool_and_colombia_fixed_counts": sizes,
            "colombia_n_fixed": sizes["CO"],
            "colombia_in_expanded_variants": alternate_status == "exploratory",
            "baseline_reproduced_against_released_summary": False,
            "official_reference_verified_separately": True,
        }
        receipt["october_eligibility_sensitivity"] = {
            "archived_pool_sha256": alternate_receipt["comparator_panel_sha256"],
            "colombia_input_sha256": alternate_receipt["colombia_input_sha256"],
            "omitted_eligibility_dates_utc": OMITTED_ELIGIBILITY_DATES,
        }
        tables["paired_october_sensitivity"] = pair_cohort_results(
            tables["summary"], alternate["summary"], ("variant",),
            (*METRICS, "venezuela_n_fixed", "colombia_n_fixed", "colombia_fit_weight"),
        )
        tables["paired_october_colombia_increment"] = pair_cohort_results(
            tables["changes_from_adding_colombia"], alternate["changes_from_adding_colombia"],
            ("reference", "with_colombia"), (*(f"change_in_{metric}" for metric in METRICS), "colombia_fit_weight"),
        )
    write_comparisons(args.out, tables, receipt, args.figure)
    if args.omit_october_panel:
        write_comparisons(args.out / "omit_october_incomplete_dates", alternate, alternate_receipt, args.figure)
    print(json.dumps({"colombia_n_fixed": col_n, "augmented_status": status,
                      "verified_original_core_gap_pp": by_fit["original_eight"]["core_gap_pp"]}))


if __name__ == "__main__":
    main()

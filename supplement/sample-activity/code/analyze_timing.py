#!/usr/bin/env python3
"""Build hourly activity, phase summaries and pre-period activity strata."""
import argparse
from pathlib import Path

import duckdb
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd

from estimate import PRIMARY_TYPES


PHASES = [
    ("July reference before clashes", "2024-07-01", "2024-07-13"),
    ("Clashes before national cutoff", "2024-07-14", "2024-07-17"),
    ("Cutoff day", "2024-07-18", "2024-07-18"),
    ("Complete shutdown dates", "2024-07-19", "2024-07-22"),
    ("First fixed-network restoration", "2024-07-23", "2024-07-23"),
    ("Fixed restoration before mobile", "2024-07-24", "2024-07-27"),
    ("First week beginning with mobile return", "2024-07-28", "2024-08-03"),
    ("August restrictions", "2024-08-04", "2024-08-05"),
    ("Following week", "2024-08-06", "2024-08-12"),
    ("Later follow-up", "2024-08-13", "2024-09-04"),
]
MARKERS = [
    ("Initial mobile suspension", "2024-07-17 19:29", "#45819a"),
    ("National traffic near zero", "2024-07-18 15:00", "#102e3f"),
    ("National curfew begins", "2024-07-19 18:00", "#ad4d1f"),
    ("First fixed-network recovery", "2024-07-23 12:00", "#102e3f"),
    ("Curfew eased / offices reopen", "2024-07-24", "#ad4d1f"),
    ("Mobile returns", "2024-07-28 09:00", "#45819a"),
    ("August mobile suspension", "2024-08-04 06:00", "#45819a"),
    ("August broadband outage", "2024-08-05 04:30", "#102e3f"),
    ("August broadband returns", "2024-08-05 07:20", "#102e3f"),
    ("August mobile returns", "2024-08-05 08:00", "#45819a"),
]
PHASE_DETAIL = [
    ("June baseline", "2024-05-01", "2024-06-30"),
    ("July reference", "2024-07-01", "2024-07-17"),
    ("Shutdown", "2024-07-18", "2024-07-23"),
    ("Fixed restoration", "2024-07-24", "2024-07-27"),
    ("First mobile week", "2024-07-28", "2024-08-03"),
    ("August restrictions", "2024-08-04", "2024-08-05"),
    ("Following week", "2024-08-06", "2024-08-12"),
    ("Later follow-up", "2024-08-13", "2024-09-04"),
]


def build_panels(events, n5, out):
    connection = duckdb.connect(config={"memory_limit": "1GB", "threads": "2"})
    connection.register("types", pd.DataFrame({"event_type": sorted(PRIMARY_TYPES)}))
    connection.execute("""
        CREATE TEMP TABLE cohort AS
        SELECT actor_id, country, eligible_window_days,
               CASE WHEN eligible_window_days <= 7 THEN '4–7 days'
                    WHEN eligible_window_days <= 19 THEN '8–19 days'
                    ELSE '20+ days' END AS stratum
        FROM read_parquet($roster)
        WHERE analysis_member
        """, {"roster": str(n5 / "eligible_accounts.parquet")})
    assert connection.execute("SELECT count(*) = count(DISTINCT actor_id) FROM cohort").fetchall()[0][0]
    total = connection.sql("SELECT country, COUNT(*) AS eligible FROM cohort GROUP BY country").df()
    connection.execute("""
        CREATE TEMP TABLE activity AS
        SELECT e.created_at AT TIME ZONE 'UTC' AS time_utc, e.date_utc,
               c.actor_id, c.country, c.stratum
        FROM read_parquet($events) e
        JOIN cohort c ON c.actor_id = e.actor_id
        JOIN types USING (event_type)
        WHERE e.date_utc BETWEEN DATE '2024-05-01' AND DATE '2024-09-04'
        """, {"events": str(events)})
    assert connection.execute("SELECT count(*) FROM activity WHERE date_utc != CAST(time_utc AS DATE)").fetchall()[0][0] == 0
    hourly = connection.sql("""
        SELECT date_trunc('hour', time_utc) AS hour_utc, country,
               count(DISTINCT actor_id) AS active
        FROM activity WHERE date_utc BETWEEN DATE '2024-07-13' AND DATE '2024-08-12'
        GROUP BY 1, 2
        """).df()
    coverage = connection.execute("""
        SELECT date_trunc('hour', created_at AT TIME ZONE 'UTC') AS hour_utc,
               COUNT(*) AS extracted_candidate_events
        FROM read_parquet($events)
        WHERE date_utc BETWEEN DATE '2024-07-13' AND DATE '2024-08-12'
        GROUP BY 1 ORDER BY 1
        """, {"events": str(events)}).df()
    hours = pd.date_range("2024-07-13", "2024-08-13", freq="h", inclusive="left")
    assert hours.difference(coverage.hour_utc).empty
    hourly = (
        hourly.set_index(["hour_utc", "country"]).reindex(
            pd.MultiIndex.from_product([hours, total.country], names=["hour_utc", "country"]),
            fill_value=0,
        ).reset_index().merge(total, on="country")
    )
    hourly["rate_pct"] = 100 * hourly.active / hourly.eligible
    wide = hourly.pivot(index="hour_utc", columns="country", values="rate_pct")
    weights = pd.read_csv(n5 / "weights.csv").set_index("country").weight
    wide["synthetic"] = wide[weights.index].dot(weights)
    wide = wide.rename(columns={"BD": "bangladesh"})
    wide.to_csv(out / "hourly_activity.csv")
    hourly.to_csv(out / "hourly_country_counts.csv", index=False)
    coverage.to_csv(out / "hourly_source_coverage.csv", index=False)
    cohort_totals = connection.sql("""
        SELECT stratum, COUNT(*) AS eligible FROM cohort WHERE country = 'BD' GROUP BY 1
        """).df()
    counts = connection.sql("""
        SELECT date_utc, stratum, count(DISTINCT actor_id) AS active
        FROM activity WHERE country = 'BD' GROUP BY 1, 2
        """).df()
    daily = pd.read_csv(n5 / "daily_path.csv", parse_dates=["date_utc"]).set_index("date_utc")
    by_stratum = (
        counts.set_index(["date_utc", "stratum"]).reindex(
            pd.MultiIndex.from_product([daily.index, cohort_totals.stratum], names=["date_utc", "stratum"]),
            fill_value=0,
        ).reset_index().merge(cohort_totals, on="stratum")
    )
    by_stratum["rate_pct"] = 100 * by_stratum.active / by_stratum.eligible
    summed = by_stratum.groupby("date_utc").active.sum()
    official = pd.read_csv(n5 / "country_day_panel.csv", parse_dates=["date_utc"])
    official = official.loc[official.country.eq("BD")].set_index("date_utc").reindex(daily.index)
    assert summed.reindex(daily.index).eq(official.active_accounts).all()
    by_stratum["weekday"] = by_stratum.date_utc.dt.day_of_week
    reference = (
        by_stratum.loc[by_stratum.date_utc.le("2024-06-30")]
        .groupby(["stratum", "weekday"]).rate_pct.mean()
        .rename("reference_pct")
    )
    by_stratum = by_stratum.join(reference, on=["stratum", "weekday"])
    by_stratum["gap_pp"] = by_stratum.rate_pct - by_stratum.reference_pct
    by_stratum.to_csv(out / "recovery_strata_daily.csv", index=False)
    return daily, wide, by_stratum


def summarize(daily, wide, strata, out):
    baseline = daily.loc["2024-07-01":"2024-07-17", "observed_rate_pp"].mean()
    rows = []
    for name, start, end in PHASES:
        window = daily.loc[start:end]
        observed, synthetic = window[["observed_rate_pp", "synthetic_rate_pp"]].mean()
        rows.append(dict(phase=name, first_utc=start, last_utc=end, days=len(window),
                         observed_pct=observed, synthetic_pct=synthetic, gap_pp=observed - synthetic,
                         pct_of_synthetic=100 * observed / synthetic, pct_of_own_jul_1_17=100 * observed / baseline))
    pd.DataFrame(rows).to_csv(out / "phase_table.csv", index=False)
    detailed = []
    for phase, start, end in PHASE_DETAIL:
        window = strata.loc[strata.date_utc.between(start, end)]
        for stratum, group in window.groupby("stratum"):
            observed, reference = group[["rate_pct", "reference_pct"]].mean()
            detailed.append(dict(phase=phase, stratum=stratum, eligible=group.eligible.iloc[0],
                                 rate_pct=observed, weekday_reference_pct=reference,
                                 gap_pp=observed-reference, pct_of_reference=observed/reference*100))
    pd.DataFrame(detailed).to_csv(out / "recovery_strata_phases.csv", index=False)
    cutoff = pd.Timestamp("2024-07-18 15:00")
    around = []
    for duration in [6, 12, 24]:
        n = pd.Timedelta(hours=duration)
        pre, post = wide.loc[(wide.index >= cutoff-n) & (wide.index < cutoff)], wide.loc[(wide.index >= cutoff) & (wide.index < cutoff+n)]
        assert len(pre) == len(post) == duration
        before = pre[["bangladesh", "synthetic"]].mean()
        after = post[["bangladesh", "synthetic"]].mean()
        around.append(dict(hours=duration, bd_before_pct=before.bangladesh, bd_after_pct=after.bangladesh,
                           sc_before_pct=before.synthetic, sc_after_pct=after.synthetic,
                           difference_in_changes_pp=(after.bangladesh-before.bangladesh)-(after.synthetic-before.synthetic)))
    pd.DataFrame(around).to_csv(out / "cutoff_hour_comparison.csv", index=False)


def plot(daily, hourly, out):
    plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False, "pdf.fonttype": 42})
    colors = ["#082a45", "#986645"]
    fig, axes = plt.subplots(2, figsize=(8.2, 5.5), layout="constrained", gridspec_kw={"height_ratios": [1, 1]})
    visible = daily.loc["2024-07-13":"2024-08-12"]
    numbers = [(1, 0), (2, 1), (3, 2), (4, 3), (5, 4), (6, 5), (7, 6)]
    ax = axes[0]
    for color, field, legend in zip(colors, ["observed_rate_pp", "synthetic_rate_pp"], ["Bangladesh", "Synthetic comparison"]):
        ax.plot(visible.index + pd.Timedelta(hours=12), visible[field], "o-", label=legend, lw=1.5, ms=2.4, color=color)
    ax.set(title="Daily share of eligible accounts", ylabel="Active (%)")
    for number, marker in numbers:
        _, stamp, color = MARKERS[marker]
        stamp = pd.Timestamp(stamp)
        ax.axvline(stamp, color=color, alpha=.57, lw=1, ls=":" if marker in (2,4) else "--")
        # Markers near each other use separate heights.
        height = .97 if number not in (2, 5) else .8
        ax.text(stamp, height, str(number), transform=ax.get_xaxis_transform(), ha="center", va="top",
                fontsize=8, color=color, bbox={"fc": "white", "ec": "none", "pad": 0.3})
    ax.axvspan(pd.Timestamp(MARKERS[7][1]), pd.Timestamp(MARKERS[9][1]), color="#45819a", alpha=.38)
    ax.text(pd.Timestamp(MARKERS[8][1]), .79, "8", transform=ax.get_xaxis_transform(),
            ha="center", va="top", fontsize=8, color="#102e3f",
            bbox={"fc": "white", "ec": "none", "pad": 0.3})
    ax.set_ylim(bottom=0)
    ax.legend(loc="upper right", frameon=False)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))

    ax = axes[1]
    close = hourly.loc["2024-07-17 06:00":"2024-07-20 06:00"]
    for color, field in zip(colors, ["bangladesh", "synthetic"]):
        ax.plot(close.index, close[field], lw=1.6, color=color, drawstyle="steps-post")
    for number, marker in numbers[:3]:
        name, stamp, color = MARKERS[marker]
        stamp = pd.Timestamp(stamp)
        ax.axvline(stamp, color=color, lw=1.2, ls=":" if marker == 2 else "--")
        ax.text(stamp, .97, f"{number}  {name}", transform=ax.get_xaxis_transform(), ha="center", va="top",
                fontsize=7.9, color=color, bbox={"fc": "white", "ec": "none", "pad": 1})
    ax.set(title="Hourly share around the national cutoff", ylabel="Active (%)", xlabel="Date and hour (UTC)")
    ax.set_ylim(bottom=0)
    ax.xaxis.set_major_locator(mdates.HourLocator(byhour=[0,12]))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %d\n%H:%M"))
    for extension in ["pdf", "png"]:
        fig.savefig(out / f"fig_n3_activity.{extension}", dpi=180)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events", type=Path, required=True)
    parser.add_argument("--n5", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    daily, hourly, strata = build_panels(args.events, args.n5, args.output)
    summarize(daily, hourly, strata, args.output)
    plot(daily, hourly, args.output)


if __name__ == "__main__":
    main()

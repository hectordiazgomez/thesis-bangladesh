# Frozen cohorts and public GitHub activity

The main analysis fixes country membership and account eligibility using January 1–April 30, 2024. An account must have qualifying activity on four distinct UTC dates and pass the explicit bot rule. The primary outcome counts an eligible account once on each date when it records at least one push, pull request, pull-request review, review comment, issue, release or creation event. Issue and commit comments also qualify for eligibility. Country follows the frozen profile roster; it measures profile association rather than residence or physical location on the event date. The eligible Bangladesh cohort contains 12,586 accounts. The screened donors are Sri Lanka (3,693), Morocco (2,372), Peru (3,502) and Vietnam (4,398). Peru receives zero weight in the main fit.

## Published data

| Files in `data/` | Contents |
| --- | --- |
| `frozen_roster_manifest.json`, `n5-run.json` | Source roster counts and scopes, hashes, and analysis coverage. The hashes identify the archived inputs. |
| `donor_screen.csv`, `sample_counts.csv`, `sample_comparison.csv` | Donor decisions with source references, eligibility totals and aggregate overlap with the earlier May–July cohort. |
| `country_day_panel.csv`, `legacy_country_day_rates.parquet` | Frozen-cohort daily numerator and denominator by country from May 1 to September 4, and country/date/rate inputs for the legacy comparison. `active_rate_pp` represents the percentage of eligible accounts active on a date. A difference between those rates is in percentage points. |
| `summary.csv`, `weights.csv`, `daily_path.csv` | Six-day July 18–23 synthetic-control estimate, four interior dates July 19–22, fitted donor weights and the daily paths. The calendar estimate includes the first partial outage and restoration days. |
| `leave_one_out.csv`, `placebo_in_space.csv`, `placebo_in_time.csv`, `broader_screen_*.csv` | Alternative comparisons. Placebos by country omit Bangladesh from each donor's comparison set. In-time checks fit up to the day before each held-out six-day interval. The broader roster includes countries with unresolved connectivity flags. |
| `hourly_country_counts.csv`, `hourly_activity.csv`, `hourly_source_coverage.csv` | Distinct eligible accounts with an action each UTC hour for July 13–August 12, rates with the daily-fitted weighted comparison, and source-row coverage. One account can appear in more than one hour on the same date. |
| `phase_table.csv`, `cutoff_hour_comparison.csv` | Comparisons by connectivity and public-order phase, with 6-, 12- and 24-hour windows around July 18 at 15:00 UTC. |
| `legacy_summary.csv`, `common_donor_diagnostic.csv`, `primary_legacy_comparison.csv` | Comparisons with the May–July eligibility design. The common-roster diagnostic fits new weights for each cohort using the same candidate countries. |
| `behavior-run.json`, `behavior_*_summary.csv`, `behavior_*_weights.csv`, `comparison_*.csv`, `sensitivity_counts.csv` | Sensitivity to prespecified January–April timing patterns, using aggregate country counts and model results. Timing rules identify unusually intense activity. |

The `donor_screen_sha256` field in `data/n5-run.json` records the screen input used for the historical run (`a9a03e79864acab67b4b3d9601a15faa5971ed065686e759374320a55c99f177`). The published `data/donor_screen.csv` has SHA-256 `f0ddbd6cac67516b812be86744defa86029dadc5c9ebc9c498431cee585e9ffd`. The correction is limited to the documentary note for Sri Lanka. The recorded alert was a 30-minute BGP routing alert on May 18, 2024 at 19:00 UTC, with no matching qualifying STOP entry. The corrected CSV preserves the country classifications, account counts, and analytical results. [Source alert inventory](../connectivity/ioda_events.csv)

## Reproduce from released counts

Keep this directory next to [`recovery`](../recovery/README.md). With Python 3.12, install [the recorded environment](requirements.txt) and run these commands from `sample-activity`:

```sh
python -m pip install -r requirements.txt
python code/reproduce_aggregates.py reproduced
```

The script recomputes the main and broader synthetic fits, both placebo exercises, the leave-one-out and equal-weight difference-in-differences checks, the legacy fit, the hourly and phase statistics, and the recovery calculations. It compares them against the released values and produces the timing and recovery figures. The supplied *inputs* to this replay are country-level coverage and activity counts, legacy country-date rates, and Bangladesh stratum-date counts. Identity matching, event deduplication and the timing outlier screen are upstream operations. The published behavioral sensitivity totals document their results; rerunning the behavioral screen requires the underlying event features and frozen cohort.

### From source events

- [`features.sql`](code/features.sql) is the study's BigQuery feature query with `PROJECT.DATASET` standing for the analyst's local roster table. It uses [GH Archive](https://www.gharchive.org/) daily tables and a frozen table with `country`, `login` and nullable `actor_id`. January–April fixes eligibility and geography. May–September measures outcomes. The public aggregates above support offline estimation without a BigQuery account.
- [`estimate.py`](code/estimate.py) takes a local feature Parquet and the donor screen and rebuilds the cohort and daily results. [`behavior_sensitivity.py`](code/behavior_sensitivity.py) and [`analyze_timing.py`](code/analyze_timing.py) implement the upstream behavioral and hourly steps. `--help` lists the input paths. These scripts operate on local inputs, including account keys, during cohort construction.
- The lists combine versioned country profile lists and individual country searches. The earlier country lists are from the [archived October manuscript repository](https://github.com/hectordiazgomez/thesis-bangladesh/tree/eaae859421f1730dfabeac447c8a21d396c40274/data/users). The acquisition searches cover the documented GitHub profile-location qualifiers. Peru used the full date slices within those qualifiers. The Brazil, Colombia, Egypt and India lists used sampled creation-date slices.

## Earlier five-country acquisition

`acquisition_country_month.csv`, `acquisition_country_eligibility.csv` and `acquisition_projection_receipt.json` summarize the earlier January–April acquisition by country. The original event member contained 601,039 source rows from 121 UTC dates. Brazil, Colombia, Egypt, India and Peru have 528,810 rows in the nine eligibility event categories. The original archive contains per-actor, event and repository identifiers, and the PushEvent payloads sampled during review include commit emails and free-text messages. The projection retains country/month source and qualifying row counts, and country-level eligibility support from distinct UTC dates. It uses IDs or logins transiently to count distinct accounts and observes the explicit `[bot]` suffix. It releases aggregate counts and the source member checksum.

The projection uses the earlier roster search and yields 1,184, 667, 513, 1,480 and 3,502 four-day eligible accounts by country in the order above. The fitted sample uses the later joint roster and matching rules in `estimate.py`. The four-day totals happen to agree, while each of the Colombia and Egypt acquisition counts includes one extra sub-threshold account. `project_acquisition_archive.py` can repeat the projection from the earlier original archive if that archive is available locally.

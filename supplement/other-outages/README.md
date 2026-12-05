# Other national outages

This supplement documents the comparison of Iran in November 2019, Kazakhstan in January 2022 and Venezuela in March 2019. It includes both the case-specific exploratory same-calendar fits reported in the paper and the equally weighted event-time figure. The rate measures unique active accounts per fixed country cohort on a UTC day. The six harmonized public events are push, pull request, pull-request review comment, issue, release and creation. No standalone `PullRequestReviewEvent` rows were recovered in the two 2019 extractions. The seven-event basket is retained as a sensitivity.

The [Colombia extension](../colombia-2019/) repeats the Venezuela fit with an expanded Colombian cohort. It reports same-calendar holdout diagnostics and a sensitivity to two partially archived eligibility dates.

## Files and interpretation

| Path | Content |
| --- | --- |
| `expanded-common-six/calendar_country_day.csv` | Aggregated input for the six-event estimates. One row per case, country and date. The percentage is 100 times distinct active accounts divided by `n_fixed`. Blank rates mark unavailable observations or cohorts with an undefined denominator. |
| `expanded-common-six/calendar_comparison_summary.csv` | Central-phase means, gaps, comparator pools, and fit errors for the verified and exploratory designs. `calendar_comparison_paths.csv` holds the full aligned-duration paths in calendar time. `calendar_exploratory_weights.csv` lists the fitted weights. |
| `expanded-common-six/calendar_control_support.csv` | Documentary screen results joined to historical cohort sizes. `calendar_coverage.json` gives source gaps, the set of event types and aggregate geography checks. |
| `expanded/` | The same release files under the seven-event basket sensitivity. |
| `stacked_descriptive_indices.csv` and `stacked_descriptive_summary.csv` | Descriptive equal-case averages of the observed and fitted paths, each divided by its own mean from days −78 to −2 and scaled to 100. The stack uses the six-event fit omitting day −1. It retains dates with complete support for all three cases. |
| `fig_n4_stack.pdf` | Figure from the manuscript, displaying days −28 through +28. Dotted lines mark renewed power outages in Venezuela on March 25 and 29 (days +18 and +22). [March 25 report](https://netblocks.org/reports/new-nationwide-power-outage-detected-across-venezuela-OxAGaDyz) · [March 29 report](https://netblocks.org/reports/connectivity-across-venezuela-drops-following-new-national-power-outage-gdAmbvB9) |
| `n4_control_screen_frozen.csv`, `n4_control_stop_overlap.csv` | Documentary country screening and overlapping incident records from Access Now. `archive_hour_checks.csv` records the separate GH Archive hourly availability checks. |
| `roster_provenance.json`, `treated-roster-coverage.json`, `treated-roster-search-slices.csv` | Aggregate search and roster provenance, search terms and date strata, source counts and hashes. |
| `pilot/` | Earlier treated-country-only phase profiles and IODA phase summaries. The pilot used a shorter eligibility window and a different set of rosters. Cohort sizes and levels should be interpreted within that pilot. |

Each expanded case fixes eligibility on days −198 through −79, using at least four qualifying UTC dates, and fits the comparison on days −78 through −1. Eligibility adds issue and commit comments to the outcome basket. Geographic conflicts in eligibility and explicit bot logins are excluded. Subsequent events are assigned to the frozen geography. Known incomplete archive dates are excluded across each case's countries. A fit-day comparison requires at least 1,000 eligible accounts in a donor. Root mean square prediction errors use available pre-outage data, with held-out dates starting at day −21.

The historic STOP catalogue identifies known overlap. Positive verification of network coverage for the entire comparison calendar is a separate requirement, and no candidate passes it for these three episodes. The exploratory fits use nine, twelve and eight candidates, respectively, with unresolved coverage. The main rates are 0.83% versus a fitted 7.66% in Iran, 3.50% versus 8.49% in Kazakhstan, and 2.34% versus 7.75% in Venezuela. The methods compare observed activity paths during two protest-related shutdowns and one power failure. The power failure also affected the ability to work locally. These fits and their event-time average describe the decline and subsequent return of public activity. The archive, documentary coverage and heterogeneous outage mechanisms preclude a common causal interpretation. See the [connectivity supplement](../connectivity/) for the chronology and its sources.

## Reproduction with the released aggregates

From this directory, with Python 3.10 or later, install NumPy and SciPy. Plotting also requires pandas and Matplotlib.

```sh
python3 reproduce.py --out reproduced-six
python3 reproduce.py --seven-types --out reproduced-seven
python3 plot_n4_stack.py reproduced-six/stacked_descriptive_indices.csv reproduced-six/fig_n4_stack.pdf
```

The default uses the released country-day panel and fits nonnegative weights summing to one. It rebuilds the summary table, country support, comparison paths, weights and equal-case stack. No account data, network calls or cloud access are needed for these steps. Exact fitted weights may vary slightly across numerical library versions.

The optional upstream reconstruction starts from [GH Archive](https://www.gharchive.org/) and independently collected public-profile rosters. `event_extraction.template.sql` documents the BigQuery queries and joins. The two `{{..._table}}` placeholders are reader-provided roster tables with the columns `country`, `login` and `actor_id`. The base roster draws from the 20 comparison lists described in `roster_provenance.json`. The treated lists use the country-location terms and creation-date bounds in `treated-roster-coverage.json` and `treated-roster-search-slices.csv`. These searches describe profiles at the collection date and cannot establish historical residence. With a locally collected Parquet export of the template query, `python3 reproduce.py --events path/to/events.parquet --out reproduced-from-events` additionally reconstructs the country-day panel. This optional route requires DuckDB. It relies on the historical roster and archive inputs available to the reader and may yield different account membership. This release publishes counts, rates and reconstruction metadata at aggregate level to protect the links between identities and derived geography.

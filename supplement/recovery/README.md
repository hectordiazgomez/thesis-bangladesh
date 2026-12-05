# Recovery of public GitHub activity

This supplement reports how quickly the public activity rate returned toward its comparison and how the daily gaps add up through September 4, 2024. It uses the frozen January–April Bangladesh cohort of 12,586 accounts. The [activity supplement](../sample-activity/README.md) documents the main inputs and shared replay command.

## Synthetic comparisons

`persistence_fit_windows.csv` splits the cumulative gap into July 18–23 (six calendar shutdown dates) and July 24–September 4 (43 recovery dates). Each daily gap in percentage points is multiplied by the fixed Bangladesh denominator and divided by 100, giving a difference in active accounts. Summing the daily differences yields active account-days. An account can contribute to the observed count on multiple dates. Values describe the incidence of visible participation.

`fit_window_weights.csv` and `fit_window_daily_paths.csv` report four pre-outage fits with identical evaluation dates, cohort and donor candidates. The July 18–23 gap is negative under each fit. The total by September 4 ranges from about −4,977 to +1,504 active account-days. The estimated recovery balance depends on which pre-outage dates are used to fit the donor weights. `broader_screen_persistence_fit_windows.csv`, `behavior_*_persistence_fit_windows.csv` and `legacy_persistence_fit_windows.csv` give the corresponding sensitivity results.

## Own-weekday benchmarks

`own_weekday_support.csv` contains 21 cells, one for each of seven UTC weekdays within each of three reference periods (May–June, May 1–July 17 and July 1–17). Each cell contains the number of reference dates, the sum of active account-days and the expected number of active accounts for the matching weekday. Weeks use Monday = 0 through Sunday = 6. With the fixed cohort and covered reference dates, dividing the total for a weekday by the number of reference dates is exactly the sum of individual weekday participation frequencies. This identity lets the released counts reproduce the benchmark while exposing no per-person trajectories. `own_baseline_daily_paths.csv` gives the daily observed and expected counts, daily gaps, trailing seven-day means and cumulative balances. `persistence_own_baseline.csv` reports the period totals and the first date a trailing seven-day gap reaches the benchmark, when observed.

A covered date with no qualifying public action for an eligible account contributes zero to that date's observed count. A source date with missing coverage would leave activity unmeasured. The benchmark holds cohort membership fixed and describes changes relative to historical participation on the same weekdays. It is sensitive to longer changes in work patterns, changes associated with the unrest, and other contemporaneous events.

## Prior-activity strata

`recovery_strata_daily.csv` and `recovery_strata_phases.csv` compare Bangladesh account groups active on 4–7, 8–19 and 20 or more distinct UTC dates during January–April. `strata_weekday_support.csv` reports the May–June eligible denominators, date counts, activity sums and reference rates by group and weekday. A phase's percentage of reference divides the observed mean rate by the mean reference rate over the same dates. Each group experienced the same national disruption. The paths describe differences in observed participation.

The shared [aggregate replay](../sample-activity/code/reproduce_aggregates.py) checks the recovery tables and invokes [the plotting code](code/plot_paper_recovery.py) to regenerate both recovery figures.

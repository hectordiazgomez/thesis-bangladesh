# Adding Colombia to the March 2019 Venezuela comparison

The expanded Colombian cohort contains **2,995 eligible accounts**, compared with 199 in the earlier pilot. The original same-calendar specification uses eight comparison countries. Adding Colombia gives it 8.24% of the weight and changes the March 8–11 gap from **−5.409 to −5.436 percentage points**. Held-out pre-outage prediction error moves from 1.190 to 1.185 percentage points. The regional comparison with Peru changes from −5.057 to −5.078 points when Colombia enters.

In the archive-coverage check, both October 21 and 22, 2018 are omitted when defining the cohorts because three hourly files are missing. The gap moves from −5.433 to −5.467 points when Colombia enters that comparison. All fits remain exploratory. The [Google Web Search check](connectivity/) documents the additional historical evidence and the scope of that traffic proxy.

| File | Material |
| --- | --- |
| [Daily Colombia series](data/colombia_daily.csv) | Active accounts and fixed denominator over all 107 outcome dates, December 19, 2018 through April 4, 2019 |
| [Central results](results/summary.csv) and [daily paths](results/daily_paths.csv) | Original and augmented fits, regional checks, held-out prediction measures and gaps |
| [Weights](results/weights.csv) and [figure](results/fig_venezuela_comparisons.pdf) | Donor weights and paths for the original and enhanced comparisons |
| [Archive-coverage sensitivity](results/paired_october_sensitivity.csv) | Fits under both eligibility definitions, using the [recomputed panels](data/complete_eligibility/) |
| [Design](code/DESIGN.md), [SQL](code/colombia_actor_days.sql) and [provenance](provenance/) | Eligibility rules, extraction template, profile-search coverage, selection counts and query receipt |

## Reproduce the fits

Install NumPy and SciPy. Matplotlib is required for the figure. From this directory, run

```sh
python3 code/evaluate.py --published ../other-outages --colombia data/colombia_daily.csv \
  --omit-october-panel data/complete_eligibility/calendar_country_day.csv \
  --omit-october-colombia data/complete_eligibility/colombia_daily.csv \
  --out reproduced --figure
```

The archived benchmark uses the released inputs in [Other national outages](../other-outages/). The supplementary data are country-day aggregates. The extraction matches 20,167 distinct candidate IDs from 17,418 profiles in the retained country-name frame and 4,044 in the earlier frame, with 1,295 in both. The query receipt preserves a checksum of the upstream account-day export. Upstream reconstruction starts with public profiles that report a Colombian location and the [GH Archive](https://www.gharchive.org/) event record. Reported profile location was observed at collection. Historical residence can differ.

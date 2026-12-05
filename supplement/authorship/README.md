# Git author dates and delayed publication

The four-country comparison and the historical Bangladesh benchmark use different cohorts and follow-up rules. The four-country analysis estimates daily observable public commits by Git author date for accounts with stable GitHub IDs whose eligibility was fixed before May 2024. Bangladesh averaged 31.0 qualifying commits per 1,000 accounts per day on July 18–23, compared with 280.7 for a synthetic control fitted to author dates. The relative gap was 89.0%. Applying the daily active-account weights gives a gap of 91.2%. The historical benchmark compares July windows within Bangladesh's May–July eligibility sample.

## Reproduce the released results

Use Python 3.12 with NumPy, pandas, SciPy and PyArrow. The figure also uses Matplotlib. From this directory, run:

```sh
python -B reproduce.py --output reproduced
python -B make_pilot_figure.py \
  --daily reproduced/author-date-fixed-weight-pilot.csv \
  --refitted-daily reproduced/author-date-refitted-pilot.csv \
  --output reproduced/fig_authorship.pdf
```

The runner checks the regenerated data against the supplied reference CSVs. It needs no account, token or network access. It reproduces the historical matched-window estimates and missing-metadata bounds, as well as the comparative series, synthetic weights, phase estimates, backlog counts, lookup-design standard errors and sensitivity to the lookup draws and fitting window.

## Four-country comparison

GH Archive is the source for public push timing and reported commit lists. Within each country, the pipeline selects the earliest listed push for each repository–commit pair in May 1–September 22, giving preference to stable repository IDs for deduplication. It then requires a complete positive-size push list. Existing exact metadata matches enter with certainty. From the remaining pairs, it draws up to 32 per country and UTC push date and weights qualifying observations by the inverse draw probability. Among 18,560 sampled lookups, 15,549 returned an exact commit object. Counted commits require matching stable author and publisher IDs and a publication delay of zero to 18 days. Author dates run from May 1 to September 4, with full publication follow-up through September 22. Country rates use the fixed count of eligible accounts with stable GitHub IDs.

The refit uses Sri Lanka, Morocco and Vietnam, the three countries with positive weights in the active-account comparison. The fit window is May 1–July 17. Both comparison paths, phase and delay summaries, the sampling plan and lookup coverage appear under [comparison/](comparison/). Sampling standard errors are conditional on the frozen frame, realised lookup outcomes and fixed weights. Missing pushes and metadata affect the interpretation of the level estimates.

The [fitting-window sensitivity](comparison/author-date-fit-window-sensitivity.csv) refits the same donor set through June 28. This gives the last fitting date its full 18 days of publication follow-up by July 16, before the July 17 mobile-data suspension. The estimated July 18–23 decline is 88.96% with the full fit and 88.49% with the shorter fit. Table rates are daily commits per 1,000 eligible accounts, and the signed gap is the percentage difference from the fitted comparison.

`count_inputs/comparative_counts.parquet` groups 71,426 observed lookup or cache records into 5,012 rows. It keeps country and UTC push date, the qualifying UTC author date and the indicator for the July 18 15:00 UTC cutoff on that date. Other columns record lookup status, sampling stratum sizes and weights, odd/even draw parity and analysis eligibility flags. Cached observations and fully sampled strata stay in both half-draw checks. The final column `count` gives the number of observations sharing that analytical signature.

## Historical July benchmark

The frozen October analysis at [eaae859](https://github.com/hectordiazgomez/thesis-bangladesh/tree/eaae859421f1730dfabeac447c8a21d396c40274) supplied the 203,544 listed repository–commit pairs first pushed July 1–August 10 UTC. Of these, 134,479 were first pushed before July 18. The census audited each of the 117,479 pre-July 18 pairs outside the earlier metadata analysis. It reused 10,745 verified cached matches and attempted 106,734 fresh exact-pair lookups. Exact commit objects with timestamps were recovered for 96,727 pairs, including 268 through a numeric repository-ID retry. Of the 20,752 exact-pair misses, 207 yielded timestamps from the identical commit in a different verified repository. Thus 96,934 complement pairs have some recovered timing and 20,545 remain without it. The strict analysis uses exact-pair metadata only. In the complement, 82,190 passed the historical linked-author and timing rules.

The onset cohort starts at 15:00 UTC on July 18. Through August 10, 1,097 linked commits were observed, 752 of them first pushed on or after July 24. Its duration-matched July reference was 29,746.83 commits, giving a 96.31% observed decline. Imposing 14 days of publication follow-up gives a 96.42% observed decline. Conditional on the listed pairs and that follow-up rule, admissible dates for missing author times or linkage give a historical decline range of 65.2%–97.9%. Results under both follow-up rules appear in [census/](census/). Timestamp-only matches are counted in the provenance summaries and do not enter the strict benchmark or change its observation bounds.

`count_inputs/historical_counts.parquet` groups the full 203,544-pair listed universe into 11,169 rows. Push times and in-scope Git author times are floored to the UTC hour. An exact-timestamp flag preserves the 14-day cutoff before rounding. The remaining fields identify whether each group came from the earlier requested sample or the audited complement, its metadata status, and whether it meets the strict rule or still has missing metadata or linkage. Each `count` is the number of pairs in that group. All time boundaries used in the released historical analysis fall on whole UTC hours, allowing the count table to reproduce the original comparisons.

The count tables use grouped analytical fields and omit logins, event and repository IDs, commit hashes, raw GitHub responses and request logs. The JSON provenance records hold record counts and source checksums. `build_count_inputs.py` documents the export from the original analysis workspace. The public package independently reproduces downstream estimates from the supplied counts. Rebuilding the historical or comparative metadata joins from scratch requires the original underlying inputs and upstream collection code. Git timestamps and a public archive measure recorded commits that became observable and do not establish when changes were written or how much private or unpublished work occurred.

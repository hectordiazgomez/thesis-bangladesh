# Google Web Search check for the Colombian comparison

This supplement compares the Google Web Search traffic series for Colombia, Peru and Venezuela during the historical comparison window of December 19, 2018 through April 4, 2019 UTC. The Google Transparency Report measures a country's share of worldwide Google Web Search traffic. The series describes use of a single service and can change with user behavior, shifts in worldwide traffic and changes in access. The strict donor-coverage status for Colombia remains **unverified**. The public IODA time-series endpoint did not return usable historical network measurements in the verification attempt. The historical IODA research catalogue contains no adjudicated outage for Colombia or Peru in the comparison window and records the Venezuelan national episode. A catalogue of detected events leaves continuous national-network coverage unresolved. [Google Transparency Report](https://transparencyreport.google.com/traffic/overview) · [Google's Colombian Web Search chart](https://transparencyreport.google.com/traffic/overview?fraction_traffic=start%3A1551916800000%3Bend%3A1552435200000%3Bproduct%3A19%3Bregion%3ACO&hl=en&lu=fraction_traffic) · [IODA research catalogue](https://github.com/InetIntel/internet_outages/blob/main/data/ioda/ioda_investigated_outages_cleaned_phase1%2B2.csv) · [IODA study methods](https://cseweb.ucsd.edu/~snoeren/papers/shutdown-sigcomm23.pdf#page=3)

| Country | UTC hours available, full window | Mean daily index, March 8–11 | Lowest hourly index, March 8–11 | Core hours below 80 |
| --- | ---: | ---: | ---: | ---: |
| Colombia | 2,568 / 2,568 | 101.53 | 92.19 | 0 / 96 |
| Peru | 2,568 / 2,568 | 106.14 | 89.53 | 0 / 96 |
| Venezuela | 2,568 / 2,568 | 26.77 | 9.59 | 96 / 96 |

The full-window screen also flags a Colombian trough outside the central Venezuelan phase. Colombian Web Search traffic stayed below 80 from March 25 at 09:00 until 15:00 UTC and reached 51.13. The historical catalogue supplies no network-level confirmation for this Colombian signal. Venezuela's March 7–13 drop lasted 126 consecutive hours below 80 on the same index.

## Measurement and files

The script requests Google's public country series for Web Search, product 19, in 14-day blocks. Provider timestamps mark the ends of time intervals. When Google returns two half-hour values for an hour, the script averages them. Each observed UTC day is the mean of its 24 hours. Its reference is the median of the previous four occurrences of the same UTC weekday. The daily index divides the observation by that reference and multiplies it by 100. Hourly diagnostics use a separate median of the same UTC weekday and hour in the preceding four weeks. The script uses data from November 21, 2018 to compute the first comparison-day reference.

- `daily_proxy.csv` contains 107 daily rows per country with the observed value, reference and ratio. `observed` and `baseline` use the provider's published units and `relative_pct` is on the index with 100 as the reference.
- `window_summary.csv` records coverage and index summaries for the full comparison, pre-outage fit and March 8–11 central phase. Date bounds are inclusive at the start and exclusive at the end.
- `sustained_runs.csv` records consecutive periods of at least six hours below the 80 or 70 thresholds. These are descriptive flags based on Google traffic.
- `request_inventory.csv` records the public query URLs and the number of values returned for each block. `reproduce_google_search.py` rebuilds the four CSVs from the public Google endpoint with Python 3 and curl. The optional `--hourly` flag also saves the hourly country-level indices.

```sh
python3 reproduce_google_search.py --out reproduced
```

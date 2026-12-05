#!/usr/bin/env python3
"""Audit hourly Google Web Search traffic as a proxy for March 2019 outages."""

import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
from statistics import mean, median
import subprocess
from urllib.parse import urlencode


BASE = 'https://transparencyreport.google.com/transparencyreport/api/v3/traffic/fraction'
COUNTRIES = ('CO', 'PE', 'VE')
HOUR_MS = 3_600_000
DAY_MS = 24 * HOUR_MS
WEEK_MS = 7 * DAY_MS
WINDOW_START = date(2018, 12, 19)
WINDOW_END = date(2019, 4, 5)
BASELINE_START = WINDOW_START - timedelta(weeks=4)
WINDOWS = (('full_comparison', WINDOW_START, WINDOW_END),
           ('pre_outage_fit', WINDOW_START, date(2019, 3, 7)),
           ('central_outage', date(2019, 3, 8), date(2019, 3, 12)))


def epoch(day):
    return int(datetime.combine(day, datetime.min.time(), tzinfo=timezone.utc).timestamp() * 1000)


def utc(ms):
    return datetime.fromtimestamp(ms / 1000, timezone.utc).isoformat()


def download(country, start, end):
    url = BASE + '?' + urlencode(dict(region=country, product=19, start=start, end=end))
    raw = subprocess.check_output(['curl', '-fsSL', '--max-time', '15', '--retry', '1', url])
    data = json.loads(raw[raw.index(b'\n') + 1:])
    signal, records, *_ = data[0]
    if signal != 'tr.atsr':
        raise ValueError(f'Unexpected response for {url}')
    samples = {timestamp: points[0][1] for timestamp, points in records
               if timestamp and points and points[0] and isinstance(points[0][1], (float, int))}
    return country, url, samples


def write(directory, filename, rows):
    with (directory / filename).open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def hourly(samples):
    # Google timestamps these intervals at their end. Put two half-hour slices in the same full hour.
    values = defaultdict(list)
    for ts, value in samples.items():
        end_hour = ((ts - 1) // HOUR_MS + 1) * HOUR_MS
        values[end_hour].append(value)
    return {ts: mean(bins) for ts, bins in values.items()}


def runs(country, relative, threshold):
    periods = []
    for end_hour, ratio in relative.items():
        if ratio is None or ratio >= threshold:
            continue
        if periods and end_hour == periods[-1][-1][0] + HOUR_MS:
            periods[-1].append((end_hour, ratio))
        else:
            periods.append([(end_hour, ratio)])
    return [dict(country=country, threshold_pct=threshold * 100,
                 start_utc=utc(period[0][0] - HOUR_MS), end_utc_exclusive=utc(period[-1][0]),
                 hours=len(period), min_relative_pct=100 * min(value for _, value in period),
                 average_relative_pct=100 * mean(value for _, value in period))
            for period in periods]


def summaries(daily_rows, hourly_rows):
    summaries = []
    for country in COUNTRIES:
        for window, start, end in WINDOWS:
            lo, hi = start.isoformat(), end.isoformat()
            daily = [row['relative_pct'] for row in daily_rows if row['country'] == country
                     and lo <= row['date_utc'] < hi and row['relative_pct'] is not None]
            hourly = [row['relative_pct'] for row in hourly_rows if row['country'] == country
                      and lo <= row['hour_start_utc'] < hi and row['relative_pct'] is not None]
            summaries.append(dict(country=country, window=window, start_utc=lo, end_utc_exclusive=hi,
                                  days_expected=(end - start).days, days_with_proxy=len(daily),
                                  hours_expected=24 * (end - start).days, hours_with_proxy=len(hourly),
                                  mean_daily_relative_pct=mean(daily), min_hourly_relative_pct=min(hourly),
                                  hours_below_80_pct=sum(ratio < 80 for ratio in hourly)))
    return summaries


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--out', type=Path, default=Path(__file__).resolve().parent / 'reproduced')
    cli.add_argument('--hourly', action='store_true', help='Also write the country-level hourly ratios')
    args = cli.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    step = 14 * DAY_MS
    final = epoch(WINDOW_END)
    jobs = [(country, start, min(start + step, final)) for country in COUNTRIES
            for start in range(epoch(BASELINE_START), final, step)]
    raw = {country: {} for country in COUNTRIES}
    requests, hourly_rows, daily_rows, run_rows = [], [], [], []
    with ThreadPoolExecutor(max_workers=6) as executor:
        for country, url, samples in executor.map(lambda job: download(*job), jobs):
            requests.append(dict(country=country, request_url=url, received_records=len(samples)))
            raw[country].update(samples)
    days = [WINDOW_START + timedelta(days=offset) for offset in range((WINDOW_END - WINDOW_START).days)]
    for country, samples in raw.items():
        values = hourly(samples)
        hourly_relative = {}
        daily_values = {}
        for day in [BASELINE_START + timedelta(days=offset)
                    for offset in range((WINDOW_END - BASELINE_START).days)]:
            midnight = epoch(day)
            hours = [values.get(midnight + hour * HOUR_MS) for hour in range(1, 25)]
            daily_values[day] = mean(hours) if all(v is not None for v in hours) else None
        for day in days:
            midnight = epoch(day)
            weekly_days = [daily_values[day - timedelta(weeks=week)] for week in range(1, 5)]
            daily_baseline = median(weekly_days) if all(v is not None for v in weekly_days) else None
            actual = daily_values[day]
            daily_rows.append(dict(country=country, date_utc=day.isoformat(), observed=actual,
                                   baseline=daily_baseline,
                                   relative_pct=100 * actual / daily_baseline if actual is not None and daily_baseline else None))
            for end_hour in range(midnight + HOUR_MS, midnight + DAY_MS + 1, HOUR_MS):
                weekly_hours = [values.get(end_hour - week * WEEK_MS) for week in range(1, 5)]
                baseline = median(weekly_hours) if all(v is not None for v in weekly_hours) else None
                observed = values.get(end_hour)
                ratio = observed / baseline if observed is not None and baseline else None
                hourly_relative[end_hour] = ratio
                hourly_rows.append(dict(country=country, hour_start_utc=utc(end_hour - HOUR_MS),
                                       observed=observed, baseline=baseline,
                                       relative_pct=100 * ratio if ratio is not None else None))
        for threshold in (0.8, 0.7):
            run_rows.extend(runs(country, hourly_relative, threshold))
    write(args.out, 'request_inventory.csv', requests)
    write(args.out, 'daily_proxy.csv', daily_rows)
    write(args.out, 'sustained_runs.csv', [row for row in run_rows if row['hours'] >= 6])
    write(args.out, 'window_summary.csv', summaries(daily_rows, hourly_rows))
    if args.hourly:
        write(args.out, 'hourly_proxy.csv', hourly_rows)


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""Project the earlier January–April acquisition ZIP to country aggregates."""
import argparse
from collections import Counter, defaultdict
import csv
import gzip
from hashlib import sha256
import io
import json
from pathlib import Path
import zipfile

# https://www.gharchive.org/ and the event definition in estimate.py.
ELIGIBILITY_TYPES = {
    "PushEvent", "PullRequestEvent", "PullRequestReviewEvent",
    "PullRequestReviewCommentEvent", "IssuesEvent", "ReleaseEvent", "CreateEvent",
    "IssueCommentEvent", "CommitCommentEvent",
}

COUNTRIES = {"BR", "CO", "EG", "IN", "PE"}
EVENT_MEMBER = "events/N5/n5-2024.ndjson.gz"


def write_csv(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.writer(output)
        writer.writerow(fields)
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    event_tallies = defaultdict(Counter)
    dates_by_account = defaultdict(set)
    bots = set()
    source_days = set()
    source_dispositions = Counter()
    rows = 0
    with zipfile.ZipFile(args.archive) as archive:
        descriptor, = json.loads(archive.read("verification.json"))
        with archive.open(EVENT_MEMBER) as raw:
            digest = sha256()
            while chunk := raw.read(1024**2):
                digest.update(chunk)
        with archive.open(EVENT_MEMBER) as raw, gzip.GzipFile(fileobj=raw) as unpacked:
            for line in io.TextIOWrapper(unpacked, encoding="utf-8"):
                row = json.loads(line)
                rows += 1
                stamp = row["created_at"][:10]
                source_days.add(stamp)
                country = row["country"]
                if country not in COUNTRIES:
                    source_dispositions["country_ambiguous_or_unexpected"] += 1
                    continue
                counts = event_tallies[country, stamp[:7]]
                counts["rows"] += 1
                if row["event_type"] not in ELIGIBILITY_TYPES:
                    source_dispositions["other_event_type"] += 1
                    continue
                counts["qualifying_type_rows"] += 1
                login = (row["actor_login"] or "").strip().lower()
                actor_id = row["actor_id"]
                if not (actor_id or login):
                    source_dispositions["qualifying_type_missing_actor_key"] += 1
                    continue
                source_dispositions["qualifying_type_resolved_actor_key"] += 1
                account = country, ("id", actor_id) if actor_id else ("login", login)
                dates_by_account[account].add(stamp)
                if login.endswith("[bot]"):
                    bots.add(account)

    assert rows == descriptor["rows"]
    assert digest.hexdigest() == descriptor["sha256"]
    assert min(source_days) == descriptor["utc_start"] == "2024-01-01"
    assert max(source_days) == descriptor["utc_end"] == "2024-04-30"
    assert len(source_days) == descriptor["days_with_matching_rows"] == 121
    assert sum(source_dispositions.values()) == rows
    write_csv(args.output / "acquisition_country_month.csv",
              ["country", "utc_month", "source_event_rows", "qualifying_event_type_rows"],
              ((country, month, c["rows"], c["qualifying_type_rows"])
               for (country, month), c in sorted(event_tallies.items())))
    support = defaultdict(Counter)
    for account, dates in dates_by_account.items():
        country, _ = account
        support[country]["observed"] += 1
        if len(dates) >= 4:
            support[country]["four_plus"] += 1
            if account not in bots:
                support[country]["projected_eligible"] += 1
    write_csv(args.output / "acquisition_country_eligibility.csv",
              ["country", "observed_accounts", "four_plus_distinct_utc_days",
               "four_plus_distinct_utc_days_without_observed_bot_suffix"],
              ((country, c["observed"], c["four_plus"], c["projected_eligible"])
               for country, c in sorted(support.items())))
    receipt = {
        "source": "Earlier five-country January–April 2024 acquisition ZIP",
        "source_event_member_sha256": digest.hexdigest(),
        "source_rows": rows,
        "source_days": len(source_days),
        "source_dispositions": dict(source_dispositions),
        "country_retained": sorted(support),
    }
    (args.output / "acquisition_projection_receipt.json").write_text(
        json.dumps(receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

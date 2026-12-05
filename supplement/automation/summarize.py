"""Derive the published audit counts and the two documented PyUp examples."""

import argparse
from collections import Counter
import csv
import json
from pathlib import Path

import pandas as pd


SEQUENCE_REPO = "zobayer1/elastic-migrate"
SPHINX_REPO = "localboy/django-integer-enum"
SEQUENCE_URL = (
    "https://api.github.com/repos/zobayer1/elastic-migrate/compare/"
    "c6b1edb7842b0d6350a68a3056e4bde20835b2c5...c9533c4a3b9940c9318ed4c0699454357473603a"
)
SPHINX_URL = (
    "https://github.com/localboy/django-integer-enum/commit/"
    "64e496f75d543b317aaac75071fc1d14a1d08338"
)


def audit_counts(path):
    with path.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    statuses = Counter(row["audit_status"] for row in rows)
    kinds = Counter(row["activity_kind"] for row in rows if row["audit_status"] == "direct")
    if len(rows) != 180 or statuses != {
        "direct": 113, "suggestive": 4, "no_direct_evidence": 48, "unavailable": 15,
    }:
        raise ValueError("The frozen push-head audit has changed.")
    if kinds != {
        "Dependencies": 55, "Profile graphic": 31, "Profile metrics": 15,
        "Deployment": 8, "Generated data": 4,
    }:
        raise ValueError("The frozen direct-evidence categories have changed.")
    return [(status, "", count) for status, count in statuses.items()] + [
        ("direct", kind, count) for kind, count in sorted(kinds.items())
    ]


def target_objects(path):
    objects = {}
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            if row["repo"] in {SEQUENCE_REPO, SPHINX_REPO}:
                objects[row["repo"], row["sha"]] = row
    return objects


def pyup_examples(results, evidence):
    pushes = pd.read_parquet(results / "core_pushes.parquet", columns=[
        "repo", "push_time", "push_size", "head_sha", "pusher_login", "ref",
    ])
    commits = target_objects(evidence / "public_commits.jsonl")
    diffs = target_objects(evidence / "public_core_commit_diffs.jsonl")
    examples = {}
    for repo, expected_count, url in ((SEQUENCE_REPO, 41, SEQUENCE_URL), (SPHINX_REPO, 1, SPHINX_URL)):
        selected = pushes[pushes.repo.eq(repo)].sort_values("push_time")
        if len(selected) != expected_count or not selected.push_size.eq(1).all() or (
            selected[["pusher_login", "ref"]].drop_duplicates().shape[0] != 1
        ):
            raise ValueError(f"Unexpected event sequence in {repo}.")
        latency, changed_files = Counter(), Counter()
        for row in selected.itertuples(index=False):
            ref = repo, row.head_sha
            item = commits[ref]["data"]["object"]
            roles = {item[role]["user"]["login"] for role in ("author", "committer")}
            if roles != {"pyup-bot"} or item["oid"] != row.head_sha:
                raise ValueError(f"Commit identity or role disagrees in {repo}.")
            metadata = diffs[ref]
            if metadata["status"] != 200 or len(metadata["files"]) != 1:
                raise ValueError(f"Missing single changed file in {repo}.")
            latency[int((pd.to_datetime(row.push_time, utc=True) - pd.Timestamp(item["authoredDate"])).total_seconds())] += 1
            changed_files.update(file["filename"] for file in metadata["files"])
            if repo == SPHINX_REPO and "sphinx" not in item["message"].lower():
                raise ValueError("The separate dependency update does not mention Sphinx.")
        dates = pd.to_datetime(selected.push_time, utc=True)
        examples[repo] = {
            "one_commit_pushes": len(selected),
            "first_push_utc": dates.min().isoformat(),
            "last_push_utc": dates.max().isoformat(),
            "elapsed_seconds": int((dates.max() - dates.min()).total_seconds()),
            "push_actor": selected.pusher_login.iloc[0],
            "git_author": "pyup-bot",
            "git_committer": "pyup-bot",
            "author_to_push_seconds_counts": dict(sorted(latency.items())),
            "changed_file_counts": dict(sorted(changed_files.items())),
            "github_evidence": url,
        }
    return examples


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--historical-repo", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    results = args.historical_repo / "results/evidence_20261020"
    evidence = args.historical_repo / "data/evidence_20261020"
    cases = pyup_examples(results, evidence)
    counts = audit_counts(results / "core_push_audit.csv")
    args.output.mkdir(parents=True, exist_ok=True)
    with (args.output / "audit_counts.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["audit_status", "activity_kind", "push_heads"])
        writer.writerows(counts)
    (args.output / "pyup-example.json").write_text(json.dumps(cases, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

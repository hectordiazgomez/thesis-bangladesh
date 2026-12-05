"""Create the identifier-free count inputs from the research replication workspace.

Requires the upstream authorship scripts and their original private working inputs.
The supplied count tables can be analysed without running this export.
"""

import argparse
import json
from pathlib import Path
import sys

import pandas as pd


def write_counts(frame, columns, target):
    counts = frame.groupby(columns, dropna=False).size().rename("count").reset_index()
    counts.to_parquet(target, engine="pyarrow", compression="zstd", index=False)
    return {"represented_pairs": len(frame), "count_groups": len(counts)}


def historical_counts(workspace, target):
    from legacy_july_comparison import prepare

    census = workspace / "n6/july-census/integration-post-fallback/july-census-pairs.parquet"
    rows, _ = prepare(workspace / "repo", census)
    rows["push_hour_utc"] = rows.push_time.dt.floor("h")
    in_scope = rows.strict_observed | rows.strict_unresolved
    rows["author_hour_utc"] = rows.authored_time.where(in_scope).dt.floor("h")
    rows["within_14_days_if_known"] = (
        rows.authored_time.isna() | (rows.push_time - rows.authored_time).le(pd.Timedelta(days=14))
    ) & in_scope
    return write_counts(
        rows,
        ["push_hour_utc", "author_hour_utc", "within_14_days_if_known",
         "strict_observed", "strict_unresolved", "in_legacy_master", "found", "status"],
        target,
    )


def comparative_counts(workspace, target):
    from summarize_panel import metadata_rows

    rows = metadata_rows(workspace / "n6/expanded")
    known_author = rows.metadata_authored_time.where(rows.strict)
    rows["author_date_utc"] = known_author.dt.floor("D")
    rows["july18_onset_or_later"] = (
        rows.author_date_utc.eq(pd.Timestamp("2024-07-18", tz="UTC")) &
        known_author.ge(pd.Timestamp("2024-07-18T15:00:00Z"))
    )
    rows["draw_number"] = rows.draw_number.mod(2)
    rows["known_in_scope"] = rows.known_in_scope.astype(bool)
    return write_counts(
        rows,
        ["country", "push_date", "author_date_utc", "july18_onset_or_later", "origin",
         "draw_number", "frame_count", "sample_count", "design_weight", "lookup_attempted",
         "status", "strict", "known_in_scope"],
        target,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--research-workspace", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new output directory.")
    args.output.mkdir(parents=True)
    sys.path.insert(0, str((args.research_workspace / "code/n6").resolve()))
    results = {
        "historical": historical_counts(args.research_workspace, args.output / "historical_counts.parquet"),
        "comparative": comparative_counts(args.research_workspace, args.output / "comparative_counts.parquet"),
    }
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()

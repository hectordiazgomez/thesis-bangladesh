"""Download public outage measurements and annual WDI context without estimation."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
import csv
import json
from pathlib import Path
import subprocess
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "raw"
UTC = timezone.utc
IODA = "https://api.ioda.inetintel.cc.gatech.edu/v2"
WDI = "https://api.worldbank.org/v2"
WINDOWS = (
    ("bangladesh-2024", "BD", "2024-07-01", "2024-09-05"),
    ("iran-2019", "IR", "2019-11-01", "2019-12-02"),
    ("kazakhstan-2022", "KZ", "2021-12-20", "2022-01-27"),
    ("venezuela-2019", "VE", "2019-02-21", "2019-04-02"),
    ("ethiopia-2020", "ET", "2020-06-15", "2020-08-07"),
    ("uganda-2021", "UG", "2021-01-01", "2021-02-01"),
    ("gabon-2023", "GA", "2023-08-12", "2023-09-13"),
    ("yemen-2022", "YE", "2022-01-06", "2022-02-08"),
    ("venezuela-2024", "VE", "2024-08-16", "2024-09-13"),
)
WDI_ECONOMIES = "BGD;IRN;KAZ;VEN;ETH;UGA;GAB;YEM;PAK;CUB;IRQ;SYR;SEN;MRT"
WDI_INDICATORS = ("IT.NET.USER.ZS", "IT.NET.BBND.P2", "IT.CEL.SETS.P2")


def epoch(date):
    return int(datetime.fromisoformat(date).replace(tzinfo=UTC).timestamp())


def iso(epoch_seconds):
    return datetime.fromtimestamp(epoch_seconds, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def save_csv(filename, rows):
    if not rows:
        return
    with (ROOT / filename).open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


def request(job):
    key, url = job
    target = RAW / key
    p = subprocess.run(
        [
            "/usr/bin/curl", "-L", "-sS", "--compressed", "--retry", "2",
            "--retry-delay", "1", "--max-time", "45",
            "-w", "%{http_code}", "-o", str(target), url,
        ],
        capture_output=True,
        text=True,
    )
    body = target.read_bytes() if target.exists() else b""
    entry = {
        "file": f"raw/{key}",
        "url": url,
        "retrieved_at_utc": iso(datetime.now(UTC).timestamp()),
        "status": p.stdout,
        "bytes": len(body),
        "sha256": sha256(body).hexdigest() if body else "",
        "error": p.stderr.strip(),
    }
    print(key, entry["status"], entry["bytes"], flush=True)
    return entry


def parse_ioda(manifest, telemetry, coverage):
    for case_id, country, start, until in WINDOWS:
        name = f"ioda-signals-{case_id}.json"
        if manifest[name]["status"] != "200":
            continue
        response = json.loads((RAW / name).read_bytes())
        if response.get("error"):
            raise ValueError(f"IODA error for {case_id}: {response['error']}")
        series = [item for result in response["data"] for item in result]
        if not series:
            coverage.append({
                "case_id": case_id, "country_iso2": country, "country": "",
                "source": "", "subtype": "", "step_seconds": "",
                "raw_file": f"raw/{name}",
                "start_inclusive_utc": iso(epoch(start)),
                "end_exclusive_utc": iso(epoch(until)),
                "rows": 0, "nonmissing": 0, "missing": "",
                "alignment": "no_series",
            })
            continue
        for s in series:
            if s["entityCode"] != country or s["step"] <= 0:
                raise ValueError(f"Malformed IODA response for {case_id}")
            n = len(s["values"])
            aligned = n == (s["until"] - s["from"]) // s["step"]
            row = {
                "case_id": case_id, "country_iso2": country, "country": s["entityName"],
                "source": s["datasource"], "subtype": s["subtype"], "step_seconds": s["step"],
                "raw_file": f"raw/{name}",
            }
            if aligned:
                for i, value in enumerate(s["values"]):
                    ts = s["from"] + i * s["step"]
                    telemetry.append({**row, "timestamp_utc": iso(ts), "raw_value": value})
            nonmissing = sum(v is not None for v in s["values"])
            coverage.append({
                **row,
                "start_inclusive_utc": iso(s["from"]),
                "end_exclusive_utc": iso(s["until"]),
                "rows": n, "nonmissing": nonmissing, "missing": n - nonmissing,
                "alignment": "aligned" if aligned else "length_mismatch_raw_only",
            })


def parse_wdi(manifest):
    wdi = []
    for indicator in WDI_INDICATORS:
        name = f"wdi-{indicator}.json"
        if manifest[name]["status"] != "200":
            continue
        meta, series = json.loads((RAW / name).read_bytes())
        if meta["pages"] != 1 or meta["total"] != len(series):
            raise ValueError(f"Incomplete WDI response for {indicator}")
        for s in series:
            if s["indicator"]["id"] != indicator:
                raise ValueError(f"Wrong indicator in {name}")
            wdi.append({
                "country_iso3": s["countryiso3code"], "country": s["country"]["value"],
                "year": s["date"], "indicator": indicator, "indicator_name": s["indicator"]["value"],
                "value": s["value"], "observation_status": s["obs_status"],
                "source_updated": meta["lastupdated"], "raw_file": f"raw/{name}",
            })
    save_csv("wdi-connectivity.csv", wdi)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reuse", action="store_true", help="Reparse existing raw responses.")
    args = parser.parse_args()
    RAW.mkdir(exist_ok=True)
    jobs = {}
    for case_id, country, start, until in WINDOWS:
        query = urlencode({"from": epoch(start), "until": epoch(until)})
        jobs[f"ioda-signals-{case_id}.json"] = f"{IODA}/signals/raw/country/{country}?{query}"

    context_query = urlencode({"date": "2018:2025", "format": "json", "source": "2", "per_page": "200"})
    for indicator in WDI_INDICATORS:
        jobs[f"wdi-{indicator}.json"] = f"{WDI}/country/{WDI_ECONOMIES}/indicator/{indicator}?{context_query}"
        jobs[f"wdi-metadata-{indicator}.json"] = f"{WDI}/indicator/{indicator}?format=json&source=2"

    if args.reuse:
        with (ROOT / "download-manifest.csv").open(newline="", encoding="utf-8") as fh:
            entries = list(csv.DictReader(fh))
    else:
        with ThreadPoolExecutor(max_workers=5) as pool:
            entries = list(pool.map(request, jobs.items()))
        save_csv("download-manifest.csv", entries)
    manifest = {Path(entry["file"]).name: entry for entry in entries}
    telemetry = []
    coverage = []
    parse_ioda(manifest, telemetry, coverage)
    save_csv("ioda-telemetry-utc.csv", telemetry)
    save_csv("ioda-signal-coverage.csv", coverage)
    parse_wdi(manifest)


if __name__ == "__main__":
    main()

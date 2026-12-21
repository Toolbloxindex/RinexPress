"""Descriptive context only. Earlier modification lags on the same prefixes."""

import argparse
import csv
import io
from datetime import UTC, datetime, timedelta
from pathlib import Path
from statistics import median

from visibility_select import OUT, fixed, previous, require, save, sha

PIN = "2c3d7de4cc6efd415a377ab92e12c911902081739607835afb54995d12928812"


def dates(row):
    nominal = datetime.strptime(row["filename"].split("_")[2], "%Y%j%H%M").replace(
        tzinfo=UTC
    ) + timedelta(seconds=900)
    modified = datetime.fromisoformat(row["last_modified"])
    require(modified.utcoffset() == timedelta(0), "Modification zone")
    return (modified - nominal).total_seconds()


def format_csv(rows):
    buf = io.StringIO(newline="")
    out = csv.DictWriter(buf, list(rows[0]), lineterminator="\n")
    out.writeheader()
    out.writerows(rows)
    return buf.getvalue().encode()


def create(check, source):
    stations = {a["url"].rsplit("/", 1)[1][:11] for a in fixed()["assignments"]}
    keys = {
        n
        for group in previous("inventory").values()
        for n in group
        if n[:11] in stations
    }
    require(len(keys) == 256 and len(stations) == 8, "Historical sample")
    if source is not None:
        content = source.read_bytes()
        require(sha(content) == PIN, "Cadence metadata identity")
    else:
        require(check, "Cadence metadata required on first use")
        content = (OUT / "prior.csv").read_bytes()
    selected = [
        {"filename": r["filename"], "last_modified": r["last_modified"]}
        for r in csv.DictReader(io.StringIO(content.decode()))
        if r["filename"] in keys
    ]
    require(
        len(selected) == len(keys) and {r["filename"] for r in selected} == keys,
        "Missing or duplicate historical records",
    )
    selected.sort(key=lambda r: r["filename"])
    save(OUT / "prior.csv", format_csv(selected), check)
    result = []
    for name in sorted(stations):
        lags = [dates(item) for item in selected if item["filename"].startswith(name)]
        require(len(lags) == 32, "Station history")
        result.append(
            {
                "station": name[:4],
                "labels": len(lags),
                "minimum_s": min(lags),
                "median_s": median(lags),
                "last_four_median_s": median(lags[-4:]),
                "maximum_s": max(lags),
                "at_most_120_s": sum(v <= 120 for v in lags),
                "over_600_s": sum(v > 600 for v in lags),
                "over_day": sum(v > 86400 for v in lags),
            }
        )
    data = format_csv(result)
    save(OUT / "prior_summary.csv", data, check)
    print(data.decode(), end="")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--source", type=Path)
    args = parser.parse_args()
    create(args.check, args.source)

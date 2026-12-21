"""Reconcile chronology and the prior primary clock without changing any delivery claim."""

import argparse
import csv
import json
from collections import Counter, defaultdict
from io import StringIO
from math import ceil
from pathlib import Path
from statistics import median

from stamp_clock import HOUR, candidates, close_epoch, require
from stamp_compare import OUT, PINS, digest, manifest, tools

CLOCKS = ("generation", "conversion_as_utc", "mtime", "modified")
DELAYS = (30, 120, 300, 3600)


def elapsed(b):
    age = 900 - b["last_ticks"] / 10_000_000
    return (
        age
        + 15
        + (b["bytes"] + 1024) * 8 / 16500
        + 5 * (b["encode_cpu"] + b["verify_cpu"])
        + b["decode_cpu"]
    )


def interval(marker, broaden=0):
    if marker is None:
        return 0, 0
    lag, width = marker
    return max(0, lag - 2 - broaden), max(0, lag + width + 2 + broaden)


def detail(item):
    result = {
        k: item[k] for k in ("key", "cohort", "site", "date", "slot", "source", "issue")
    }
    result["available"] = int(item["issue"] is None)
    result["header_error"] = item.get("header_error")
    close = close_epoch(item["date"], item["slot"])
    times = (
        candidates(item, close)
        if result["available"] and not result["header_error"]
        else {}
    )
    for kind in ("rnx", "crx"):
        header = item.get(kind, {})
        result[kind + "_program"] = header.get("program")
        result[kind + "_state"] = header.get("state")
        result[kind + "_label"] = header.get("label")
    result["reprocessing_comments"] = item.get("reprocessing_comments")
    original = elapsed(item["earlier"]) if "earlier" in item else None
    result["baseline_s"] = original
    for name in CLOCKS:
        marker = times.get(name)
        result[name + "_lag_s"] = marker[0] if marker else None
        result[name + "_resolution_s"] = marker[1] if marker else None
        for delta in (0, 60):
            bounds = interval(marker, delta)
            for tag, wait in zip(("lower", "upper"), bounds, strict=True):
                result[f"{name}_{tag}_{delta}_late"] = (
                    int(original + wait > 300) if original is not None else None
                )
    for start, finish in (
        ("generation", "conversion_as_utc"),
        ("generation", "mtime"),
        ("generation", "modified"),
        ("conversion_as_utc", "mtime"),
        ("conversion_as_utc", "modified"),
        ("mtime", "modified"),
    ):
        name = start + "_to_" + finish
        a, b = times.get(start), times.get(finish)
        # Each endpoint has a reported resolution and two seconds of tolerance.
        result[name + "_s"] = b[0] - a[0] if a and b else None
        result[name + "_before"] = int(b[0] + b[1] + 4 < a[0]) if a and b else None
        result[name + "_after_hour"] = (
            int(b[0] - a[0] - a[1] - 4 > HOUR) if a and b else None
        )
    return result


def spread(values):
    x = sorted(v for v in values if v is not None)
    return (
        {
            "n": len(x),
            "min": x[0],
            "median": median(x),
            "p95": x[ceil(0.95 * len(x)) - 1],
            "max": x[-1],
            "negative": sum(v < 0 for v in x),
        }
        if x
        else {"n": 0}
    )


def summarize(rows, full=False):
    report = {
        "assigned": len(rows),
        "available": sum(x["available"] for x in rows),
        "header_issues": sum(bool(x["header_error"]) for x in rows),
        "comments": sum(bool(x["reprocessing_comments"]) for x in rows),
    }
    for k in ("rnx", "crx"):
        report[k + "_states"] = dict(
            Counter(x[k + "_state"] for x in rows if x[k + "_state"] is not None)
        )
        if full:
            report[k + "_programs"] = dict(
                Counter(x[k + "_program"] for x in rows if x[k + "_program"])
            )
    for label in CLOCKS:
        lags = [x[label + "_lag_s"] for x in rows if x[label + "_lag_s"] is not None]
        record = spread(lags)
        record["at_least"] = {str(v): sum(t >= v for t in lags) for v in DELAYS}
        record["conservative"] = {str(v): sum(t - 2 >= v for t in lags) for v in DELAYS}
        record["distinct_times"] = len(
            {
                close_epoch(x["date"], x["slot"]) + x[label + "_lag_s"]
                for x in rows
                if x[label + "_lag_s"] is not None
            }
        )
        report[label] = record
    if full:
        for column in rows[0]:
            if column.endswith("_before"):
                label = column[:-7]
                report[label] = {
                    "elapsed_s": spread([x[label + "_s"] for x in rows]),
                    "reversed": sum(x[column] or 0 for x in rows),
                    "after_hour": sum(x[label + "_after_hour"] or 0 for x in rows),
                }
    if rows[0]["baseline_s"] is not None:
        report["on_time_without_delay"] = sum(x["baseline_s"] <= 300 for x in rows)
        report["late"] = {
            key: sum(x[key] for x in rows) for key in rows[0] if key.endswith("_late")
        }
    return report


def decide(rows):
    primary = [r for r in rows if r["cohort"] == "quarter-fresh"]
    require(
        len(primary) == 528 and all(r["baseline_s"] <= 300 for r in primary),
        "Earlier conclusion",
    )
    eligible = [r for r in primary if r["generation_lag_s"] is not None]
    coverage = {
        "explicit": len(eligible),
        "sites": len({r["site"] for r in eligible}),
        "dates": len({r["date"] for r in eligible}),
    }
    qualified = (
        coverage["explicit"] >= 476
        and coverage["sites"] >= 10
        and coverage["dates"] == 2
    )
    lost = [r["key"] for r in primary if r["generation_lower_0_late"]]
    return {
        "verdict": "INCONCLUSIVE"
        if not qualified
        else "PROMISING"
        if len(lost) >= 27
        else "STOP",
        "coverage": coverage,
        "changed": len(lost),
        "affected": lost,
    }


def calculate(data):
    rows = [detail(x) for x in data]
    summary = decide(rows)
    summary.update(assigned=len(rows), available=sum(x["available"] for x in rows))
    require(summary["assigned"] == 2112 and summary["available"] == 1854, "Cohort")
    for group in ("cohort", "date", "source", "site"):
        table = defaultdict(list)
        for row in rows:
            key = (
                row["cohort"] if group == "cohort" else row["cohort"] + "/" + row[group]
            )
            table[key].append(row)
        summary["by_" + group] = {
            k: summarize(v, group in ("cohort", "source"))
            for k, v in sorted(table.items())
        }
    return summary, rows


def main(args):
    info = json.loads((OUT / "environment.json").read_bytes())
    require(info["inputs"] == PINS and info["elapsed_s"] <= 1800, "Budget and inputs")
    if args.check_source:
        require(info["tools"] == tools(), "Changed analysis code")
    data = (OUT / "labels.jsonl").read_bytes()
    markers = [json.loads(line) for line in data.splitlines()]
    if args.sources or args.combined:
        for entry, (prior, _) in zip(markers, manifest(args.sources), strict=True):
            require(all(entry[k] == v for k, v in prior.items()), "Changed assignments")
    summary, rows = calculate(markers)
    summary.update(
        labels_sha256=digest(data),
        environment_sha256=digest((OUT / "environment.json").read_bytes()),
    )
    stream = StringIO()
    file = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
    file.writeheader()
    file.writerows(rows)
    for name, body in (
        ("summary.json", json.dumps(summary, indent=2, sort_keys=True) + "\n"),
        ("clocks.csv", stream.getvalue()),
    ):
        dest = OUT / name
        if args.check:
            require(dest.read_bytes() == body.encode(), "Different " + name)
        else:
            with dest.open("xb") as file:
                file.write(body.encode())
    print(
        summary["verdict"], summary["coverage"], "primary changes", summary["changed"]
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    p.add_argument("--check-source", action="store_true")
    m = p.add_mutually_exclusive_group()
    m.add_argument("--sources", type=Path)
    m.add_argument("--combined", action="store_true")
    main(p.parse_args())

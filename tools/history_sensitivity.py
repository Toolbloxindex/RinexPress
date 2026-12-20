"""Descriptive diagnostics for history and the earlier western Europe trial.

All times are taken from the same existing measurements. The paired fixed
observation baseline uses the default SRNX encoder with Zstandard 19, includes
both stages, and reports input conversion separately. These comparisons do
not revise the original gates or substitute unverified reference results.
"""

import argparse
import json
import random
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from statistics import median

from fetch import ROOT, write
from history_analysis import OUT, station
from replication_analysis import (
    DRAWS,
    SEED,
    aggregate,
    bounds,
    demand,
    gain,
    group_summary,
)
from west_analysis import station as western_station

BUSY = ("2026-12-20T20:09:42+00:00", "2026-12-20T20:19:00+00:00")


def inputs(folder, row_fn):
    rows = json.loads((folder / "inputs.json").read_bytes())
    rows = [r for r in rows if "problem" not in r]
    entries = [
        json.loads(s) for s in (folder / "measurements.jsonl").read_bytes().splitlines()
    ]
    return [
        attach(row_fn(raw, entry), entry)
        for raw, entry in zip(rows, entries, strict=True)
    ]


def attach(row, entry):
    row["service"] = row.get("service", row["cohort"])
    row["adaptive_bytes"] = min(row["delivery_bytes"], row["published_bytes"])
    row["cpu"] = entry["cpu"]
    row["worker"] = entry["worker"]
    if row["paired"]:
        m = entry["methods"]
        row["fixed_bytes"] = m["srnx_zstd19"]["size"]
        demand(row["fixed_bytes"] >= row["best_bytes"], "Impossible minimum")
        for stage in ("encode", "decode"):
            k = stage + "_cpu_s"
            row["fixed_" + k] = sum(
                m[key][stage]["cpu_s"] for key in ("srnx", "srnx_zstd19")
            )
        row["convert_cpu_s"] = (
            entry["conversion_time"]["cpu_s"] if row["converted"] else 0
        )
        row["fixed_with_conversion_encode_cpu_s"] = (
            row["fixed_encode_cpu_s"] + row["convert_cpu_s"]
        )
    return row


def measured(rows):
    if not rows:
        return {"sites": 0}
    p = [r for r in rows if r["paired"]]
    result = {
        "sites": len(rows),
        "paired": len(p),
        "download_bytes": sum(r["published_bytes"] for r in rows),
        "all_archive_bytes": sum(r["delivery_bytes"] for r in rows),
        "keep_smaller_bytes": sum(r["adaptive_bytes"] for r in rows),
        "keep_original": sum(r["delivery_bytes"] >= r["published_bytes"] for r in rows),
        "saved_vs_download": aggregate(rows, "adaptive_bytes", "published_bytes"),
        "stored": sum(r["recipe"] == "stored" for r in rows),
        "text_larger_than_original": [
            r["site"] for r in rows if r["rxp_bytes"] > r["published_bytes"]
        ],
        "CPU_s": sum(r["total_cpu_s"] for r in rows),
        "worker_wall_s": sum(r["total_wall_s"] for r in rows),
        "median_cpu_to_wall": median(
            r["total_cpu_s"] / r["total_wall_s"] for r in rows
        ),
    }
    if not p:
        return result
    sums = {
        field: sum(r[field] for r in p)
        for field in (
            "published_bytes",
            "best_bytes",
            "fixed_bytes",
            "delivery_bytes",
            "adaptive_bytes",
            "rxp_bytes",
            "convert_cpu_s",
            "fixed_with_conversion_encode_cpu_s",
        )
    }
    for method in ("fixed", "rxp", "delivery"):
        for stage in ("encode", "decode"):
            field = method + "_" + stage + "_cpu_s"
            sums[field] = sum(r[field] for r in p)
    result["paired_sums"] = sums
    result["equals_minimum"] = sum(r["fixed_bytes"] == r["best_bytes"] for r in p)
    for name in ("rxp", "delivery", "adaptive"):
        k = name + "_bytes"
        stats = {
            "wins": sum(r[k] < r["fixed_bytes"] for r in p),
            "ties": sum(r[k] == r["fixed_bytes"] for r in p),
            "median": median(gain(r[k], r["fixed_bytes"]) for r in p),
            "aggregate": aggregate(p, k, "fixed_bytes"),
            "vs_minimum": aggregate(p, k, "best_bytes"),
        }
        if name != "adaptive":
            for stage in ("encode", "decode"):
                cost = stage + "_cpu_s"
                stats["median_" + stage + "_cpu_ratio"] = median(
                    r[name + "_" + cost] / max(1e-9, r["fixed_" + cost]) for r in p
                )
        result[name + "_vs_fixed"] = stats
    return result


def omit(rows, by, metric):
    paired = [r for r in rows if r["paired"]]
    groups = sorted({r[by] for r in paired})
    if len(groups) < 2:
        return None
    samples = {
        key: aggregate([r for r in paired if r[by] != key], metric, "best_bytes")
        for key in groups
    }
    extrema = min(samples, key=samples.get), max(samples, key=samples.get)
    return {
        label: {"omitted": key, "gain": samples[key]}
        for label, key in zip(("low", "high"), extrema, strict=True)
    }


def aggregate_intervals(rows, draws=DRAWS):
    """Paired files only, resampling dates and then sites within each date."""
    data = defaultdict(list)
    for r in rows:
        if r["paired"]:
            data[r["group"]].append(
                tuple(
                    r[k]
                    for k in (
                        "delivery_bytes",
                        "rxp_bytes",
                        "best_bytes",
                        "fixed_bytes",
                    )
                )
            )
    dates = list(data.values())
    if not dates:
        return None
    rng = random.Random(SEED)
    values = defaultdict(list)
    for _ in range(draws):
        x, y, b, f = 0, 0, 0, 0
        for date in rng.choices(dates, k=len(dates)):
            for delivery, text, best, fixed in rng.choices(date, k=len(date)):
                x += delivery
                y += text
                b += best
                f += fixed
        values["delivery_vs_minimum"].append(gain(x, b))
        values["text_vs_minimum"].append(gain(y, b))
        values["delivery_vs_fixed"].append(gain(x, f))
        values["text_vs_fixed"].append(gain(y, f))
    return {
        "dates": len(dates),
        "draws": draws,
        "seed": SEED,
        "ci95": {k: bounds(x) for k, x in values.items()},
    }


def service(rows):
    return {
        "all": measured(rows),
        "paired_aggregate": aggregate_intervals(rows),
        "raw_standard_only": measured(
            [r for r in rows if r["direct_input"] and not r["corrected"]]
        ),
        "omit_one": {
            b: {k: omit(rows, b, k) for k in ("delivery_bytes", "rxp_bytes")}
            for b in ("site", "group", "family", "year")
        },
        "receiver": {
            model: measured([r for r in rows if r["receiver"] == model])
            for model in sorted({r["receiver"] for r in rows})
        },
        "dissent": [
            {
                key: r[key]
                for key in (
                    "site",
                    "group",
                    "receiver",
                    "recipe",
                    "published_bytes",
                    "delivery_bytes",
                    "rxp_bytes",
                    "best_bytes",
                    "best_method",
                    "paired",
                    "exact_vs_best",
                    "gain",
                )
            }
            for r in rows
            if not r["paired"]
            or r["exact_vs_best"] <= 0
            or r["gain"] <= 0
            or r["recipe"] == "stored"
        ],
    }


def schedule(rows, folder):
    receipts = []
    for r in rows:
        attempts = [
            [int(s) for s in line.split()]
            for line in (folder / f"{r['id']:03d}.attempts").read_text().splitlines()
        ]
        receipts.append({"id": r["id"], "attempts": attempts})
    return receipts


def clock_summary(rows, receipts):
    begin, end = [datetime.fromisoformat(k).timestamp() for k in BUSY]
    for row, receipt in zip(rows, receipts, strict=True):
        stamps = receipt["attempts"]
        demand(
            receipt["id"] == row["id"]
            and len(stamps) == row["attempt"]
            and stamps[-1][1] == row["cpu"]
            and all(len(stamp) == 3 and min(stamp) >= 0 for stamp in stamps),
            "Attempt runs differ",
        )
        start = stamps[-1][0]
        # The start wall clock was rounded down to seconds. Flag any possible
        # overlap using its latest possible start plus measured elapsed time.
        row["busy"] = start < end and start + 1 + row["total_wall_s"] > begin
    return {
        "possible_overlap_utc": list(BUSY),
        "affected": [r["site"] for r in rows if r["busy"]],
        "overlapping": measured([r for r in rows if r["busy"]]),
        "other": measured([r for r in rows if not r["busy"]]),
        "exclude_window_by_service": {
            k: group_summary([r for r in rows if not r["busy"] and r["service"] == k])
            for k in sorted({r["service"] for r in rows})
        },
        "by_processor": {
            str(k): measured([r for r in rows if r["cpu"] == k])
            for k in sorted({r["cpu"] for r in rows})
        },
    }


def main(a):
    western = inputs(a.west_study, western_station)
    history = inputs(OUT, station)
    provenance = OUT / "attempts.json"
    receipts = (
        json.loads(provenance.read_bytes())
        if a.check
        else schedule(history, a.attempt_source)
    )
    result = {
        "west": {
            k: measured([r for r in western if k == "all" or r["service"] == k])
            for k in ("all", "NSGI", "ERGNSS", "IGN")
        },
        "history": {
            k: service([r for r in history if r["service"] == k])
            for k in ("BKG", "GA", "RBMC")
        },
        "timing": clock_summary(history, receipts),
    }
    target = OUT / "sensitivity.json"
    if a.check:
        demand(result == json.loads(target.read_bytes()), "Diagnostics changed")
        print("Recomputed fixed comparisons, timing windows and site sensitivities.")
        return
    write(provenance, receipts)
    write(target, result)
    print("Supplement only. All registered decisions are unchanged.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--west-study", type=Path, default=ROOT / "studies/west")
    p.add_argument("--attempt-source", type=Path, default=ROOT / "cache/scores-history")
    p.add_argument("--check", action="store_true")
    main(p.parse_args())

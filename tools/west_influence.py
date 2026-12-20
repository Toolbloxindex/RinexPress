"""Exploratory influence and operational costs after opening the western study."""

import argparse
import csv
import json
import random
from collections import defaultdict
from pathlib import Path
from statistics import median

from replication_analysis import DRAWS, SEED, bounds

STUDY = Path(__file__).resolve().parents[1] / "studies/west"


def total(rows, field):
    return sum(int(r[field]) for r in rows)


def volume(rows):
    src = total(rows, "published_bytes")
    ref = total(rows, "best_bytes")
    exact = total(rows, "delivery_bytes")
    txt = total(rows, "rxp_bytes")
    return {
        "sites": len(rows),
        "exact_gross": 1 - exact / src,
        "exact_against_minimum": 1 - exact / ref,
        "text_against_minimum": 1 - txt / ref,
        "net_exact_bytes_vs_minimum": ref - exact,
        "net_text_bytes_vs_minimum": ref - txt,
    }


def bootstrap(rows):
    days = defaultdict(list)
    for r in rows:
        days[r["group"]].append(
            (int(r["delivery_bytes"]), int(r["rxp_bytes"]), int(r["best_bytes"]))
        )
    groups = list(days.values())
    rng = random.Random(SEED)
    exact, text = [], []
    for _ in range(DRAWS):
        sample = []
        for day in rng.choices(groups, k=len(groups)):
            sample.extend(rng.choices(day, k=len(day)))
        e, t, ref = zip(*sample, strict=True)
        exact.append(1 - sum(e) / sum(ref))
        text.append(1 - sum(t) / sum(ref))
    return {
        "days": len(groups),
        "exact_against_minimum_ci95": bounds(exact),
        "text_against_minimum_ci95": bounds(text),
    }


def leave_one(rows, field):
    keys = sorted({r[field] for r in rows})
    values = {k: volume([r for r in rows if r[field] != k]) for k in keys}
    return {
        "units": len(values),
        "min": {
            k: min((v[k], name) for name, v in values.items())
            for k in next(iter(values.values()))
        },
        "max": {
            k: max((v[k], name) for name, v in values.items())
            for k in next(iter(values.values()))
        },
        "nonpositive_exact_omissions": [
            k for k, v in values.items() if v["exact_against_minimum"] <= 0
        ],
    }


def cost(rows):
    src = total(rows, "published_bytes")
    enc = sum(float(r["delivery_encode_cpu_s"]) for r in rows)
    dec = sum(float(r["delivery_decode_cpu_s"]) for r in rows)
    return {
        "delivery_encode_cpu_s": enc,
        "delivery_decode_cpu_s": dec,
        "encode_core_hours_per_published_TB": enc * 1e12 / (3600 * src),
        "decode_core_hours_per_published_TB": dec * 1e12 / (3600 * src),
        "median_delivery_over_scan_decoder_cpu": median(
            float(r["delivery_decode_cpu_s"]) / float(r["scan_decode_cpu_s"])
            for r in rows
        ),
    }


def main(check):
    with (STUDY / "by_site.csv").open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if len(rows) != 144 or any(r["paired"] != "True" for r in rows):
        raise ValueError("This diagnostic requires the original complete panel")
    vulnerable = sorted(
        (
            int(r["published_bytes"]) + 88 - int(r["delivery_bytes"]),
            r["site"],
        )
        for r in rows
        if r["recipe"] != "stored"
    )
    margin = volume(rows)["net_exact_bytes_vs_minimum"]
    result = {
        "analysis": "post hoc, does not alter registered decisions",
        "draws": DRAWS,
        "seed": SEED,
        "all": volume(rows) | bootstrap(rows) | cost(rows),
        "one_more_literal": {
            "candidates": len(vulnerable),
            "lost_margin": [site for extra, site in vulnerable if extra >= margin],
            "largest_addition": vulnerable[-1],
        },
        "omissions": {
            key: leave_one(rows, key)
            for key in ("service", "group", "site", "family")
        },
        "service": {
            name: volume(subset) | bootstrap(subset)
            for name in sorted({r["service"] for r in rows})
            if (subset := [r for r in rows if r["service"] == name])
        },
        "family": {
            name: volume([r for r in rows if r["family"] == name])
            for name in sorted({r["family"] for r in rows})
        },
    }
    data = (json.dumps(result, indent=2, allow_nan=False) + "\n").encode()
    path = STUDY / "influence.json"
    if check:
        if path.read_bytes() != data:
            raise ValueError("The diagnostic differs from the original output")
        print("Recomputed all exploratory summaries exactly.")
    else:
        path.write_bytes(data)
        print(data.decode())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    main(parser.parse_args().check)

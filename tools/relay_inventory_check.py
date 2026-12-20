"""Descriptive coverage check using only recorded directory size labels.

Assume a clock age of one second at file closure. This comparison uses no
measured archive sizes, observed epoch stamps or runtime data.
"""

import argparse
import json
from collections import Counter

from fetch import write
from relay_select import OUT, estimate, require
from window_model import LIMIT, RATES, RESERVE


def panel(sizes, labels):
    n = sum(labels.values())
    require(len(sizes) > 0 and n > 0, "Empty frame")
    directory = estimate(labels)
    intervals = [(estimate({label: 1}), amount) for label, amount in labels.items()]
    ratios = {}
    for rate in RATES:
        ceiling = (LIMIT - RESERVE - 1) * 125 * rate
        ratios[str(rate)] = {
            "direct_bytes": ceiling,
            "sample": sum(x <= ceiling for x in sizes),
            "listed_definite": sum(n for x, n in intervals if x["upper"] <= ceiling),
            "listed_nominal": sum(n for x, n in intervals if x["nominal"] <= ceiling),
            "listed_possible": sum(n for x, n in intervals if x["lower"] <= ceiling),
        }
    return {
        "sample_n": len(sizes),
        "directory_n": n,
        "sample_mean": sum(sizes) / len(sizes),
        "directory_nominal_mean": directory["nominal"] / n,
        "relative_mean": (sum(sizes) / len(sizes)) / (directory["nominal"] / n),
        "direct_count_by_kbps": ratios,
    }


def report():
    inv = json.loads((OUT / "inventory.json").read_bytes())
    inputs = json.loads((OUT / "inputs.json").read_bytes())
    main = [r for r in inputs if r["role"] == "main"]
    require(len(main) == 512, "Changed panel")
    sizes = Counter()
    groups = {}
    for day, entry in inv.items():
        labels = entry["size_counts"]
        require(
            sum(labels.values()) == entry["files"]
            and estimate(labels) == entry["volume"],
            "Directory inventory",
        )
        sizes.update(labels)
        groups[day] = panel(
            [r["published_bytes"] for r in main if r["group"] == day], labels
        )
    all_rows = panel([r["published_bytes"] for r in main], sizes)
    return {
        "all": all_rows,
        "by_day": groups,
        "receiver_files": dict(Counter(r["receiver"] for r in main)),
        "source_files": dict(Counter(r["url"].rsplit("/", 1)[1][10] for r in main)),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    args = p.parse_args()
    result = report()
    target = OUT / "sample_size.json"
    if args.check:
        require(json.loads(target.read_bytes()) == result, "Source coverage changed")
    else:
        write(target, result)
    print(result["all"]["direct_count_by_kbps"]["16.5"])

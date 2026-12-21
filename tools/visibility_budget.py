"""Post hoc payload ceilings for known positive HEAD lengths. Offline arithmetic only."""

import argparse
import csv
import io
from decimal import Decimal as D

from visibility_select import OUT, require, save

# Give the reader an entire 300 seconds from UTC close. No epoch age, metadata
# retrieval, subsequent GET, queuing, sender or receiver CPU is charged.
SPEED = 16_500
SCALE = 10**9


def ns(text):
    if not text:
        return None
    scaled = D(text) * SCALE
    require(scaled == int(scaled), "Subnanosecond input")
    return int(scaled)


def bound(wait, reserve, framing):
    left = (300 - reserve) * SCALE - max(wait, 0)
    return max(0, left * SPEED // (8 * SCALE) - framing)


def compare(row):
    seen = row["observed_presence"] == "True"
    size = int(row["announced_bytes"]) if seen else None
    require(bool(size) == seen, "Announced length")
    starts = {
        "at_close": 0,
        "as_modified": ns(row["modified_s"]),
        "as_checked": ns(row["first_presence_upper_s"]),
        "fixed_120": 120 * SCALE,
    }
    for case, wait in starts.items():
        bare = budget = direct = half = reduction = None
        if seen and wait is not None:
            bare = bound(wait, 0, 0)
            budget = bound(wait, 15, 1024)
            direct = size <= budget
            half = (size + 1) // 2 <= budget
            reduction = 100 * max(0, size - budget) / size
        yield {
            "id": row["id"],
            "station": row["station"],
            "slot": row["slot"],
            "case": case,
            "announced_bytes": size,
            "wait_ns": wait if seen else None,
            "wire_only_limit": bare,
            "limit_with_reserve": budget,
            "direct_with_reserve": direct,
            "half_with_reserve": half,
            "minimum_reduction_pct_with_reserve": reduction,
        }


def build(check):
    assert bound(0, 0, 0) == 618_750
    assert bound(0, 15, 1024) == 586_788
    assert bound(300 * SCALE, 0, 0) == 0
    assert bound(120 * SCALE, 15, 1024) == 339_288
    assert bound(-30, 0, 0) == bound(0, 0, 0)
    assert bound(300 * SCALE - 484849, 0, 0) == 1
    assert bound(300 * SCALE - 484848, 0, 0) == 0
    with (OUT / "observed.csv").open("r", newline="") as stream:
        rows = [r for source in csv.DictReader(stream) for r in compare(source)]
    require(len(rows) == 128, "Assignment count")
    for case in dict.fromkeys(r["case"] for r in rows):
        panel = [
            row
            for row in rows
            if row["case"] == case and row["limit_with_reserve"] is not None
        ]
        print(
            case,
            len(panel),
            "observed",
            sum(r["announced_bytes"] <= r["wire_only_limit"] for r in panel),
            "fit bare",
            sum(r["direct_with_reserve"] for r in panel),
            "fit with reserve",
            sum(r["half_with_reserve"] for r in panel),
            "fit at half size",
        )
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    save(OUT / "posthoc.csv", stream.getvalue().encode(), check)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    build(parser.parse_args().check)

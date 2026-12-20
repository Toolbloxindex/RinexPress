"""Descriptive model of file-by-file overlap and sensitivity to batch size.

This calculation is separate from all registered serial gates. A sender would
need a protocol allowing independent per-file release after its own checks.
No deployed stream implementation or network measurements are implied.
"""

import argparse
import json
from collections import defaultdict
from statistics import median

from fetch import write
from relay_analysis import detail, receiver_info
from relay_model import EXTRA_BYTES, RATES, aggregate, wire
from relay_select import OUT, require


def pipeline(rows, receiver, rate, *, cached=False, cold=True):
    """Three sequential stages with no extra queue beyond the active files."""
    encoder_free = 0.0
    link_free = wire(receiver.size, rate) if cold else 0.0
    decoder_free = link_free + receiver.setup if cold else 0.0
    for r in rows:
        ready = (
            encoder_free
            if cached
            else encoder_free + r["delivery_encode_cpu_s"] + r["delivery_verify_cpu_s"]
        )
        # The producer may begin the next file when the current one goes on wire.
        encoder_free = max(ready, link_free)
        sent = encoder_free + wire(r["delivery_bytes"] + EXTRA_BYTES, rate)
        # With no downstream queue, the link waits for handoff at the decoder.
        link_free = max(sent, decoder_free)
        decoder_free = link_free + r["delivery_decode_cpu_s"]
    return decoder_free


def balanced(rows):
    by_day = defaultdict(list)
    for row in rows:
        by_day[row["group"]].append(row)
    days = sorted(by_day)
    require(
        len(days) == 8 and all(len(v) == 64 for v in by_day.values()),
        "Expected complete dates",
    )
    packets = []
    for stride in (0, 1):
        for start in range(0, 64, 4):
            units = [by_day[d][start : start + 4] for d in days[stride::2]]
            require(
                all(len({r["site"] for r in unit}) == 1 for unit in units),
                "Incomplete station-hour",
            )
            packets.append([r for unit in units for r in unit])
    require(
        sorted(r["id"] for r in rows)
        == sorted(r["id"] for packet in packets for r in packet),
        "Repeated observations",
    )
    return packets


def summarize(packets, receiver, rate, cached, cold):
    serial = []
    overlap = []
    for records in packets:
        batch = aggregate(records)
        simple = batch.compare(rate, receiver, cached=cached, cold=cold)
        seconds = pipeline(records, receiver, rate, cached=cached, cold=cold)
        require(seconds <= simple["total_s"] + 1e-5, "Overlap model overhead")
        serial.append(simple["gain"])
        overlap.append(1 - seconds / simple["direct_s"])

    def describe(xs):
        return {
            "win": sum(x > 0 for x in xs),
            "n": len(xs),
            "min": min(xs),
            "median": median(xs),
            "max": max(xs),
        }

    return {"serial": describe(serial), "overlap": describe(overlap)}


def analyze(rows, receiver):
    require(len(rows) == 512, "Main panel")
    cases = {}
    for speed in RATES:
        cases[str(speed)] = {}
        for cached in (False, True):
            for cold in (False, True):
                key = ("cached" if cached else "one_off") + (
                    "_cold" if cold else "_installed"
                )
                cases[str(speed)][key] = {
                    "full": summarize([rows], receiver, speed, cached, cold),
                    "four_site_16": summarize(
                        balanced(rows), receiver, speed, cached, cold
                    ),
                }
    batches = {}
    for n in (1, 4, 8, 16, 32, 64, 128, 256, 512):
        buckets = [rows[j : j + n] for j in range(0, len(rows), n)]
        batches[str(n)] = {
            "cold_one_off_1": summarize(buckets, receiver, 1, False, True),
            "cold_cached_5": summarize(buckets, receiver, 5, True, True),
        }
    return {"scenarios": cases, "contiguous_batches": batches}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    args = p.parse_args()
    inputs = [
        r for r in json.loads((OUT / "inputs.json").read_bytes()) if r["role"] == "main"
    ]
    entries = [
        json.loads(line)
        for line in (OUT / "measurements.jsonl").read_bytes().splitlines()
    ]
    native = receiver_info(
        json.loads((OUT / "host.json").read_bytes()),
        json.loads((OUT / "setup.json").read_bytes()),
    )["cpu"]
    data = [detail(r, x) for r, x in zip(inputs, entries, strict=True)]
    result = analyze(data, native)
    target = OUT / "overlap.json"
    if args.check:
        require(json.loads(target.read_bytes()) == result, "Batch sensitivity changed")
    else:
        write(target, result)
    print(
        "Computed the illustrative bounded-queue model and 32 disjoint four-site cases."
    )

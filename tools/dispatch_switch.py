"""After timing, alternate each pair of writers on a fixed, disjoint subset."""

import argparse
import json
import os
import sys
import time
import zlib
from pathlib import Path

from dispatch_codec import CheckedPacker
from dispatch_plan import (
    OUT,
    PANELS,
    ROOT,
    archive,
    formatted,
    read,
    require,
    sha,
    verify,
)
from flow_plan import filename
from flow_wire import Expected

DEST = OUT / "switches.json"


def sequence():
    # FR/AU use indices 0..3, AU/FX 4..7, FX/FR 8..11. No file repeats.
    for batch in range(3):
        for i in range(4 * batch, 4 * batch + 4):
            yield PANELS[batch], i
            yield PANELS[(batch + 1) % 3], i


def roster(plan):
    summary = read(OUT / "summary.json")
    require(
        summary["runs"] == 30 and summary["schedule_complete"],
        "Primary trial still incomplete",
    )
    raw = [json.loads(line) for line in (OUT / "runs.jsonl").read_bytes().splitlines()]
    require(len(raw) == 30, "Need complete primary receipts")
    controls = {
        v["case"]["panel"]: v
        for v in raw
        if v["case"]["route"] == "release" and v["case"]["round"] == 1
    }
    rows = []
    for panel, i in sequence():
        item = plan["panels"][panel][i]
        ref = controls[panel]["sender"]["messages"][i]["source"]
        require(ref["source_sha256"] == item["source_sha256"], "Control assignment")
        rows.append(
            (
                item,
                {
                    "panel": panel,
                    "id": item["id"],
                    "site": item["site"],
                    "source_sha256": item["source_sha256"],
                    "expected_wire_sha256": ref["packet"]["body_sha256"],
                    "expected_recipe": ref["candidate"]["recipe"],
                },
            )
        )
    return rows


def replay(args, plan, ordered):
    # This separate replay uses only one processor. It is not a speed comparison.
    require(
        sys.platform == "linux" and sys.version_info[:2] == (3, 14),
        "Historical Linux environment",
    )
    os.sched_setaffinity(0, {6})
    os.environ["GOMAXPROCS"] = "1"
    for name, pin in plan["release"].items():
        require(sha((ROOT / name).read_bytes()) == pin, "Changed release material")
    sys.path.insert(0, str(ROOT / "src"))
    from rinexpress import archive as codec

    require(
        Path(codec.__file__).resolve() == (ROOT / "src/rinexpress/archive.py").resolve()
        and zlib.ZLIB_RUNTIME_VERSION == "1.3.1"
        and codec.core._stdlib
        and codec.core.zs.zstd_version == "1.5.7",
        "Changed software",
    )
    locations = {"FR": args.fr, "AU": args.au, "FX": args.fx}
    require(all(locations.values()), "Need all three prior original folders")
    records = []
    started = time.process_time_ns()
    for ordinal, (entry, receipt) in enumerate(ordered):
        if ordinal % 8 == 0:
            packer = CheckedPacker(codec, gzip128=True)
        try:
            raw = (locations[receipt["panel"]] / filename(entry)).read_bytes()
            Expected.from_row(entry).verify(raw)
            require(
                sha(codec._inflate(raw)) == entry["crx_sha256"],
                "Compact payload identity",
            )
            product = packer.pack(raw)
            restored = codec.decode(product.body) if product.packed else product.body
            receipt.update(
                trace=product.evidence,
                recipe=product.recipe,
                wire_sha256=sha(product.body),
                same_bytes=restored == raw,
                verified_sha256=sha(restored),
            )
        except (RuntimeError, ValueError, OSError) as exc:
            receipt.update(problem=type(exc).__name__)
        records.append(receipt)
    return {
        "aggregate_process_s": (time.process_time_ns() - started) / 1e9,
        "affinity": sorted(os.sched_getaffinity(0)),
        "records": records,
    }


def assess(data, ordered):
    require(data["affinity"] == [6] and data["aggregate_process_s"] > 0, "CPU budget")
    count = 0
    misses = 0
    failed = []
    prior = None
    for ordinal, ((_, expected), item) in enumerate(
        zip(ordered, data["records"], strict=True)
    ):
        if ordinal % 8 == 0:
            prior = None
        require(all(item[k] == v for k, v in expected.items()), "Assignment mismatch")
        if "problem" in item:
            failed.append((item["panel"], item["id"]))
            continue
        t = item["trace"]
        require(t["prior"] == prior and t["strategy"] == "hinted", "Previous state")
        prior = t["after"]
        count += int(t["attempted"])
        misses += int(t["rejected"])
        if (
            not item["same_bytes"]
            or item["source_sha256"] != item["verified_sha256"]
            or item["wire_sha256"] != item["expected_wire_sha256"]
            or item["recipe"] != item["expected_recipe"]
        ):
            failed.append((item["panel"], item["id"]))
    return {"attempted": count, "rejected": misses, "failures": failed}


def main(args):
    plan = verify()
    ordered = roster(plan)
    if args.check:
        data = read(DEST)
    else:
        require(not DEST.exists(), "Retain the first switch replay")
        data = replay(args, plan, ordered)
        archive(DEST, formatted(data))
    result = assess(data, roster(plan))
    print("Alternating prior writers", result)
    require(not result["failures"], "A switch changed the bytes")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    for key in ("--fr", "--au", "--fx"):
        p.add_argument(key, type=Path)
    main(p.parse_args())

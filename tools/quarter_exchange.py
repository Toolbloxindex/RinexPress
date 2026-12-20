"""Verify Windows bytes and regeneration for the 128 KiB opt-in branch."""

import argparse
import json
import sys
import time
from pathlib import Path

from fetch import ROOT, sha, write
from fixed_downloads import resource
from gzip128_probe import EARLIER, check_source, earlier
from quarter_fetch import CACHE, OUT, require

SCORES = ROOT / "cache/scores-quarter"
DEST = ROOT / "build/exchange-quarter"
CONTROL = ROOT / "build/exchange-quarter-controls"
FIELDS = ("id", "site", "group", "source_sha256", "crx_sha256")
ROUTES = ("legacy", "delivery", "text")


def development():
    rows = earlier()
    records = [
        json.loads(line)
        for line in (EARLIER / "measurements.jsonl").read_bytes().splitlines()
    ]
    chosen = {}
    for row, rec in zip(rows, records, strict=True):
        if row["group"] == "2026351":
            key = "exposed", row["site"]
            expected = "gzip-128k"
        elif row["legacy"] == "stored":
            key = "literal", row["id"]
            expected = "stored"
        else:
            key = "classic", row["group"]
            expected = "gzip-classic-32k"
        old = rec["methods"]
        chosen.setdefault(
            key,
            (
                row,
                {
                    "legacy": old["delivery"],
                    "text": old["text"],
                    "delivery": {"recipe": expected},
                },
            ),
        )
    require(
        len(chosen) == 19
        and sum(k == "exposed" for k, _ in chosen) == 8
        and sum(k == "literal" for k, _ in chosen) == 4,
        "Expected eight exposed, four literal and seven classic cases",
    )
    return list(chosen.values())


def choices(inputs, entries):
    by_id = {r["id"]: r for r in entries}
    require(
        sorted(by_id) == [r["id"] for r in inputs if "problem" not in r]
        and len(by_id) == len(entries),
        "Incomplete scores",
    )
    selected, novel = {}, {}
    for row in inputs:
        if "problem" in row:
            continue
        rec = by_id[row["id"]]
        values = row, rec["methods"]
        selected.setdefault((row["site"], row["group"]), values)
        if rec["methods"]["delivery"]["recipe"] == "gzip-128k":
            novel.setdefault((row["exposure"], row["group"]), values)
    output = list(selected.values())
    present = {row["id"] for row, _ in output}
    output.extend(pair for pair in novel.values() if pair[0]["id"] not in present)
    return output


def proof(row, methods):
    info = {k: row[k] for k in FIELDS}
    for key in ROUTES:
        info[key] = {k: methods[key][k] for k in ("recipe", "size", "sha256")}
    return info


def compare(row, prescribed, src, dest, restoring):
    from rinexpress import archive

    raw = check_source(src, row)
    records, packages = {}, {}
    for key in ROUTES:
        data = raw if key == "text" else src
        candidate = archive.encode(data, mode=129, gzip128=key == "delivery")
        entry = dest / f"{row['id']:04d}-{key}.rxp"
        if restoring:
            blob = entry.read_bytes()
            require(candidate == blob, "Regeneration")
        else:
            blob = candidate
            entry.write_bytes(blob)
        require(archive.decode(blob) == data, "Source reproduction")
        require(archive.decode(blob, payload_only=True) == raw, "Payload extraction")
        packages[key] = blob
        records[key] = {
            "recipe": archive.inspect(blob)["recipe"],
            "size": len(blob),
            "sha256": sha(blob),
        }
        require(
            all(
                records[key][k] == prescribed[key].get(k, records[key][k])
                for k in records[key]
            ),
            "Earlier or scored archive changed",
        )
    if records["delivery"]["recipe"] != "gzip-128k":
        require(packages["legacy"] == packages["delivery"], "Legacy precedence")
    else:
        require(records["legacy"]["recipe"] == "stored", "Matching writer displaced")
    return proof(row, records)


def run(args):
    sys.path.insert(0, str(ROOT / "src"))
    require(sys.platform == ("linux" if args.restore else "win32"), "Wrong host")
    if args.controls:
        cases, cache, dest = development(), args.prior_cache, CONTROL
    else:
        inputs = json.loads((OUT / "inputs.json").read_bytes())
        entries = [
            json.loads((SCORES / f"{r['id']:04d}.json").read_bytes())
            for r in inputs
            if "problem" not in r
        ]
        cases = choices(inputs, entries)
        cache, dest = CACHE, DEST
    dest.mkdir(exist_ok=True, parents=True)
    t, c = time.monotonic(), time.process_time()
    records = []
    for row, prescribed in cases:
        blob = resource(cache, row).read_bytes()
        records.append(compare(row, prescribed, blob, dest, args.restore))
        print("Verified", row["id"], row["site"], flush=True)
    if args.restore:
        first = json.loads((dest / "generate.json").read_bytes())
        require(first["records"] == records, "Cross-platform mismatch")
    result = {
        "platform": sys.platform,
        "restored": args.restore,
        "controls": args.controls,
        "records": records,
        "seconds": time.monotonic() - t,
        "cpu_s": time.process_time() - c,
    }
    write(dest / ("restore.json" if args.restore else "generate.json"), result)
    print(
        len(records),
        "triples",
        result["seconds"],
        "wall s",
        result["cpu_s"],
        "parent CPU s",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--prior-cache", type=Path, default=ROOT / "cache/relay")
    p.add_argument("--controls", action="store_true")
    p.add_argument("--restore", action="store_true")
    run(p.parse_args())

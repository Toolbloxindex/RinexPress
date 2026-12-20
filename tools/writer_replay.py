"""Materialize upgraded archives on the known 192 files, or verify another runtime's archives."""

from __future__ import annotations

import argparse
import collections
import csv
import gzip
import json
import statistics
import sys
import time
from pathlib import Path

from fetch import ROOT, sha, write

sys.path.insert(0, str(ROOT / "src"))
from rinexpress import archive as a

CROSS = ROOT / "build/writer-replay"


def require(ok, where):
    if not ok:
        raise ValueError(where)


def replay(args):
    t0 = time.perf_counter()
    c0 = time.process_time()
    index = json.loads((ROOT / "studies/replication/inputs.json").read_bytes())
    old = list(csv.DictReader((ROOT / "studies/replication/by_site.csv").open()))
    modes = list(csv.DictReader((ROOT / "studies/edges/secondary_by_site.csv").open()))
    projections = json.loads((ROOT / "studies/writers/projections.json").read_bytes())
    CROSS.mkdir(exist_ok=True, parents=True)
    records = []
    require(len(index) == 192 and len(projections) == 144, "study size")
    for r, m, f in zip(index, old, modes, strict=True):
        site = r["site"]
        i = r["id"]
        require(
            site == m["site"] == f["site"] and i == int(m["id"]) == int(f["id"]),
            "station pairing",
        )
        src = (args.cache / r["url"].rsplit("/", 1)[1]).read_bytes()
        raw = gzip.decompress(src)
        require(
            sha(src) == r["source_sha256"] and sha(raw) == r["crx_sha256"], "input hash"
        )
        p = CROSS / f"{i:03d}.rxp"
        if args.restore:
            blob = p.read_bytes()
        else:
            blob = a.encode(src)
            p.write_bytes(blob)
        require(
            a.decode(blob) == src and a.decode(blob, payload_only=True) == raw, site
        )
        rec = a._parse(blob)
        require(
            rec.kind >= 2 and len(blob) == int(f["bytes129"]) + len(rec.header),
            "size mismatch at " + site,
        )
        base = int(m["best_bytes"])
        if r["cohort"] == "BKG":
            require(
                projections[i]["site"] == site
                and projections[i]["estimate"] == int(f["bytes127"]) + len(rec.header),
                "projection",
            )
        records.append(
            {
                "id": i,
                "site": site,
                "service": r["cohort"],
                "original": len(src),
                "archive": len(blob),
                "best": base,
                "recipe": a.NAMES[rec.kind],
                "sha256": sha(blob),
            }
        )
        if len(records) % 12 == 0:
            print(
                len(records), "verified", round(time.perf_counter() - t0, 1), flush=True
            )
    output = {}
    for service in ("BKG", "GA"):
        subset = [x for x in records if x["service"] == service]
        p0, p1, p2 = (
            sum(x[k] for x in subset) for k in ("original", "archive", "best")
        )
        output[service] = {
            "n": len(subset),
            "original": p0,
            "archive": p1,
            "best": p2,
            "saving": 1 - p1 / p0,
            "vs_best": 1 - p1 / p2,
            "wins": sum(x["archive"] < x["best"] for x in subset),
            "median": statistics.median(1 - x["archive"] / x["best"] for x in subset),
            "recipes": collections.Counter(x["recipe"] for x in subset),
        }
    if args.restore:
        ref = json.loads((CROSS / "generate.json").read_bytes())
        require(ref["records"] == records and ref["summary"] == output, "cross-build")
    elapsed = time.perf_counter() - t0
    data = {
        "summary": output,
        "records": records,
        "platform": sys.platform,
        "seconds": elapsed,
        "parent_cpu_s": time.process_time() - c0,
    }
    write(CROSS / ("restore.json" if args.restore else "generate.json"), data)
    print(
        output,
        elapsed,
        "wall seconds",
        data["parent_cpu_s"],
        "CPU seconds excluding subprocesses",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache", type=Path, default=ROOT / "cache/replication")
    p.add_argument("--restore", action="store_true")
    replay(p.parse_args())

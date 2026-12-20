"""Post-hoc historical writer coverage on v0.3 files, leaving the decision intact."""

import argparse
import collections
import csv
import gzip
import json
import os
import statistics
import time
from pathlib import Path

from family_probe import writer
from header_probe import ROOT, a, sha, write

OUT = ROOT / "studies/writers"
SELECTED = {"SPT0", "VILL", "QUIN"}


def require(test):
    if not test:
        raise ValueError("Historical writer check failed")


def program(name):
    return ROOT / "build" / (name + (".exe" if os.name == "nt" else ""))


def calculate(cache):
    started = time.perf_counter()
    before = time.process_time()
    ver = ROOT / "studies/replication"
    rows = json.loads((ver / "inputs.json").read_bytes())
    table = list(csv.DictReader((ver / "by_site.csv").open()))
    results = []
    for r, m in zip(rows, table, strict=True):
        if r["cohort"] != "BKG":
            continue
        require(int(m["id"]) == r["id"] and m["site"] == r["site"])
        key = m["recipe"]
        size = int(m["delivery_bytes"])
        site = r["site"]
        rec = {
            "site": site,
            "id": r["id"],
            "published": r["published_bytes"],
            "best": int(m["best_bytes"]),
            "year": m["year"],
            "example": site in SELECTED,
        }
        if key == "stored":
            data = (cache / r["url"].split("/")[-1]).read_bytes()
            raw = gzip.decompress(data)
            require(sha(data) == r["source_sha256"] and sha(raw) == r["crx_sha256"])
            h = a._header(data)
            t = time.perf_counter()
            if h[9] == 3:
                key = "classic6"
                body = a._classic(raw, 6)
            elif h[4:8] == b"\0\x09\x6e\x88":
                key = "pgzip-default-1MiB"
                body = writer(raw, program("writers"), "pgzip", -1, 1 << 20)
            elif h[4:8] == bytes(4):
                key = "kp1204-default"
                body = writer(raw, program("writers20"), "gzip", -1, 1 << 20)
            else:
                raise ValueError("Unexpected signature")
            candidate = a._gzip(h, body, raw)
            wall = time.perf_counter() - t
            require(gzip.decompress(candidate) == raw)
            changed = candidate[:-1] + bytes([candidate[-1] ^ 1])
            require(changed != data)
            match = candidate == data
            rec.update(
                header=h.hex(),
                attempted=key,
                seconds=wall,
                candidate_sha256=sha(candidate),
                match=match,
                flipped_rejected=True,
            )
            if match:
                size = int(m["rxp_bytes"]) + len(h)
            else:
                key = "stored"
        rec.update(recipe=key, estimate=size, vs_best=1 - size / rec["best"])
        results.append(rec)
        if len(results) % 16 == 0:
            print("checked", len(results), flush=True)
    literal = [r for r in results if "attempted" in r]
    original = [r for r in literal if not r["example"]]
    require(len(results) == 144 and len(literal) == 68 and len(original) == 65)
    matches = sum(r["match"] for r in original)
    p, e, b = [sum(r[k] for r in results) for k in ("published", "estimate", "best")]
    wins = sum(r["vs_best"] > 0 for r in results)
    require(p == 545041700 and b == 272280349)
    summary = {
        "verified_unprobed": matches,
        "verified_all_68": sum(r["match"] for r in literal),
        "published": p,
        "estimate": e,
        "saving": 1 - e / p,
        "best": b,
        "vs_best": 1 - e / b,
        "median": statistics.median(r["vs_best"] for r in results),
        "wins": wins,
        "pass_development": (
            matches >= 60 and 1 - e / p >= 0.45 and wins >= 116 and e < b
        ),
        "by_year": {
            y: dict(collections.Counter(r["recipe"] for r in results if r["year"] == y))
            for y in sorted({r["year"] for r in results})
        },
        "seconds": time.perf_counter() - started,
        "parent_cpu_s": time.process_time() - before,
    }
    print(summary)
    OUT.mkdir(exist_ok=True, parents=True)
    write(OUT / "projections.json", results)
    write(OUT / "summary.json", summary)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache", type=Path, default=ROOT / "cache/replication")
    calculate(p.parse_args().cache)

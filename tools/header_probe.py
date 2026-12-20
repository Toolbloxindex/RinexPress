"""Explore one example of each new gzip signature. These are development files."""

from __future__ import annotations

import gzip
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from fetch import ROOT, sha, write

sys.path.insert(0, str(ROOT / "src"))
from rinexpress import archive as a


def sample(base, row):
    src = (base / row["url"].split("/")[-1]).read_bytes()
    assert sha(src) == row["source_sha256"]
    raw = gzip.decompress(src)
    assert sha(raw) == row["crx_sha256"]
    header = a._header(src)
    return raw, src[len(header) : -8], header


def candidate(fn, raw, target):
    t = time.monotonic()
    short = fn(raw[:262144])
    match = short[:1024] == target[:1024]
    full = fn(raw) if match else short
    n = 0
    while n + 32768 <= len(full) and full[n : n + 32768] == target[n : n + 32768]:
        n += 32768
    n += next(
        (
            i
            for i, (x, y) in enumerate(zip(full[n : n + 32768], target[n : n + 32768]))
            if x != y
        ),
        min(32768, len(full) - n, len(target) - n),
    )
    return {
        "first_difference": n,
        "probe_bytes": len(full),
        "full": match,
        "exact": target == full,
        "tail": full[-5:].hex(),
        "seconds": time.monotonic() - t,
    }


def go(path, l, raw):
    return subprocess.run(
        [str(path), str(l)],
        input=raw,
        stdout=subprocess.PIPE,
        timeout=60,
        check=True,
        env=dict(os.environ, GOMAXPROCS="1"),
    ).stdout[10:-8]


def main(cache):
    rows = json.loads((ROOT / "studies/replication/inputs.json").read_bytes())
    old = [
        json.loads(line)
        for line in (ROOT / "studies/replication/measurements.jsonl")
        .read_bytes()
        .splitlines()
    ]
    seen = set()
    out = []
    for r, receipt in zip(rows, old):
        if receipt["methods"]["delivery"]["recipe"] != "stored":
            continue
        raw, t, h = sample(cache, r)
        if h in seen:
            continue
        seen.add(h)
        print(r["site"], h.hex(), t[-5:].hex(), len(t))
        probes = {}

        def add(key, fn, probes=probes, raw=raw, t=t):
            probes[key] = candidate(fn, raw, t)
            if probes[key]["first_difference"] > 4:
                print(key, probes[key])

        add("classic6", lambda b: a._classic(b, 6))
        for l in [1, 2, 3, 4, 5, 6, 7, 8, 9]:
            add("zlib" + str(l), lambda b, l=l: a._deflate(b, l))
            add("go26-" + str(l), lambda b, l=l: go(a.HELPER, l, b))
            add("go27-" + str(l), lambda b, l=l: go(a.HELPER27, l, b))
        out.append(
            {
                "id": r["id"],
                "site": r["site"],
                "header": h.hex(),
                "tail": t[-5:].hex(),
                "size": len(t),
                "probes": probes,
            }
        )
        if len(seen) == 3:
            break
    assert len(out) == 3
    write(ROOT / "build/probes.json", out)


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "cache/replication")

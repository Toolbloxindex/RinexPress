"""Exchange actual mode-129 archives with the WebAssembly engine, without shipping observations."""

import argparse
import gzip
import json
import time

from edge_select import OUT, ROOT
from edge_test import inputs
from fetch import sha, write
from zero_dev import archive, require

BRIDGE = ROOT / "build/edges"
SOURCE = ROOT / "cache/edges"


def check(unpack):
    t = time.monotonic()
    cpu = time.process_time()
    BRIDGE.mkdir(parents=True, exist_ok=True)
    records = [
        json.loads(line)
        for line in (OUT / "measurements.jsonl").read_bytes().splitlines()
    ]
    stats = []
    for row, r in zip(
        (r for r in inputs() if "problem" not in r), records, strict=True
    ):
        site = row["site"]
        raw = gzip.decompress((SOURCE / row["url"].rsplit("/", 1)[1]).read_bytes())
        require(
            sha(raw) == row["crx_sha256"] and r["source_sha256"] == row["source_sha256"]
        )
        path = BRIDGE / (site + ".native.rxp")
        if unpack:
            native = path.read_bytes()
            wasm = (BRIDGE / (site + ".wasm.rxp")).read_bytes()
            require(archive.decode(wasm) == raw and archive.decode(native) == raw)
            stats.append(
                {
                    "site": site,
                    "category": row["category"],
                    "native": sha(native),
                    "wasm": sha(wasm),
                    "same": native == wasm,
                    "roundtrip": True,
                    "prior_match": sha(native) == r["archive_sha256_129"],
                }
            )
        else:
            native = archive.encode(raw, mode=129)
            require(archive.decode(native) == raw)
            path.write_bytes(native)
        if (r["id"] + 1) % 10 == 0:
            print(site, r["id"] + 1, round(time.monotonic() - t, 1), "s", flush=True)
    if unpack:
        n = len(stats)
        write(
            BRIDGE / "cross.json",
            {
                "tested": n,
                "same": sum(r["same"] for r in stats),
                "prior": sum(r["prior_match"] for r in stats),
                "observations": stats,
            },
        )
        print(
            n,
            "complete checks",
            sum(r["same"] for r in stats),
            "identical compressed representations",
        )
    print("Elapsed seconds", time.monotonic() - t, "CPU", time.process_time() - cpu)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--restore", action="store_true")
    check(p.parse_args().restore)

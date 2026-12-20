"""Evaluate a local historical writer variant on known transfer files."""

import argparse
import ctypes as C
import gzip
import json
import time
import zlib
from pathlib import Path

from fetch import ROOT, sha, write
from zero_dev import archive, require


def writer():
    lib = C.CDLL(str(archive.CLASSIC))
    fn = lib.rx_deflate
    fn.argtypes = [C.c_char_p, C.c_uint, C.c_char_p, C.c_uint, C.c_int]
    fn.restype = C.c_uint

    def raw_deflate(raw, level=6):
        dst = C.create_string_buffer(len(raw) + (len(raw) >> 8) + 1024)
        l = fn(raw, len(raw), dst, len(dst), level)
        if l == 0:
            raise ValueError("DEFLATE failed")
        return dst.raw[:l]

    return raw_deflate


def probe(args):
    build = writer()
    start = time.monotonic()
    t = time.process_time()
    rows = json.loads((ROOT / "studies/transfer/inputs.json").read_bytes())[96:128]
    if args.sample:
        rows = [*rows[:2], *rows[-8:]]
    checks = []
    for r in rows:
        src = (args.cache / r["url"].rsplit("/", 1)[1]).read_bytes()
        raw = gzip.decompress(src)
        hdr = archive._header(src)
        require(sha(src) == r["source_sha256"] and sha(raw) == r["crx_sha256"])
        x = build(raw)
        require(zlib.decompress(x, -15) == raw)
        trial = archive._gzip(hdr, x, raw)
        mismatch = None
        if trial != src:
            mismatch = next(
                i for i, (a, b) in enumerate(zip(trial, src)) if a != b
            ) - len(hdr)
        checks.append(
            {
                "site": r["site"],
                "match": trial == src,
                "delta": len(trial) - len(src),
                "first_difference": mismatch,
                "candidate_sha256": sha(trial),
            }
        )
        if args.sample:
            print(r["site"], len(src), len(trial) - len(src), mismatch, flush=True)
    stats = {
        "verified_streams": len(checks),
        "original_matches": sum(r["match"] for r in checks),
        "cpu_s": time.process_time() - t,
        "wall_s": time.monotonic() - start,
        "checks": checks,
    }
    write(args.output, stats)
    print(
        "Matched",
        stats["original_matches"],
        "of",
        len(rows),
        "after",
        stats["wall_s"],
        "s",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache", type=Path, default=ROOT / "cache/transfer")
    p.add_argument("--output", type=Path, default=ROOT / "build/probe.json")
    p.add_argument("--sample", action="store_true")
    probe(p.parse_args())

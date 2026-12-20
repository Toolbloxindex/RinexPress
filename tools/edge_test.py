"""Three fixed predictors, with identical byte recovery on every payload."""

from __future__ import annotations

import argparse
import gzip
import json
import time
from pathlib import Path

from edge_fetch import study
from edge_select import LIMIT, OUT, ROOT, classify
from fetch import sha, write
from zero_dev import core, require, trial

MODES = (127, 128, 129)
SOURCE = "e431f01f0907c7396f47ffc93bfe21bb5722eec9dbf2899d1ce37bef0c34288d"
MODELS = (
    "bytes",
    "archive_sha256_",
    "encode_cpu_",
    "decode_cpu_",
    "zero_calls_",
    "suffix_",
    "symbols_",
    "layout_",
)


def inputs():
    rows = json.loads((OUT / "inputs.json").read_bytes())
    for selected, r in zip(study().load_list(), rows, strict=True):
        require(all(r[k] == v for k, v in selected.items()))
    return rows


def check_digest(r, item, modes=MODES):
    require(item["source_sha256"] == r["source_sha256"] and r["id"] == item["id"])
    require(item["codec"] == SOURCE and item["exact"] == len(modes))
    for mode in modes:
        for field in MODELS:
            require(field + str(mode) in item)
        require(item["bytes" + str(mode)] > 88)
        require(len(item["archive_sha256_" + str(mode)]) == 64)


def observe(cache, saved, r, prefix=None, modes=MODES):
    p = saved / f"{r['id']:03d}.json"
    if p.exists():
        check_digest(r, json.loads(p.read_bytes()), modes)
        return
    src = (cache / r["url"].rsplit("/", 1)[1]).read_bytes()
    require(sha(src) == r["source_sha256"] and len(src) == r["published_bytes"])
    if prefix is not None:
        require(sha(src[:LIMIT]) == prefix["prefix_sha256"])
        detected = classify(src[:LIMIT])
        require(
            r["category"] == detected["category"]
            and all(prefix[k] == v for k, v in detected.items())
        )
    raw = gzip.decompress(src)
    require(sha(raw) == r["crx_sha256"] and len(raw) == r["crx_bytes"])
    result = trial(raw, r["id"], modes=modes)
    del result["gain"]
    entry = dict(
        id=r["id"],
        source_sha256=r["source_sha256"],
        codec=SOURCE,
        exact=len(modes),
        **result,
    )
    check_digest(r, entry, modes)
    write(p, entry)


def main(args):
    t = time.monotonic()
    cpu = time.process_time()
    require(sha((core.FILE / "codec.c").read_bytes()) == SOURCE)
    other = args.secondary
    if other:
        data = ROOT / "studies/replication"
        if not (data / "measurements.jsonl").exists():
            raise ValueError("Complete the locked delivery replication first")
        raw = json.loads((data / "inputs.json").read_bytes())
        require(len(raw) == 192)
        cases = [r for r in raw if "problem" not in r]
        modes = (127, 129)
        prefixes = {}
    else:
        cases = [r for r in inputs() if "problem" not in r]
        prefixes = {
            r["site"]: r for r in json.loads((OUT / "prefixes.json").read_bytes())
        }
        modes = MODES
    base = "replication" if other else "edges"
    cache = args.cache or ROOT / "cache" / base
    saved = ROOT / "cache" / ("scores-edges-" + base)
    saved.mkdir(exist_ok=True, parents=True)
    for i, r in enumerate(cases, 1):
        observe(cache, saved, r, None if other else prefixes[r["site"]], modes)
        if i % 5 == 0 or i == len(cases):
            print(
                i,
                "/",
                len(cases),
                "verified in",
                round(time.monotonic() - t, 1),
                "s",
                flush=True,
            )
    print(
        "Elapsed seconds",
        time.monotonic() - t,
        "CPU seconds",
        time.process_time() - cpu,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache", type=Path)
    p.add_argument(
        "--secondary",
        action="store_true",
        help="After unsealing the v0.3 replication only",
    )
    main(p.parse_args())

"""Regenerate held-out archives on one platform and restore the actual files on the other."""

from __future__ import annotations

import argparse
import gzip
import json
import sys
import time

from fetch import ROOT, sha, write

sys.path.insert(0, str(ROOT / "src"))
from rinexpress import archive


def check(ok):
    if not ok:
        raise ValueError("Cross-implementation disagreement")


def subset(study):
    if study == "replication":
        return [q for q in range(192) if q % 8 in (0, 5)]
    if study == "history":
        return [*range(0, 160, 4), *range(160, 232, 6), *range(232, 292, 5)]
    if study == "west":
        return [0, 24, 36, 48, 72, 143]
    raise ValueError(study)


def main(args):
    folder = ROOT / "build" / ("exchange-" + args.study)
    folder.mkdir(exist_ok=True, parents=True)
    truth = ROOT / "studies" / args.study
    inputs = json.loads((truth / "inputs.json").read_bytes())
    rows = [
        json.loads(line)
        for line in (truth / "measurements.jsonl").read_bytes().splitlines()
    ]
    index = {r["id"]: r for r in rows}
    checks = []
    t0 = time.monotonic()
    t1 = time.process_time()
    for i in subset(args.study):
        f = inputs[i]
        check(f["id"] == i and "problem" not in f)
        src = (ROOT / "cache" / args.study / f["url"].rsplit("/", 1)[1]).read_bytes()
        raw = gzip.decompress(src)
        check(
            sha(src) == f["source_sha256"] == index[i]["input_sha256"]
            and sha(raw) == f["crx_sha256"]
        )
        m = index[i]["methods"]
        cross = {
            "id": i,
            "site": f["site"],
            "source_sha256": sha(src),
            "crx_sha256": sha(raw),
        }
        for name, value in [("delivery", src), ("rxp", raw)]:
            p = folder / f"{i:03d}-{name}.rxp"
            if args.restore:
                blob = p.read_bytes()
            else:
                blob = archive.encode(value)
                p.write_bytes(blob)
            check(sha(blob) == m[name]["rxp_sha256"] and len(blob) == m[name]["size"])
            check(
                archive.decode(blob) == value
                and archive.decode(blob, payload_only=True) == raw
            )
            cross[name + "_sha256"] = sha(blob)
            cross[name + "_bytes"] = len(blob)
        checks.append(cross)
        if len(checks) % 4 == 0:
            print(
                len(checks),
                "verified",
                round(time.monotonic() - t0, 2),
                "seconds",
                flush=True,
            )
    info = {
        "records": checks,
        "platform": sys.platform,
        "restored_only": args.restore,
        "seconds": time.monotonic() - t0,
        "cpu_s": time.process_time() - t1,
    }
    write(folder / ("restore.json" if args.restore else "generate.json"), info)
    print(
        len(checks), "verified pairs", "elapsed", info["seconds"], "cpu", info["cpu_s"]
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--study", choices=("replication", "west", "history"), default="replication"
    )
    p.add_argument("--restore", action="store_true")
    main(p.parse_args())

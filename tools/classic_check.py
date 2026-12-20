"""Restore each archive produced by classic_check.cjs with the Windows or Linux library."""

import argparse
import json
import time
from pathlib import Path

from fetch import ROOT, sha, write
from zero_dev import archive, require

STAGE = ROOT / "build/classic"


def main(args):
    t = time.monotonic()
    c = time.process_time()
    web = json.loads((STAGE / "web.json").read_bytes())["rows"]
    prior = json.loads((ROOT / "studies/transfer/inputs.json").read_bytes())[96:128]
    report = []
    for r, e in zip(prior, web, strict=True):
        site = r["site"]
        require(site == e["site"] and e["verified"])
        src = (args.cache / r["url"].rsplit("/", 1)[1]).read_bytes()
        blob = (STAGE / (site + ".rxp")).read_bytes()
        require(sha(src) == r["source_sha256"] and sha(blob) == e["sha256"])
        require(archive.decode(blob) == src)
        require(sha(archive.decode(blob, payload_only=True)) == r["crx_sha256"])
        report.append(
            {
                "site": site,
                "archive_bytes": len(blob),
                "archive_sha256": sha(blob),
                "restored_sha256": sha(src),
                "exact": True,
            }
        )
        if len(report) % 4 == 0:
            print(
                len(report), "verified", round(time.monotonic() - t, 1), "s", flush=True
            )
    stats = {
        "records": report,
        "cpu_s": time.process_time() - c,
        "wall_s": time.monotonic() - t,
    }
    write(STAGE / "verify.json", stats)
    print("All restored, CPU", stats["cpu_s"], "wall", stats["wall_s"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache", type=Path, default=ROOT / "cache/transfer")
    main(p.parse_args())

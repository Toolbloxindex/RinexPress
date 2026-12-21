"""Reacquire only admitted originals from the locked list in a separate checkout.

The default mode prints a preflight only. To verify an existing complete
cache, use australia_fetch.py --offline. No historical receipt is modified.
"""

import argparse
import json

from australia_fetch import BLOCK, CACHE, LIMIT, OUT, audit, inspect, require, run
from fetch import sha, write
from fixed_downloads import Campaign, audit_log

SHA = "fd3e20fcdd0773e27e583d8330f2337f1b3f1a1439c1d3725d5b383c1b01adc3"


def accepted():
    data = (OUT / "inputs.json").read_bytes()
    require(sha(data) == SHA, "Different input list")
    rows = json.loads(data)
    audit(rows, json.loads((OUT / "acquisition.json").read_bytes()))
    keep = [r for r in rows if "problem" not in r]
    return [
        {
            "id": i,
            "original_id": r["id"],
            "url": r["url"],
            "source_sha256": r["source_sha256"],
        }
        for i, r in enumerate(keep)
    ]


def main(download):
    targets = accepted()
    print(
        len(targets),
        "pinned originals, no substitutions. Response budget",
        LIMIT,
        "bytes.",
    )
    if not download:
        print("Use --download in a clean checkout to retrieve these only.")
        return
    marker = CACHE / "replay-targets.json"
    if marker.is_file():
        require(json.loads(marker.read_bytes()) == targets, "Replay targets changed")
    else:
        require(not CACHE.exists(), "Use a clean checkout with no cache/australia")
        CACHE.mkdir(parents=True)
        write(marker, targets)
    report = Campaign(CACHE, targets, LIMIT, BLOCK, inspect).run()
    audit_log(targets, report, LIMIT, BLOCK)
    write(CACHE / "replay-receipts.json", report)
    for row, rec in zip(targets, report["requests"], strict=True):
        require(
            rec["attempts"][-1].get("source_sha256") == row["source_sha256"],
            "Unavailable or changed original " + str(row["original_id"]),
        )
    run(offline=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--download",
        action="store_true",
        help="Request admitted originals from the public archive",
    )
    main(p.parse_args().download)

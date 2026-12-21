"""Pin every Australian source identity and retain all failures and charges."""

import argparse
import json
from collections import Counter

from australia_pages import LIMIT as METADATA_LIMIT
from australia_pages import PRIOR
from australia_select import CACHE, OUT, require, selection
from fetch import ROOT, sha, write
from fixed_downloads import Campaign, audit_log, reviewed
from paired_fetch import prior_digests as before_brazil
from quarter_fetch import BLOCK, inspect

LIMIT = 526_000_000
SELECTION_SHA = "d8bcec6c913c8c0aa4391aed8db3d5f75ee8350fbd2cbe25c75beed699a339b5"
STAMPS_SHA = "e462234e9677302d05e2ba18ab3d6d0864cf4d4ef61aad5672d9c435406deede"
PAGES_SHA = "478115207cf1a5adfc60964d64a17dc0d7d123871d597252e6e145eae62cff5a"


def read(name, identity):
    data = (OUT / name).read_bytes()
    require(sha(data) == identity, "Pinned " + name + " changed")
    return json.loads(data)


def prior():
    old = before_brazil()
    other = json.loads((ROOT / "studies/paired/inputs.json").read_bytes())
    for key, seen in old.items():
        seen.update(
            r[key]
            for r in other
            if r["product"] == "observations" and "problem" not in r
        )
        require(len(seen) == 2318, "Old admissions")
    return old


def fixed():
    rows = read("selection.json", SELECTION_SHA)
    require(
        rows == selection(json.loads((OUT / "inventory.json").read_bytes())),
        "Selection mismatch",
    )
    stamps = read("stamps.json", STAMPS_SHA)
    for row, stamp in zip(rows, stamps, strict=True):
        require(
            row["id"] == stamp["id"] and row["url"] == stamp["url"], "Metadata mismatch"
        )
    return rows, stamps


def evaluate(rows, stamps):
    for row, stamp in zip(rows, stamps, strict=True):
        if "problem" not in row and row["published_bytes"] != stamp["listed_bytes"]:
            yield dict(row, problem="Changed listed size")
        else:
            yield row


def audit(rows, receipts):
    old = prior()
    schedule, stamps = fixed()
    charge = audit_log(schedule, receipts, LIMIT, BLOCK)
    pages = read("listings.json", PAGES_SHA)
    meta = sum(a["charged_bytes"] for p in pages["pages"] for a in p["attempts"])
    require(
        meta == pages["charged"] <= METADATA_LIMIT and pages["prior"] == PRIOR,
        "Metadata charge",
    )
    require(
        charge + meta <= 550_000_000 and PRIOR + meta + charge <= 1_500_000_000,
        "Cumulative charge",
    )
    for row, assigned, stamp, record in zip(
        rows, schedule, stamps, receipts["requests"], strict=True
    ):
        require({k: row[k] for k in assigned} == assigned, "Wrong assignment")
        last = record["attempts"][-1]
        if last["problem"] is not None:
            require(row == dict(assigned, problem=last["problem"]), "Wrong failure")
            continue
        info = row.get("rejected", row)
        require(
            info["source_sha256"] == last["source_sha256"]
            and info["published_bytes"] == last["observed_bytes"],
            "Acquisition identity",
        )
        repeat = any(info[k] in digests for k, digests in old.items())
        if repeat:
            require(
                row.get("problem") == "Repeated input digest", "Unexpected duplicate"
            )
        else:
            problem = (
                None
                if info["published_bytes"] == stamp["listed_bytes"]
                else "Changed listed size"
            )
            require(row.get("problem") == problem, "Changed admission")
            for key, seen in old.items():
                seen.add(info[key])
    return {
        "metadata_bytes": meta,
        "objects_bytes": charge,
        "additional_bytes": meta + charge,
        "cumulative_bytes": PRIOR + meta + charge,
    }


def run(offline):
    schedule, stamps = fixed()
    record = OUT / "acquisition.json"
    manifest = OUT / "inputs.json"
    if record.exists():
        receipts = json.loads(record.read_bytes())
    else:
        require(not offline and not manifest.exists(), "Missing acquisition")
        receipts = Campaign(CACHE, schedule, LIMIT, BLOCK, inspect).run()
        audit_log(schedule, receipts, LIMIT, BLOCK)
        write(record, receipts)
    rows = list(evaluate(reviewed(schedule, receipts, CACHE, inspect, prior()), stamps))
    costs = audit(rows, receipts)
    if manifest.exists():
        require(json.loads(manifest.read_bytes()) == rows, "Manifest changed")
    else:
        require(not offline, "Missing manifest")
        write(manifest, rows)
    print("Acquired", Counter(r["group"] for r in rows if "problem" not in r))
    print("Misses", Counter(r["problem"] for r in rows if "problem" in r))
    print("Charges", costs, "Inputs", sha(manifest.read_bytes()))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--offline", action="store_true")
    run(p.parse_args().offline)

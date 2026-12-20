"""Acquire only preassigned French quarter-hours and retain all failures."""

import argparse
import gzip
import io
import json
import zlib
from collections import Counter

import fetch
from fixed_downloads import Campaign, audit_log, reviewed
from quarter_select import OUT, require, selection

CACHE = fetch.ROOT / "cache/quarter"
LIMIT = 850_000_000
BLOCK = 3_500_001
SELECTION_SHA = "e022b369f73b3361ddf8498de08c3706d5842b3614d5fe97dcd5acc85d693a10"


def inspect(data):
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(data)) as file:
            require(len(file.read(48 * 1024**2 + 1)) <= 48 * 1024**2, "Inflation limit")
        return fetch.parse(data)
    except (zlib.error, gzip.BadGzipFile, EOFError) as err:
        raise ValueError("Invalid gzip") from err


def prior_digests():
    previous = [
        row
        for label in (
            "development",
            "transfer",
            "replication",
            "edges",
            "west",
            "history",
            "tracks",
            "relay",
        )
        for row in json.loads(
            (fetch.ROOT / "studies" / label / "inputs.json").read_bytes()
        )
    ]
    return {
        key: {r[key] for r in previous if key in r}
        for key in ("source_sha256", "crx_sha256")
    }


def assignments():
    data = (OUT / "selection.json").read_bytes()
    require(fetch.sha(data) == SELECTION_SHA, "Changed assignments")
    rows = json.loads(data)
    require(rows == selection(), "Wrong assignment rule")
    return rows


def audit(rows, receipts):
    old = prior_digests()
    fixed = assignments()
    total = audit_log(fixed, receipts, LIMIT, BLOCK)
    require([{k: r[k] for k in fixed[0]} for r in rows] == fixed, "Selection mismatch")
    for row, record in zip(rows, receipts["requests"], strict=True):
        last = record["attempts"][-1]
        if last["problem"] is not None:
            require(last["problem"] == row["problem"], "Changed failure")
            continue
        admission = row.get("rejected", row)
        require(
            admission["source_sha256"] == last["source_sha256"]
            and admission["published_bytes"] == last["observed_bytes"],
            "Source identity mismatch",
        )
        repeat = any(admission[k] in digests for k, digests in old.items())
        if "problem" in row:
            require(
                repeat and row["problem"] == "Repeated input digest", "Wrong rejection"
            )
        else:
            require(not repeat, "Reused input")
            for key, digests in old.items():
                digests.add(row[key])
    return total


def run(offline):
    fixed = assignments()
    record = OUT / "acquisition.json"
    manifest = OUT / "inputs.json"
    if record.exists():
        receipts = json.loads(record.read_bytes())
    else:
        require(not offline and not manifest.exists(), "Missing acquisition record")
        receipts = Campaign(CACHE, fixed, LIMIT, BLOCK, inspect).run()
        audit_log(fixed, receipts, LIMIT, BLOCK)
        fetch.write(record, receipts)
    prior = prior_digests()
    rows = list(reviewed(fixed, receipts, CACHE, inspect, prior))
    total = audit(rows, receipts)
    if manifest.exists():
        require(json.loads(manifest.read_bytes()) == rows, "Acquisition changed")
    else:
        require(not offline, "Missing input manifest")
        fetch.write(manifest, rows)
    print(
        "Distinct from earlier originals and payloads",
        {k: len(v) for k, v in prior.items()},
    )
    print(
        "Acquired",
        Counter((r["exposure"], r["group"]) for r in rows if "problem" not in r),
    )
    print("Misses", Counter(r["problem"] for r in rows if "problem" in r))
    print(
        "Charged", total, "bytes incl retries. Inputs", fetch.sha(manifest.read_bytes())
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--offline", action="store_true")
    run(p.parse_args().offline)

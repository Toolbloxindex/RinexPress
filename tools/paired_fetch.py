"""Verify the frozen Brazilian two-product assignment, including all misses."""

import argparse
import gzip
import io
import json
import re
import zlib
from collections import Counter

import fetch
from fixed_downloads import Campaign, audit_log, resource
from paired_select import OUT, assignments, require
from quarter_fetch import prior_digests as before_france

CACHE = fetch.ROOT / "cache/paired"
LIMIT = 1_050_000_000
BLOCK = 3_500_001
SELECTION_SHA = "2773571acb6ae9c65b1059f9c27090a80f0130e751f1fa4683444de340e86426"
PRODUCTS = {"observations", "navigation"}


def inspect(data):
    """Validate the gzip stream, document type, end marker and first data record."""
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(data)) as file:
            body = file.read(48 * 1024**2 + 1)
        require(len(body) <= 48 * 1024**2, "Inflation limit")
    except (zlib.error, gzip.BadGzipFile, EOFError) as err:
        raise ValueError("Invalid gzip") from err
    header, stop, text = body.partition(b"END OF HEADER")
    require(stop and len(header) < 128000, "Header boundaries")
    first = text.partition(b"\n")[2].lstrip()[:100]
    types = [
        line
        for line in header.splitlines()
        if line[60:].startswith(b"RINEX VERSION / TYPE")
    ]
    require(len(types) == 1, "RINEX type")
    field = types[0]
    version = field[:9].strip().decode("ascii")
    require(version.startswith("3."), "Expected RINEX 3")
    if b"CRINEX" in body[:160]:
        require(field[20:21] == b"O" and first.startswith(b">"), "Observation contents")
        return {"kind": "observations", **fetch.parse(data)}
    require(
        field[20:21] == b"N"
        and re.match(rb"[A-Z]\d{2}\s+\d{4}(?:\s+\d{1,2}){5}", first),
        "Navigation contents",
    )
    return {
        "kind": "navigation",
        "published_bytes": len(data),
        "nav_bytes": len(body),
        "source_sha256": fetch.sha(data),
        "nav_sha256": fetch.sha(body),
        "rinex": version,
    }


def prior_digests():
    old = before_france()
    earlier = json.loads((fetch.ROOT / "studies/quarter/inputs.json").read_bytes())
    for key, seen in old.items():
        seen.update(r[key] for r in earlier if key in r)
        require(len(seen) == 2109, "Old identity set changed")
    return old


def fixed():
    data = (OUT / "selection.json").read_bytes()
    require(fetch.sha(data) == SELECTION_SHA, "Assignment changed")
    rows = json.loads(data)
    require(rows == assignments(), "Rule mismatch")
    return rows


def review(row, info, old):
    require(info["kind"] in PRODUCTS, "Unknown type")
    if info["kind"] != row["product"]:
        return dict(row, problem="Wrong product", rejected=info)
    if row["product"] == "observations":
        repeat = any(info[k] in digests for k, digests in old.items())
        for key, digests in old.items():
            digests.add(info[key])
        if repeat:
            return dict(row, problem="Repeated input digest", rejected=info)
    return dict(row, **info)


def verify(row, data):
    require(
        len(data) == row["published_bytes"] and fetch.sha(data) == row["source_sha256"],
        "Source identity mismatch",
    )


def reviewed(rows, receipts):
    old = prior_digests()
    for row, record in zip(rows, receipts["requests"], strict=True):
        last = record["attempts"][-1]
        if last["problem"] is not None:
            yield dict(row, problem=last["problem"])
            continue
        data = resource(CACHE, row).read_bytes()
        verify(
            {
                "published_bytes": last["observed_bytes"],
                "source_sha256": last["source_sha256"],
            },
            data,
        )
        yield review(row, inspect(data), old)


def audit(rows, receipts):
    old = prior_digests()
    schedule = fixed()
    total = audit_log(schedule, receipts, LIMIT, BLOCK)
    for row, assigned, record in zip(rows, schedule, receipts["requests"], strict=True):
        last = record["attempts"][-1]
        if last["problem"] is not None:
            require(row == dict(assigned, problem=last["problem"]), "Incorrect failure")
            continue
        info = row.get("rejected", {k: v for k, v in row.items() if k not in assigned})
        require(
            info["published_bytes"] == last["observed_bytes"]
            and info["source_sha256"] == last["source_sha256"]
            and row == review(assigned, info, old),
            "Wrong identity or eligibility",
        )
    return total


def pairs(rows):
    require(len(rows) == 672, "Pair coverage")
    for pos, (obs, nav) in enumerate(zip(rows[::2], rows[1::2], strict=True)):
        require(
            obs["product"] == "observations"
            and nav["product"] == "navigation"
            and obs["pair"] == nav["pair"] == pos
            and all(obs[k] == nav[k] for k in ("site", "group", "slot")),
            "Wrong pair",
        )
        yield obs, nav


def run(offline):
    rows = fixed()
    record = OUT / "acquisition.json"
    manifest = OUT / "inputs.json"
    if record.exists():
        receipts = json.loads(record.read_bytes())
    else:
        require(not offline and not manifest.exists(), "Missing acquisition record")
        receipts = Campaign(CACHE, rows, LIMIT, BLOCK, inspect).run()
        audit_log(rows, receipts, LIMIT, BLOCK)
        fetch.write(record, receipts)
    entries = list(reviewed(rows, receipts))
    total = audit(entries, receipts)
    if manifest.exists():
        require(json.loads(manifest.read_bytes()) == entries, "Changed acquisition")
    else:
        require(not offline, "Missing manifest")
        fetch.write(manifest, entries)
    complete = Counter(
        o["site"]
        for o, n in pairs(entries)
        if "problem" not in o and "problem" not in n
    )
    print("Successful", Counter(r["product"] for r in entries if "problem" not in r))
    print(
        "Misses",
        Counter((r["product"], r["problem"]) for r in entries if "problem" in r),
    )
    print("Complete pairs", sum(complete.values()), complete)
    print(
        "Charged",
        total,
        "bytes including retries. Inputs",
        fetch.sha(manifest.read_bytes()),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--offline", action="store_true")
    run(p.parse_args().offline)

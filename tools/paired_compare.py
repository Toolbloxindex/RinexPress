"""Replay the frozen French software comparison on new paired products."""

import argparse
import gzip
import json
import multiprocessing as mp
import os
import tempfile
import time
from pathlib import Path

import quarter_compare
from compare import check, timed
from fetch import ROOT, sha, write
from fixed_downloads import resource
from paired_exchange import SCORES
from paired_fetch import CACHE, OUT, audit, verify

INPUT_SHA = "af225d3e2a021425ba3d40bef7d8c14be4bca937f5f5d8288b43987ade73733b"


def inputs():
    data = (OUT / "inputs.json").read_bytes()
    check(sha(data) == INPUT_SHA, "Changed registered inputs")
    rows = json.loads(data)
    audit(rows, json.loads((OUT / "acquisition.json").read_bytes()))
    return rows


def environment():
    record = quarter_compare.environment("paired")
    del record["fingerprint"]
    record["reference_study"] = record["study"]
    record["study"] = {
        name: sha((OUT / name).read_bytes()) for name in record["reference_study"]
    }
    record["artifacts"].update(
        {
            name: sha((ROOT / "tools" / name).read_bytes())
            for name in (
                "paired_compare.py",
                "paired_select.py",
                "paired_exchange.py",
                "paired_fetch.py",
            )
        }
    )
    record["fingerprint"] = sha(json.dumps(record, sort_keys=True).encode())
    return json.loads(json.dumps(record))


def navigation(rows):
    preserved = []
    with tempfile.TemporaryDirectory(prefix="paired-navigation-") as workdir:
        path = Path(workdir) / "copy"
        for row in rows:
            if row["product"] != "navigation" or "problem" in row:
                continue
            original = resource(CACHE, row).read_bytes()
            verify(row, original)
            path.write_bytes(original)
            restored = path.read_bytes()
            verify(row, restored)
            check(original == restored, "Navigation copy")
            plain = gzip.decompress(restored)
            check(
                len(plain) == row["nav_bytes"] and sha(plain) == row["nav_sha256"],
                "Navigation payload",
            )
            preserved.append(
                {
                    k: row[k]
                    for k in (
                        "id",
                        "pair",
                        "source_sha256",
                        "nav_sha256",
                        "published_bytes",
                        "nav_bytes",
                    )
                }
            )
    return preserved


def checkpoint(name, record, *, retain=False):
    target = SCORES / (name + ".json")
    if target.exists():
        previous = json.loads(target.read_bytes())
        if not retain:
            check(previous == record, "Changed " + name)
        return previous
    write(target, record)
    return record


def run(jobs):
    start = time.time()
    rows = inputs()
    env = environment()
    SCORES.mkdir(parents=True, exist_ok=True)
    check(not list(SCORES.glob("*.failure.json")), "Unresolved candidate failure")
    checkpoint("host", env)
    budget = checkpoint(
        "budget", {"jobs": jobs, "hours": 3, "start": start}, retain=True
    )
    check(budget["jobs"] == jobs and budget["hours"] == 3, "Budget changed")
    end = budget["start"] + 10800
    check(start < end, "Expired")
    copies, duration = timed(lambda: navigation(rows))
    old = checkpoint("navigation", {"records": copies, "work": duration}, retain=True)
    check(old["records"] == copies, "Navigation changed")
    queue = [
        (dict(r, exposure="fresh"), resource(CACHE, r))
        for r in rows
        if r["product"] == "observations" and "problem" not in r
    ]
    processors = sorted(os.sched_getaffinity(0))[::2]
    check(len(processors) >= jobs, "No available cores")
    stop = mp.Event()
    pool = [
        mp.Process(
            target=quarter_compare.worker,
            args=(j, processors[j], queue[j::jobs], SCORES, env, end, stop),
        )
        for j in range(min(jobs, len(queue)))
    ]
    for job in pool:
        job.start()
    for job in pool:
        job.join()
    check(
        all(job.exitcode == 0 for job in pool),
        "Keep all checkpoint receipts and failures",
    )
    check(
        all((SCORES / f"{r['id']:04d}.json").exists() for r, _ in queue),
        "Missing receipts",
    )
    check(time.time() <= end, "Over budget")
    print(
        f"{len(queue)} observations, {len(copies)} navigation copies. Invocation {time.time() - start:.3f} s"
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--jobs", type=int, choices=(1, 2), default=2)
    p.add_argument("--smoke", action="store_true")
    args = p.parse_args()
    if args.smoke:
        environment()
        quarter_compare.smoke(time.time())
    else:
        run(args.jobs)

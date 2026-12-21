"""Replay the unchanged three-route French timing on Australian observations."""

import argparse
import json
import multiprocessing as mp
import os
import time

import quarter_compare
from australia_exchange import SCORES
from australia_fetch import CACHE, OUT, audit
from compare import check
from fetch import ROOT, sha, write
from fixed_downloads import resource

INPUT_SHA = "fd3e20fcdd0773e27e583d8330f2337f1b3f1a1439c1d3725d5b383c1b01adc3"


def inputs():
    data = (OUT / "inputs.json").read_bytes()
    check(sha(data) == INPUT_SHA, "Changed registered inputs")
    rows = json.loads(data)
    audit(rows, json.loads((OUT / "acquisition.json").read_bytes()))
    return rows


def environment():
    record = quarter_compare.environment("australia")
    del record["fingerprint"]
    record["reference_study"] = record["study"]
    files = list(record["reference_study"]) + [
        "stamps.json",
        "inventory.json",
        "schedule.json",
        "excluded.json",
        "listings.json",
    ]
    record["study"] = {name: sha((OUT / name).read_bytes()) for name in files}
    record["artifacts"].update(
        {
            name: sha((ROOT / "tools" / name).read_bytes())
            for name in (
                "australia_compare.py",
                "australia_select.py",
                "australia_exchange.py",
                "australia_fetch.py",
                "australia_pages.py",
            )
        }
    )
    record["fingerprint"] = sha(json.dumps(record, sort_keys=True).encode())
    return json.loads(json.dumps(record))


def run(jobs):
    start = time.time()
    rows = inputs()
    env = environment()
    SCORES.mkdir(parents=True, exist_ok=True)
    check(not list(SCORES.glob("*.failure.json")), "Unresolved candidate failure")
    host = SCORES / "host.json"
    if not host.exists():
        write(host, env)
    check(json.loads(host.read_bytes()) == env, "Implementation changed")
    path = SCORES / "budget.json"
    if not path.exists():
        write(path, {"jobs": jobs, "hours": 3, "start": start})
    budget = json.loads(path.read_bytes())
    check(budget["jobs"] == jobs and budget["hours"] == 3, "Budget changed")
    end = budget["start"] + 10800
    check(start < end, "Expired")
    queue = [(r, resource(CACHE, r)) for r in rows if "problem" not in r]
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
    print(f"{len(queue)} observations. Invocation {time.time() - start:.3f} s")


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

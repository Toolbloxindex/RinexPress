"""Replay Australian batch and quarter clocks from archived measurements."""

import argparse
import csv
import io
import json
from pathlib import Path

from australia_exchange import DEST, SCORES, choices
from australia_fetch import OUT, audit, require
from australia_model import DRAWS, SEED, summarize, supplement
from fetch import ROOT, sha
from quarter_analysis import EXCHANGES, check_controls, cross, detail, formatted, load
from relay_model import EXTRA_BYTES
from window_model import EXTRA, LIMIT, RESERVE


def identity(host):
    data = {k: v for k, v in host.items() if k != "fingerprint"}
    require(
        host["mode"] == "australia"
        and sha(json.dumps(data, sort_keys=True).encode()) == host["fingerprint"],
        "Host identity",
    )
    previous = load(ROOT / "studies/quarter/host.json")
    require(
        host["reference_study"] == previous["study"]
        and all(
            host[k] == previous[k]
            for k in ("receiver", "legacy", "zstd", "zlib", "python")
        ),
        "Changed measurement software",
    )
    require(
        all(host["artifacts"][k] == v for k, v in previous["artifacts"].items()),
        "Implementation changed",
    )
    require(
        host["study"]
        == {
            k: sha((OUT / k).read_bytes())
            for k in [
                *previous["study"],
                "stamps.json",
                "inventory.json",
                "schedule.json",
                "excluded.json",
                "listings.json",
            ]
        },
        "Study changed",
    )
    plan = load(OUT / "plan.lock.json")
    require(plan["snapshot"] == load(OUT / "plan.json"), "Changed protocol")


def analyze(args):
    signed = OUT if args.check else SCORES
    folder = OUT / "cross" if args.check else DEST
    rows = load(OUT / "inputs.json")
    total = audit(rows, load(OUT / "acquisition.json"))
    host = load(signed / "host.json")
    identity(host)
    budget = load(signed / "budget.json")
    ids = [r["id"] for r in rows if "problem" not in r]
    if args.check:
        records = [
            json.loads(line)
            for line in (signed / "measurements.jsonl").read_bytes().splitlines()
        ]
    else:
        require(not list(signed.glob("*.failure.json")), "Unresolved candidate failure")
        records = [load(signed / f"{i:04d}.json") for i in ids]
    require([r["id"] for r in records] == ids, "Missing or duplicate score")
    entries = {r["id"]: r for r in records}
    require(
        budget["jobs"] in (1, 2)
        and budget["hours"] == 3
        and len({r["cpu"] for r in records}) <= budget["jobs"]
        and all(
            r["started"] >= budget["start"]
            and r["started"] + r["total_wall_s"] <= budget["start"] + 10800
            for r in records
        ),
        "Scoring budget",
    )
    stamps = load(OUT / "stamps.json")
    table = [
        supplement(detail(r, entries.get(r["id"]), host["fingerprint"]), stamp)
        for r, stamp in zip(rows, stamps, strict=True)
    ]
    checks = check_controls()
    physical = cross(folder, choices(rows, records))
    result = summarize(table)
    result.update(
        {
            "assumptions": {
                "kbps": 16.5,
                "sender_multiplier": 5,
                "reserve_s": RESERVE,
                "framing_bytes": EXTRA,
                "deadline_s": LIMIT,
                "installed": True,
                "batch_framing_bytes": EXTRA_BYTES,
                "draws": DRAWS,
                "seed": SEED,
            },
            "controls": checks,
            "physical": physical,
            "compatibility": sum(r["legacy_compatible"] for r in records),
            "older_receivers_reject": sum(
                bool(r.get("older_receiver_rejects")) for r in records
            ),
            "charges": total,
            "attempts": sum(r["attempt"] for r in records),
            "record_cpu_s": sum(r["total_cpu_s"] for r in records),
            "record_wall_s": sum(r["total_wall_s"] for r in records),
        }
    )
    text = io.StringIO(newline="")
    writer = csv.DictWriter(
        text, list(dict.fromkeys(k for row in table for k in row)), lineterminator="\n"
    )
    writer.writeheader()
    writer.writerows(table)
    files = {
        "host.json": formatted(host),
        "budget.json": formatted(budget),
        "measurements.jsonl": b"".join(
            (json.dumps(r, separators=(",", ":"), allow_nan=False) + "\n").encode()
            for r in records
        ),
        "by_quarter.csv": text.getvalue().encode(),
        "summary.json": formatted(result),
    }
    for name in EXCHANGES:
        files["cross/" + name + ".json"] = (folder / (name + ".json")).read_bytes()
    target = OUT if args.check else args.out
    for name, content in files.items():
        dest = target / name
        if args.check or dest.exists():
            require(dest.read_bytes() == content, "Result changed " + name)
        else:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(content)
    print(
        "Verified" if args.check else "Archived",
        len(records),
        "measurements and",
        physical["triples"],
        "physical triples,",
        result["decision"],
    )
    print("Backfill", result["backfill"])
    print("At source", result["clock_decision"], result["origin"])
    print("Object timestamp", result["delayed"]["0"]["routes"]["delivery"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    p.add_argument("--out", type=Path, default=OUT)
    analyze(p.parse_args())

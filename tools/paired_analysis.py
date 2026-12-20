"""Replay all product eligibility, pair deadlines and physical comparisons."""

import argparse
import csv
import io
import json
from pathlib import Path

from fetch import ROOT, sha
from paired_exchange import DEST, SCORES, choices
from paired_fetch import OUT, audit, pairs, require
from paired_model import SEED, combine, report
from quarter_analysis import (
    ENGINE,
    EXCHANGES,
    check_controls,
    detail,
    duration,
    formatted,
    load,
)
from quarter_exchange import proof
from quarter_model import DRAWS
from window_model import EXTRA, LIMIT, RESERVE


def identity(host):
    data = {k: v for k, v in host.items() if k != "fingerprint"}
    require(
        host["mode"] == "paired"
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
        host["study"] == {k: sha((OUT / k).read_bytes()) for k in previous["study"]},
        "Study changed",
    )
    plan = load(OUT / "plan.lock.json")
    require(plan["snapshot"] == load(OUT / "plan.json"), "Changed protocol")


def copies(receipt, rows):
    data = [r for r in rows if r["product"] == "navigation" and "problem" not in r]
    fields = (
        "id",
        "pair",
        "source_sha256",
        "nav_sha256",
        "published_bytes",
        "nav_bytes",
    )
    require(
        receipt["records"] == [{k: r[k] for k in fields} for r in data],
        "Navigation recovery",
    )
    if data:
        duration(receipt["work"])
    return {
        "files": len(data),
        "bytes": sum(r["published_bytes"] for r in data),
        "distinct_gzip": len({r["source_sha256"] for r in data}),
        "distinct_rinex": len({r["nav_sha256"] for r in data}),
        "verification": receipt["work"],
    }


def physical(folder, cases):
    expected = []
    for obs, nav, target in cases:
        row = proof(obs, target)
        row.update(
            nav_id=nav["id"],
            nav_source_sha256=nav["source_sha256"],
            nav_bytes=nav["published_bytes"],
        )
        expected.append(row)
    times = {}
    for name in EXCHANGES:
        receipt = load(folder / (name + ".json"))
        if name == "web":
            require(receipt["engine"] == ENGINE, "WebAssembly engine changed")
        else:
            require(
                receipt["restored"] == (name == "restore")
                and receipt["platform"] == ("linux" if name == "restore" else "win32"),
                "Host",
            )
        require(receipt["records"] == expected, "Cross-platform byte mismatch")
        times[name] = {k: receipt[k] for k in ("seconds", "cpu_s")}
        if cases:
            require(min(times[name].values()) > 0, "Invalid exchange duration")
    return {"pairs": [nav["pair"] for _, nav, _ in cases], "timings": times}


def analyze(args):
    signed = OUT if args.check else SCORES
    folder = OUT / "cross" if args.check else DEST
    rows = load(OUT / "inputs.json")
    charge = audit(rows, load(OUT / "acquisition.json"))
    host = load(signed / "host.json")
    identity(host)
    receipt = load(signed / "navigation.json")
    navigation = copies(receipt, rows)
    budget = load(signed / "budget.json")
    ids = [
        r["id"] for r in rows if r["product"] == "observations" and "problem" not in r
    ]
    if args.check:
        records = [
            json.loads(line)
            for line in (signed / "measurements.jsonl").read_bytes().splitlines()
        ]
    else:
        require(not list(signed.glob("*.failure.json")), "Preserve candidate failure")
        records = [load(signed / f"{i:04d}.json") for i in ids]
    require([r["id"] for r in records] == ids, "Missing scores")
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
    entries = {r["id"]: r for r in records}
    comparison = physical(folder, choices(rows, records))
    observations = []
    table = []
    for obs, nav in pairs(rows):
        point = detail(
            dict(obs, exposure="fresh"), entries.get(obs["id"]), host["fingerprint"]
        )
        observations.append(point)
        table.append(combine(point, nav))
    main = report(table, primary=True)
    reference = load(OUT / "ibge.json")
    combined = (
        load(ROOT / "studies/quarter/acquisition.json")["charged_bytes"]
        + reference["charged_bytes"]
        + charge
    )
    require(
        combined <= 1_500_000_000
        and reference["sha256"]
        == "cc2b943b1a7fb8fe127e6b4da7b908c28ce57a352cd169af22a465f7f854b39a",
        "Combined acquisition budget",
    )
    output = {
        "decision": main["decision"],
        "assumptions": {
            "kbps": 16.5,
            "sender_multiplier": 5,
            "reserve_s": RESERVE,
            "framing_bytes": EXTRA,
            "deadline_s": LIMIT,
            "installed": True,
            "draws": DRAWS,
            "seed": SEED,
            "navigation_unmodified": True,
        },
        "paired": main,
        "observations_only": report(observations, primary=False),
        "navigation": navigation,
        "controls": check_controls(),
        "physical": comparison,
        "compatibility": sum(r["legacy_compatible"] for r in records),
        "older_receivers_reject": sum(
            bool(r.get("older_receiver_rejects")) for r in records
        ),
        "charged_bytes": charge,
        "combined_bytes": combined,
        "attempts": sum(r["attempt"] for r in records),
        "record_cpu_s": sum(r["total_cpu_s"] for r in records),
        "record_wall_s": sum(r["total_wall_s"] for r in records),
    }
    text = io.StringIO(newline="")
    writer = csv.DictWriter(
        text, list(dict.fromkeys(k for row in table for k in row)), lineterminator="\n"
    )
    writer.writeheader()
    writer.writerows(table)
    files = {
        "host.json": formatted(host),
        "budget.json": formatted(budget),
        "navigation.json": formatted(receipt),
        "measurements.jsonl": b"".join(
            (json.dumps(r, separators=(",", ":"), allow_nan=False) + "\n").encode()
            for r in records
        ),
        "by_pair.csv": text.getvalue().encode(),
        "summary.json": formatted(output),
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
    print(output["decision"], main["checks"], main["primary"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    p.add_argument("--out", type=Path, default=OUT)
    analyze(p.parse_args())

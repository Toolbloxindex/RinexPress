"""Audit the measured Linux receiver and recompute constrained-link decisions."""

import argparse
import json
import math
import re
from collections import Counter
from pathlib import Path
from statistics import median

from fetch import ROOT, sha
from relay_fetch import audit
from relay_model import (
    DRAWS,
    EXTRA_BYTES,
    SEED,
    Receiver,
    aggregate,
    bootstrap,
    extrapolate,
    gate,
)
from relay_package import MEMBERS
from relay_select import OUT, SCHEDULE, require
from replication_analysis import render

METHODS = ("delivery", "text", "xz6", "zstd19", "srnx_zstd19")


def validate_stamp(record):
    require(
        all(math.isfinite(record[k]) and record[k] >= 0 for k in ("cpu_s", "wall_s"))
        and record["wall_s"] > 0,
        "Incomplete timing",
    )


def receiver_info(host, setup):
    receipt = host["receiver"]
    require(
        set(receipt["files"]) == set(MEMBERS)
        and receipt["bytes"] > 0
        and len(receipt["sha256"]) == 64,
        "Missing receiver details",
    )
    for name in MEMBERS:
        digest = receipt["files"][name]["sha256"]
        require(
            len(digest) == 64 and receipt["files"][name]["bytes"] > 0,
            "Invalid archive member",
        )
        if name in host["artifacts"]:
            require(
                host["artifacts"][name] == digest, "Receiver and measured codec differ"
            )
    require(
        setup["fingerprint"] == host["fingerprint"] and len(setup["samples"]) == 3,
        "Setup fingerprint",
    )
    for stage in setup["samples"]:
        validate_stamp(stage)
    return {
        timer: Receiver(
            receipt["bytes"], median(v[timer + "_s"] for v in setup["samples"])
        )
        for timer in ("cpu", "wall")
    }


def detail(inp, rec):
    keys = ("id", "site", "published_bytes", "crx_bytes", "source_sha256", "crx_sha256")
    require(
        all(inp[key] == rec[key] for key in keys)
        and inp["role"] == "main"
        and rec["attempt"] >= 1,
        "Input changed",
    )
    m = rec["methods"]
    require(m["delivery"]["payload_verified"], "Delivery extraction")
    validate_stamp(m["delivery"]["extract"])
    validate_stamp(rec["gunzip"])
    row = {
        k: inp[k]
        for k in (
            "id",
            "site",
            "group",
            "slot",
            "station",
            "receiver",
            "published_bytes",
            "crx_bytes",
        )
    }
    paired = m["srnx_zstd19"]["verified"]
    row.update(
        recipe=m["delivery"]["recipe"],
        attempt=rec["attempt"],
        reference_input=rec["reference_input"],
        corrected_reference=rec["corrected_reference"],
        paired=paired,
        total_cpu_s=rec["total_cpu_s"],
        total_wall_s=rec["total_wall_s"],
    )
    for clock in ("cpu_s", "wall_s"):
        row["gunzip_" + clock] = rec["gunzip"][clock]
        row["extract_" + clock] = m["delivery"]["extract"][clock]
    if row["recipe"] == "stored":
        require(
            m["delivery"]["size"] == inp["published_bytes"] + 88, "Literal accounting"
        )
    if paired:
        require(
            rec["reference_input"] in ("original", "converted")
            and m["srnx"]["verified"],
            "Incomplete SRNX comparison",
        )
        for stage in ("encoder", "decoder", "compare", "compare_restored"):
            require(m["srnx"][stage]["status"] == 0, "Failed comparison")
        tests = m["srnx_zstd19"]["sender_checks"]
        require(
            len(tests) == 3 and all(test["status"] == 0 for test in tests),
            "Failed sender validation",
        )
        validate_stamp(m["srnx"]["encode"])
        validate_stamp(m["srnx"]["decode"])
        if rec["reference_input"] == "converted":
            require(
                rec["reference_attempts"] and rec["conversion"]["satellite_lines"] > 0,
                "Missing conversion",
            )
            validate_stamp(rec["conversion_time"])
    for method in METHODS:
        score = m[method]
        valid = score["verified"]
        require(valid or method == "srnx_zstd19", "Missing verification")
        if valid:
            require(
                type(score["size"]) is int
                and score["size"] > 0
                and re.fullmatch(r"[a-f0-9]{64}", score["sha256"]),
                "Incomplete stream receipt",
            )
        row[method + "_bytes"] = score["size"] if valid else None
        for stage in ("encode", "verify", "decode"):
            if valid:
                validate_stamp(score[stage])
            for clock in ("cpu_s", "wall_s"):
                value = score[stage][clock] if valid else None
                if valid and stage == "encode" and method != "delivery":
                    value += rec["gunzip"][clock]
                if paired and method == "srnx_zstd19" and stage != "verify":
                    value += m["srnx"][stage][clock]
                    if stage == "encode" and rec["reference_input"] == "converted":
                        value += rec["conversion_time"][clock]
                row[method + "_" + stage + "_" + clock] = value
    return row


def decision_summary(rows, inventory, receivers, draws=DRAWS):
    receiver = receivers["cpu"]
    days = []
    for day in SCHEDULE:
        group = [r for r in rows if r["group"] == day]
        census = inventory[day]
        exact = aggregate(group)
        days.append(
            {
                "group": day,
                "inventory_bytes": census["volume"]["nominal"],
                "inventory_files": census["files"],
                "exact": exact.summary(receiver),
                "daily_projection": extrapolate(
                    exact, receiver, census["volume"], census["files"]
                ),
            }
        )
    toc = aggregate(rows).summary(receiver)
    interval = bootstrap(rows, receiver, draws)
    status, checks = gate(toc, days, interval)
    paired = [r for r in rows if r["paired"]]
    specialist = {}
    if paired:
        specialist = {
            key: aggregate(paired, key).summary(receiver)
            for key in ("srnx_zstd19", "text", "delivery")
        }
        specialist["size_wins"] = sum(
            r["delivery_bytes"] < r["srnx_zstd19_bytes"] for r in paired
        )
        specialist["text_wins"] = sum(
            r["text_bytes"] < r["srnx_zstd19_bytes"] for r in paired
        )
    return {
        "status": status,
        "gates": checks,
        "software_bytes": receiver.size,
        "setup_cpu_s": receiver.setup,
        "framing_per_file": EXTRA_BYTES,
        "exact": toc,
        "text": aggregate(rows, "text").summary(receiver),
        "other_text": {
            k: aggregate(rows, k).summary(receiver) for k in ("xz6", "zstd19")
        },
        "specialist_paired": specialist,
        "paired": len(paired),
        "unpaired": [r["id"] for r in rows if not r["paired"]],
        "adjusted_inputs": sum(r["reference_input"] == "converted" for r in paired),
        "loader_corrections": sum(r["corrected_reference"] for r in paired),
        "recipe_counts": dict(sorted(Counter(r["recipe"] for r in rows).items())),
        "no_larger_copy_bytes": sum(
            min(r["published_bytes"], r["delivery_bytes"]) for r in rows
        ),
        "retained_originals": sum(
            r["published_bytes"] <= r["delivery_bytes"] for r in rows
        ),
        "payload_extraction_cpu_s": sum(r["extract_cpu_s"] for r in rows),
        "exact_wall_time_sensitivity": aggregate(rows, timer="wall").summary(
            receivers["wall"]
        ),
        "days": days,
        "intervals": interval,
        "seed": SEED,
        "draws": draws,
        "inventory_bytes": {
            level: sum(r["volume"][level] for r in inventory.values())
            for level in ("lower", "nominal", "upper")
        },
        "inventory_files": sum(r["files"] for r in inventory.values()),
        "cpu_s": sum(r["total_cpu_s"] for r in rows),
        "record_wall_s": sum(r["total_wall_s"] for r in rows),
        "site_codes": len({r["site"] for r in rows}),
    }


def analyze(args):
    inputs = json.loads((OUT / "inputs.json").read_bytes())
    loop = audit(inputs)
    require(
        loop == json.loads((OUT / "loopback.json").read_bytes()),
        "Loopback records changed",
    )
    chosen = [r for r in inputs if r["role"] == "main"]
    require(
        len(chosen) == 512 and not any("problem" in r for r in chosen), "Missing input"
    )
    source = OUT if args.check else args.source
    host = json.loads((source / "host.json").read_bytes())
    setup = json.loads((source / "setup.json").read_bytes())
    require(
        host["mode"] == "relay"
        and sha(
            json.dumps(
                {k: v for k, v in host.items() if k != "fingerprint"}, sort_keys=True
            ).encode()
        )
        == host["fingerprint"],
        "Host changed",
    )
    require(
        host["study"]
        == {
            k: sha((OUT / k).read_bytes())
            for k in ("plan.json", "inventory.json", "selection.json", "inputs.json")
        },
        "Study changed",
    )
    receivers = receiver_info(host, setup)
    if (source / "measurements.jsonl").exists():
        entries = [
            json.loads(line)
            for line in (source / "measurements.jsonl").read_bytes().splitlines()
        ]
    else:
        require(not list(source.glob("*.failure.json")), "Unresolved candidate failure")
        entries = [
            json.loads((source / f"{r['id']:03d}.json").read_bytes()) for r in chosen
        ]
    require(
        all(r["fingerprint"] == host["fingerprint"] for r in entries),
        "Inconsistent receipts",
    )
    rows = [detail(r, x) for r, x in zip(chosen, entries, strict=True)]
    inv = json.loads((OUT / "inventory.json").read_bytes())
    result = decision_summary(rows, inv, receivers)
    files = render(rows, host, entries, result)
    files["setup.json"] = json.dumps(setup, indent=2, allow_nan=False) + "\n"
    if not args.check:
        args.out.mkdir(exist_ok=True, parents=True)
    for name, value in files.items():
        if args.check:
            require((OUT / name).read_bytes() == value.encode(), "Mismatch in " + name)
        else:
            (args.out / name).write_bytes(value.encode())
    print(result["status"], result["gates"])
    print("Exact", result["exact"]["byte_saving"], "CRX", result["text"]["byte_saving"])
    print(result["intervals"], result["paired"], "paired specialists")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, default=ROOT / "cache/scores-relay")
    p.add_argument("--out", type=Path, default=OUT)
    p.add_argument("--check", action="store_true")
    analyze(p.parse_args())

"""Preserve the three previously measured packets and rule out impossible trials."""

import argparse
import csv
import io
import json
from pathlib import Path

import flow_plan
from flow_plan import FIELDS, ROOT, archive, filename, formatted, read, require, sha

PLAN = "a9f7281a49584b0ee0fe328e9e6e623852541bd86b2ba0d758394842c504e7d4"
INPUTS = "eedc8b896923c3198e4a2b8a7de98cb8df59c9f2dbf2fa7eaaf0e84bf9035f4a"
OUT = ROOT / "studies/dispatch"
CACHE = ROOT / "cache/dispatch"
PANELS = ("FR", "AU", "FX")
ROUTES = ("direct", "release", "hinted", "plain3", "plain9")
FX = [a + b for a in (0, 24, 48, 72) for b in range(4)]
PINS = {
    "quarter/inputs.json": "bbedd7a0fac894850cda8d53931b4ae43ef6b2b3b8e50c3f0d118cd3e04ee827",
    "quarter/measurements.jsonl": "032e016244563a5d353fc968897474a7503e606b2934f9703bda85897fed3c27",
    "flow/by_file.csv": "f86dd11207b08b1b3ad89c883ed193a1a1636e6e54c497533b453060642bc613",
    "flow/by_transfer.csv": "3c3623002adf903ca9a44ccae32bbc880bff971e502f7fcde0b0bdc099db45bf",
}


def schedule():
    result = []
    for panel in PANELS:
        for rep in (1, 2):
            for route in ROUTES if rep == 1 else reversed(ROUTES):
                result.append(
                    {
                        "index": len(result),
                        "panel": panel,
                        "round": rep,
                        "mbps": 8,
                        "route": route,
                    }
                )
    return result


def checked(base, name):
    payload = (base / name).read_bytes()
    require(sha(payload) == PINS[name], "Prior input " + name)
    return payload


def panel(raw, records):
    result = []
    previous = {v["id"]: v for v in records}
    for i in FX:
        row = raw[i]
        r = previous[i]
        require(
            row["id"] == i
            and row["exposure"] == "fresh"
            and row["group"] == "2026352"
            and row["slot"] in ("0400", "0415", "0430", "0445")
            and all(
                row[k] == r[k]
                for k in ("source_sha256", "crx_sha256", "published_bytes")
            ),
            "FX assignment",
        )
        method = r["methods"]["delivery"]
        require(method["verified"] and method["recipe"] == "gzip-128k", "FX route")
        result.append(
            {
                "source": {k: row[k] for k in FIELDS},
                "receipt": {
                    "size": method["size"],
                    "verify_cpu_s": method["verify"]["cpu_s"],
                    "verify_wall_s": method["verify"]["wall_s"],
                    "recipient_cpu_s": method["decode"]["cpu_s"],
                },
            }
        )
    return result


def feasibility(name, rows, aux):
    direct = sum(row["published_bytes"] + 120 for row in rows)
    # 8 Mb/s gives exactly 1,000,000 bytes per second.
    threshold = 0.9 * direct / 1e6
    if name == "FX":
        total = sum(v["receipt"]["size"] + 120 for v in aux)
        sender = sum(v["receipt"]["verify_wall_s"] for v in aux)
        receiver = sum(v["receipt"]["recipient_cpu_s"] for v in aux)
    else:

        def table(file):
            body = checked(ROOT / "studies", "flow/" + file + ".csv")
            return [
                r
                for r in csv.DictReader(io.StringIO(body.decode()))
                if r["panel"] == name and r["route"] == "pipeline"
            ]

        batches = table("by_transfer")
        files = table("by_file")
        require(len(batches) == 5 and len(files) == 80, "Missing earlier observations")
        sizes = {int(v["wire_bytes"]) for v in batches}
        require(len(sizes) == 1, "Changed framed volume")
        total = sizes.pop()
        sender = min(
            sum(float(v["verify_s"]) for v in files if v["index"] == r["index"])
            for r in batches
        )
        receiver = min(float(r["receiver_cpu_s"]) for r in batches)
    return {
        "direct_wire_bytes": direct,
        "archived_wire_bytes": total,
        "target_s": threshold,
        "archived_wire_s": total / 1e6,
        "prior_verify_wall_s": sender,
        "prior_recipient_cpu_s": receiver,
        "possible": threshold > max(total / 1e6, sender, receiver),
    }


def material(aux):
    current = flow_plan.verify()
    fixed = {**current["panels"], "FX": [v["source"] for v in aux]}
    require(tuple(fixed) == PANELS, "Order")
    require([r["id"] for r in fixed["FX"]] == FX, "Changed last packet")
    hashes = set()
    for rows in fixed.values():
        require(len(rows) == 16, "Packet count")
        for r in rows:
            require(
                set(r) == set(FIELDS) and filename(r).startswith(r["site"]),
                "Source fields",
            )
            for key in ("source_sha256", "crx_sha256"):
                value = r[key]
                require(
                    len(value) == 64 and value not in hashes,
                    "Digest collision or duplicate",
                )
                hashes.add(value)
    return {
        "plan_sha256": PLAN,
        "candidate": current["candidate"],
        "release": current["release"],
        "previous": PINS,
        "panels": fixed,
        "fx": aux,
        "schedule": schedule(),
        "screen": {k: feasibility(k, v, aux) for k, v in fixed.items()},
    }


def verify():
    protocol = read(OUT / "plan.lock.json")
    require(
        protocol["sha256"] == PLAN
        and protocol["snapshot"] == read(OUT / "plan.json", PLAN),
        "Protocol",
    )
    data = read(OUT / "inputs.json", INPUTS)
    require(data == material(data["fx"]), "Changed assignments")
    return data


def main(args):
    if args.quarter:
        entries = json.loads(checked(args.quarter, "quarter/inputs.json"))
        measured = [
            json.loads(line)
            for line in checked(args.quarter, "quarter/measurements.jsonl").splitlines()
        ]
        projected = material(panel(entries, measured))
        if args.pin:
            archive(OUT / "inputs.json", formatted(projected))
        else:
            require(projected == verify(), "Projection differs")
    else:
        require(not args.pin, "Primary files required")
    data = read(OUT / "inputs.json") if args.pin else verify()
    for k, item in data["screen"].items():
        print(k, item)
    print("Pinned", sha((OUT / "inputs.json").read_bytes()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--quarter", type=Path, help="Path to previously measured studies folder"
    )
    parser.add_argument("--pin", action="store_true")
    main(parser.parse_args())

"""Receipt integrity checks and paired comparisons, requiring no native binaries."""

import json
import math
import re
from collections import Counter
from statistics import median

from fetch import sha
from replication_analysis import render
from rival_select import require
from rival_spec import CANDIDATES, DIRECT, best, complete, methods, stages, valid


def read_records(folder, mode, indices):
    host = json.loads((folder / "host.json").read_bytes())
    spec = {k: v for k, v in host.items() if k != "fingerprint"}
    require(
        host["mode"] == mode
        and sha(json.dumps(spec, sort_keys=True).encode()) == host["fingerprint"],
        "Host mismatch",
    )
    collection = folder / "measurements.jsonl"
    if collection.exists():
        records = [json.loads(line) for line in collection.read_bytes().splitlines()]
    else:
        require(not list(folder.glob("*.failure.json")), "Unresolved candidate failure")
        records = [
            json.loads((folder / f"{id_:03d}.json").read_bytes()) for id_ in indices
        ]
    require([r["index"] for r in records] == indices, "Record sequence changed")
    for record in records:
        require(
            record["fingerprint"] == host["fingerprint"] and record["attempt"] >= 1,
            "Configuration changed",
        )
        for key in ("total_wall_s", "total_cpu_s"):
            require(
                math.isfinite(record[key]) and record[key] > 0, "Invalid record time"
            )
    return host, records


def check_record(r, inp, *, deep, legacy):
    require(
        r["id"] == inp["id"]
        and r["site"] == inp["site"]
        and r["input_sha256"] == inp["source_sha256"]
        and r["crx_sha256"] == inp["crx_sha256"]
        and r["crx_bytes"] == inp["crx_bytes"]
        and r["published_bytes"] == inp["published_bytes"]
        and r["deep"] == deep,
        "Incorrect reference",
    )
    scores = r["methods"]
    candidates = [k for k in CANDIDATES if not (legacy and k == "delivery")]
    for name in candidates:
        m = scores[name]
        require(
            valid(m, name) and re.fullmatch(r"[a-f0-9]{64}", m["sha256"]),
            "Unverified candidate",
        )
        source = (
            inp["published_bytes"] if name.endswith("delivery") else inp["crx_bytes"]
        )
        if m["recipe"] == "stored":
            require(m["size"] == source + 88, "Literal accounting")
        if name.endswith("delivery"):
            require(
                m["payload_verified"]
                and m["extract"]["cpu_s"] >= 0
                and m["extract"]["wall_s"] > 0,
                "Unverified extraction",
            )
    if legacy:
        require(r["legacy_sha256"] == scores["rxp"]["sha256"], "Legacy mismatch")
    layer = "deep" if deep else "ppmd"
    require(
        set(scores).issubset(set(candidates) | set(methods(layer))),
        "Unexpected comparison",
    )
    require(r["paired"] == complete(r, layer), "Pairing mismatch")
    require(
        r["reference_input"] in ("original", "converted"), "Unknown reference input"
    )
    if r["reference_input"] == "converted":
        require(
            r["conversion"]["satellite_lines"] > 0
            and r["conversion_time"]["cpu_s"] >= 0,
            "Missing conversion",
        )
    for attempt in r["reference_attempts"]:
        require(
            not all(v["verified"] for v in attempt["methods"].values()),
            "Discarded valid SRNX result",
        )
    if r["corrected_reference"]:
        require(
            any(a["loader"] == "standard" for a in r["reference_attempts"]),
            "Unexplained correction",
        )
    for name, m in scores.items():
        if m.get("verified"):
            valid(m, name)
            if name.split("_")[0] in DIRECT and "_" in name:
                require(
                    scores[name.split("_")[0]]["verified"], "Unverified inner stream"
                )


def pair_stats(values):
    """Pairs of candidate bytes and verified comparison bytes."""
    if not values:
        return {"n": 0}
    left, right = zip(*values)
    gains = [(b - a) / b for a, b in values]
    return {
        "n": len(values),
        "bytes": sum(left),
        "reference": sum(right),
        "wins": sum(a < b for a, b in values),
        "ties": sum(a == b for a, b in values),
        "median": median(gains),
        "aggregate": (sum(right) - sum(left)) / sum(right),
        "worst": min(gains),
        "best": max(gains),
    }


def cost(records, choice):
    names = [choice(r) if callable(choice) else choice for r in records]
    if not records:
        return {"n": 0}
    out = {
        "n": len(records),
        "bytes": sum(
            r["published_bytes"] if name == "published" else r["methods"][name]["size"]
            for r, name in zip(records, names, strict=True)
        ),
    }
    for stage in ("encode", "decode"):
        for clock in ("cpu_s", "wall_s"):
            out[stage + "_" + clock] = sum(
                stages(r, name, stage, clock)
                for r, name in zip(records, names, strict=True)
            )
    if not callable(choice) and choice.endswith("delivery"):
        out["extract_cpu_s"] = sum(
            r["methods"][choice]["extract"]["cpu_s"] for r in records
        )
        out["extract_wall_s"] = sum(
            r["methods"][choice]["extract"]["wall_s"] for r in records
        )
        out["recipes"] = dict(
            sorted(Counter(r["methods"][choice]["recipe"] for r in records).items())
        )
    return out


def describe(records, layer, candidates):
    paired = [r for r in records if complete(r, layer)]
    minimum = [best(r, layer) for r in paired]
    profiles = {}
    for name in candidates:
        profiles[name] = {
            "vs_minimum": pair_stats(
                [
                    (r["methods"][name]["size"], m[1])
                    for r, m in zip(paired, minimum, strict=True)
                ]
            ),
            "vs_fixed": pair_stats(
                [
                    (r["methods"][name]["size"], r["methods"]["srnx_zstd19"]["size"])
                    for r in paired
                ]
            ),
            "vs_download": pair_stats(
                [(r["methods"][name]["size"], r["published_bytes"]) for r in records]
            ),
            "cost_all": cost(records, name),
            "cost_paired": cost(paired, name),
        }
    return {
        "selected": len(records),
        "paired": len(paired),
        "incomplete": [r["index"] for r in records if not complete(r, layer)],
        "winners": dict(sorted(Counter(tag for tag, _ in minimum).items())),
        "fixed_srnx_zstd19": cost(paired, "srnx_zstd19"),
        "minimum": cost(paired, lambda r: best(r, layer)[0]),
        "raw_comparator_input": sum(r["reference_input"] == "original" for r in paired),
        "loader_corrections": sum(r["corrected_reference"] for r in paired),
        "profiles": profiles,
    }


def detail(r, inp, candidates):
    row = {
        k: inp[k]
        for k in (
            "id",
            "site",
            "cohort",
            "group",
            "receiver",
            "published_bytes",
            "crx_bytes",
        )
    }
    row.update(
        index=r["index"],
        deep=r["deep"],
        paired=r["paired"],
        reference_input=r["reference_input"],
        corrected=r["corrected_reference"],
        attempt=r["attempt"],
        total_cpu_s=r["total_cpu_s"],
        total_wall_s=r["total_wall_s"],
    )
    for layer in ("prior", "orders", "ppmd", "deep"):
        winner, m = (None, None)
        if (layer != "deep" or r["deep"]) and complete(r, layer):
            winner, m = best(r, layer)
        row[layer + "_method"] = winner
        row[layer + "_bytes"] = m
    for name in (*candidates, "srnx_zstd19", "srnx", "scan", "all", "ppmd8"):
        available = r["methods"].get(name, {}).get("verified")
        row[name + "_bytes"] = r["methods"][name]["size"] if available else None
        for stage in ("encode", "decode"):
            row[name + "_" + stage + "_cpu_s"] = (
                stages(r, name, stage) if available else None
            )
        if name.endswith("delivery"):
            row[name + "_recipe"] = r["methods"][name]["recipe"]
            row[name + "_extract_cpu_s"] = r["methods"][name]["extract"]["cpu_s"]
    return row


def emit(target, rows, host, entries, result, check):
    files = render(rows, host, entries, result)
    if not check:
        target.mkdir(exist_ok=True, parents=True)
    for name, value in files.items():
        file = target / name
        if check:
            require(file.read_bytes() == value.encode(), "Mismatch in " + name)
        else:
            file.write_bytes(value.encode())
    print("Verified" if check else "Recorded", len(rows), "receipts.", result["status"])

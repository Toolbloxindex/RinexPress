"""Reconcile legacy hashes, controls, stronger comparisons and physical exchanges."""

import argparse
import csv
import json
from pathlib import Path
from statistics import median

from fetch import ROOT, sha, write

FOLDER = ROOT / "studies/orders"
WEST = ROOT / "studies/west"
TARGETS = {"SPAB", "TALV", "SMDV"}
EXTRA = ("xz9e", "zstd22", "brotli11")


def require(ok, label):
    if not ok:
        raise ValueError(label)


def decision(targets, controls):
    require(set(targets) == TARGETS and len(controls) == 141, "Incomplete panel")
    return {
        "payload": all(v["payload_saving"] >= 0.50 for v in targets.values()),
        "delivery": all(v["delivery_saving"] >= 0.40 for v in targets.values()),
        "controls": max(controls) <= 0,
    }


def summarize(folder):
    native = json.loads((folder / "native.json").read_bytes())
    with (WEST / "by_site.csv").open(newline="", encoding="utf-8") as f:
        table = list(csv.DictReader(f))
    require(
        len(table) == 144 and len({r["site"] for r in table}) == 144, "Missing sites"
    )
    refs = (WEST / "measurements.jsonl").read_bytes()
    inputs = json.loads((WEST / "inputs.json").read_bytes())
    require(
        native["environment"]["reference"] == sha(refs)
        and native["environment"]["station_panel"]
        == sha((WEST / "inputs.json").read_bytes()),
        "Baseline changed",
    )
    targets, controls, cpu_ratios = {}, [], []
    crossover = []
    total = {"old": 0, "new": 0, "minimum": 0}
    for r, rec, blob in zip(table, native["records"], refs.splitlines(), strict=True):
        fixed = json.loads(blob)
        inp = inputs[fixed["id"]]
        m = rec["methods"]
        require(
            r["site"] == rec["site"] == fixed["site"]
            and int(r["id"]) == rec["id"] == fixed["id"]
            and rec["source_sha256"] == fixed["input_sha256"] == inp["source_sha256"]
            and rec["crx_sha256"] == inp["crx_sha256"]
            and m["old"]["sha256"] == fixed["methods"]["rxp"]["rxp_sha256"]
            and m["old"]["bytes"] == int(r["rxp_bytes"])
            and all(
                method["verified"] and method["bytes"] > 0 for method in m.values()
            ),
            "Missing proof",
        )
        a = m["old"]["bytes"]
        b = m["new"]["bytes"]
        minimum = int(r["best_bytes"])
        original = int(r["published_bytes"])
        baseline = {
            k: v["size"]
            for k, v in fixed["methods"].items()
            if k not in ("delivery", "rxp") and v["verified"]
        }
        baseline["published"] = inp["published_bytes"]
        require(
            fixed["paired"]
            and original == baseline["published"]
            and minimum == min(baseline.values()) == baseline[r["best_method"]],
            "Baseline minimum differs",
        )
        times = {
            k: sum(m[k][stage]["cpu_s"] for stage in ("encode", "decode"))
            for k in ("old", "new")
        }
        cpu_ratios.append(times["new"] / times["old"] if times["old"] else None)
        if r["site"] in TARGETS:
            dl = m["delivery"]["bytes"]
            rivals = {k: m[k]["bytes"] for k in EXTRA} | {r["best_method"]: minimum}
            minimum = min(rivals.values())
            targets[r["site"]] = {
                "original": original,
                "old": a,
                "new": b,
                "delivery": dl,
                "recipe": m["delivery"]["recipe"],
                "strongest": min(rivals, key=rivals.get),
                "minimum": minimum,
                "payload_saving": 1 - b / a,
                "delivery_saving": 1 - dl / original,
                "payload_vs_minimum": 1 - b / minimum,
                "delivery_vs_minimum": 1 - dl / minimum,
            }
            crossover.append(
                {
                    "id": rec["id"],
                    "site": r["site"],
                    "delivery": m["delivery"]["sha256"],
                    "new": m["new"]["sha256"],
                }
            )
        else:
            controls.append(b - a)
        total["old"] += a
        total["new"] += b
        total["minimum"] += minimum
    gates = decision(targets, controls)
    spent = {}
    for part in ("web", "restore"):
        evidence = json.loads((folder / (part + ".json")).read_bytes())
        require(evidence["records"] == crossover, "Exchange disagreement")
        spent[part] = {k: evidence[k] for k in ("cpu_s", "wall_s")}
    return {
        "version": "130",
        "status": "PROMISING" if all(gates.values()) else "STOP",
        "gates": gates,
        "targets": targets,
        "control_changes": [
            sum(d < 0 for d in controls),
            controls.count(0),
            sum(d > 0 for d in controls),
        ],
        "largest_control_change": max(controls),
        "total": total,
        "median_native_cpu_ratio": median(x for x in cpu_ratios if x is not None),
        "zero_baseline_cpu": cpu_ratios.count(None),
        "exchange": spent,
        "native_measurements": {
            k: sum(rec[k] for rec in native["records"]) for k in ("cpu_s", "wall_s")
        },
    }


def main(args):
    source = FOLDER if args.check else args.source
    result = summarize(source)
    if args.check:
        require(
            result == json.loads((FOLDER / "summary.json").read_bytes()),
            "Results differ",
        )
        print("Recomputed all pilot gates and verified all six archive exchanges.")
    else:
        args.out.mkdir(exist_ok=True, parents=True)
        for name in ("native.json", "restore.json", "web.json"):
            (args.out / name).write_bytes((source / name).read_bytes())
        write(args.out / "summary.json", result)
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    p.add_argument("--source", type=Path, default=ROOT / "build/order-pilot")
    p.add_argument("--out", type=Path, default=FOLDER)
    main(p.parse_args())

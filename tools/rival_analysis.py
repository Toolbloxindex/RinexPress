"""Reconcile each exploratory competitor layer on identical station-day panels."""

import argparse
import itertools
import json
from pathlib import Path

from fetch import ROOT, sha
from rival_select import OUT, manifests, require, select
from rival_spec import CANDIDATES, DIRECT, STACKS, best, complete, stages
from rival_stats import check_record, describe, detail, emit, pair_stats, read_records

REPEAT = (*DIRECT[:2], *(tag + "_" + method for tag in DIRECT[:2] for method in STACKS))


def decision(panel, deep, repeat_ok):
    tests = {}
    for name, d, denominator, minimum in (
        ("general", panel, 96, 92),
        ("deep", deep, 24, 23),
    ):
        require(d["selected"] == denominator, "Panel size")
        if d["paired"] < minimum:
            tests[name] = {"coverage": False}
            continue
        target = d["profiles"]["rxp"]["vs_minimum"]
        tests[name] = {
            "coverage": True,
            "volume": target["aggregate"] > 0,
            "median": target["median"] >= 0.05,
            "wins": 4 * target["wins"] >= 3 * denominator,
        }
    if not repeat_ok or any(not v["coverage"] for v in tests.values()):
        return "INCONCLUSIVE", tests
    return (
        "PROMISING" if all(all(v.values()) for v in tests.values()) else "STOP"
    ), tests


def previous(entries, panel, folder):
    refs = {}
    pins = {}
    for label, base in (("west", ROOT / "studies/west"), ("history", folder)):
        raw = (base / "measurements.jsonl").read_bytes()
        pins[label] = sha(raw)
        refs[label] = {r["id"]: r for r in map(json.loads, raw.splitlines())}
    result = []
    checks = hashes = 0
    for new, selected in zip(entries, panel, strict=True):
        old = refs[selected["study"]][selected["id"]]
        require(
            old["input_sha256"] == new["input_sha256"] and old["site"] == new["site"],
            "Earlier manifest changed",
        )
        if old["methods"]["rxp"]["rxp_sha256"] != new["methods"]["rxp"]["sha256"]:
            result.append({"index": new["index"], "difference": "rxp_sha256"})
        hashes += 1
        for tag in REPEAT:
            a = old["methods"].get(tag)
            b = new["methods"].get(tag)
            if not (a and b and a["verified"] and b["verified"]):
                continue
            checks += 1
            if a["size"] != b["size"]:
                result.append(
                    {
                        "index": new["index"],
                        "difference": tag,
                        "old": a["size"],
                        "new": b["size"],
                    }
                )
    return {
        "previous": pins,
        "text_hash_checks": hashes,
        "specialist_size_checks": checks,
        "differences": result,
    }


def shifts(records, layer):
    eligible = [r for r in records if complete(r, layer)]
    ladder = ["prior", "orders", "ppmd"] + (["deep"] if layer == "deep" else [])
    result = {}
    for a, b in itertools.pairwise(ladder):
        result[b] = pair_stats([(best(r, b)[1], best(r, a)[1]) for r in eligible])
    for key in ("scan", "all", "ppmd8"):
        result[key] = {
            "bytes": sum(r["methods"][key]["size"] for r in eligible),
            "encode_cpu_s": sum(stages(r, key, "encode") for r in eligible),
            "decode_cpu_s": sum(stages(r, key, "decode") for r in eligible),
        }
    result["all_vs_scan"] = pair_stats(
        [(r["methods"]["all"]["size"], r["methods"]["scan"]["size"]) for r in eligible]
    )
    return result


def summarize(records, layer):
    return describe(records, layer, CANDIDATES) | {"increments": shifts(records, layer)}


def analyze(args):
    panel = select()
    require(panel == json.loads((OUT / "selection.json").read_bytes()), "Wrong panel")
    host, entries = read_records(
        OUT if args.check else args.source, "rivals", [s["index"] for s in panel]
    )
    require(
        host["study"]
        == {
            "selection": sha((OUT / "selection.json").read_bytes()),
            "plan": sha((OUT / "plan.json").read_bytes()),
        },
        "Pinned metadata",
    )
    inputs = manifests()
    rows = []
    for spec, entry in zip(panel, entries, strict=True):
        inp = inputs[spec["study"]][spec["id"]]
        check_record(entry, inp, deep=spec["deep"], legacy=False)
        row = detail(entry, inp, CANDIDATES)
        row.update(study=spec["study"], stress=spec["stress"])
        rows.append(row)
    checks = previous(entries, panel, args.history_study)
    stress = entries[96:]
    main = entries[:96]
    deep = [r for r in main if r["deep"]]
    standard = summarize(main, "ppmd")
    extended = summarize(deep, "deep")
    services = {}
    for name in sorted({s["cohort"] for s in panel}):
        subset = [r for r in main if panel[r["index"]]["cohort"] == name]
        services[name] = summarize(subset, "ppmd")
    status, gates = decision(standard, extended, not checks["differences"])
    result = {
        "status": status,
        "gates": gates,
        "checks": checks,
        "general": standard,
        "deep": extended,
        "services": services,
        "stress": summarize(stress, "deep"),
        "prior_vs_legacy": describe(main, "prior", CANDIDATES),
        "prior_vs_orders": describe(main, "orders", CANDIDATES),
        "elapsed_cpu_s": sum(e["total_cpu_s"] for e in entries),
        "record_wall_s": sum(e["total_wall_s"] for e in entries),
    }
    emit(OUT if args.check else args.out, rows, host, entries, result, args.check)
    print(gates)
    for label in ("general", "deep", "stress"):
        d = result[label]
        print(label, d["paired"], d["profiles"]["rxp"]["vs_minimum"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, default=ROOT / "cache/scores-rivals")
    p.add_argument("--out", type=Path, default=OUT)
    p.add_argument("--history-study", type=Path, default=ROOT / "studies/history")
    p.add_argument("--check", action="store_true")
    analyze(p.parse_args())

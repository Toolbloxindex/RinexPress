"""Evaluate the frozen new-site gate without pooling previously seen stations."""

import argparse
import json
from collections import Counter
from pathlib import Path

from fetch import sha
from rival_stats import check_record, describe, detail, emit, pair_stats, read_records
from track_exchange import DEST, SCORES, expected
from track_fetch import audit
from track_select import OUT, require

CANDIDATES = ("rxp", "arc", "arc_delivery")


def decision(mixed, ordinary, legacy_ok=True, exchanges_ok=True):
    n = len(mixed)
    both = [r for r in mixed if r["paired"]]
    coverage = {
        "fresh_mixed": n >= 4,
        "distinct_dates": len({r["group"] for r in mixed}) >= 3,
        "fresh_ordinary": len(ordinary) >= 20,
        "paired": 10 * len(both) >= 9 * n,
    }
    gates = {
        "coverage": coverage,
        "legacy": legacy_ok,
        "exchange": exchanges_ok,
        "text": {},
        "delivery": {},
    }
    if not legacy_ok or not exchanges_ok:
        return "STOP", gates, False
    if not all(coverage.values()):
        return "INCONCLUSIVE", gates, None
    gates["text"] = {
        "halved": 4 * sum(2 * r["arc_bytes"] <= r["rxp_bytes"] for r in mixed) >= 3 * n,
        "no_mixed_growth": all(r["arc_bytes"] <= r["rxp_bytes"] for r in mixed),
        "below_minimum_total": sum(r["arc_bytes"] for r in both)
        < sum(r["ppmd_bytes"] for r in both),
        "wins": 4 * sum(r["arc_bytes"] < r["ppmd_bytes"] for r in both) >= 3 * n,
        "no_control_growth": all(r["arc_bytes"] <= r["rxp_bytes"] for r in ordinary),
    }
    gates["delivery"] = {
        "volume": 5 * sum(r["arc_delivery_bytes"] for r in mixed)
        <= 3 * sum(r["published_bytes"] for r in mixed),
        "below_minimum_total": sum(r["arc_delivery_bytes"] for r in both)
        < sum(r["ppmd_bytes"] for r in both),
    }
    passed = all(gates["text"].values())
    return (
        ("GO" if passed else "STOP"),
        gates,
        passed and all(gates["delivery"].values()),
    )


def summarize(entries):
    data = describe(entries, "ppmd", CANDIDATES)
    sizes = [
        (r["methods"]["arc"]["size"], r["methods"]["rxp"]["size"]) for r in entries
    ]
    data["change"] = pair_stats(sizes)
    data["halved"] = sum(2 * a <= b for a, b in sizes)
    data["grew"] = sum(a > b for a, b in sizes)
    return data


def influence(mixed):
    result = {}
    for key in ("site", "group", "receiver"):
        out = {}
        for value in sorted({r[key] for r in mixed}):
            subset = [r for r in mixed if r[key] != value and r["paired"]]
            out[value] = {
                name: pair_stats(
                    [(r[name + "_bytes"], r["ppmd_bytes"]) for r in subset]
                )
                for name in ("arc", "arc_delivery")
            }
        result[key] = out
    return result


def signatures(records):
    """Report only predeclared metadata and the physical exchange receipts."""
    reasons = {}
    for r in records:
        m = r["methods"]
        label = m["arc_delivery"]["recipe"]
        if label == "stored":
            comparison = m["arc"]["size"] >= r["published_bytes"]
            reasons[r["site"] + "-" + str(r["index"])] = {
                "text_already_at_least_download": comparison,
                "published_bytes": r["published_bytes"],
                "text_bytes": m["arc"]["size"],
                "delivery_bytes": m["arc_delivery"]["size"],
            }
    return reasons


def cross(folder, inputs, entries):
    expected_rows = expected(inputs, entries)
    receipts = {}
    for tag in ("generate", "restore", "web"):
        x = json.loads((folder / (tag + ".json")).read_bytes())
        require(
            x["records"] == expected_rows and x["cpu_s"] > 0 and x["seconds"] > 0,
            "Exchange result",
        )
        if tag == "generate":
            require(
                x.get("platform") == "win32" and not x["restored"],
                "Windows generation missing",
            )
        elif tag == "restore":
            require(
                x.get("platform") == "linux" and x["restored"],
                "Linux restoration missing",
            )
        else:
            require(len(x.get("engine", "")) == 64, "WASM engine missing")
        receipts[tag] = {k: x[k] for k in ("cpu_s", "seconds")}
    return {
        "pairs": len(expected_rows),
        "timings": receipts,
        "ids": [r["id"] for r in expected_rows],
    }


def analyze(args):
    inputs = json.loads((OUT / "inputs.json").read_bytes())
    audit(inputs)
    require(not any("problem" in row for row in inputs), "Incomplete downloads")
    host, entries = read_records(
        OUT if args.check else args.source, "tracks", [r["id"] for r in inputs]
    )
    for name in ("inputs", "selection", "plan"):
        require(
            host["study"][name + ".json"] == sha((OUT / (name + ".json")).read_bytes()),
            "Manifest pin",
        )
    rows = []
    for inp, r in zip(inputs, entries, strict=True):
        check_record(r, inp, deep=False, legacy=True)
        row = detail(r, inp, CANDIDATES)
        row.update(category=inp["category"], exposure=inp["exposure"])
        rows.append(row)
    exchange = cross(OUT / "cross" if args.check else args.cross, inputs, entries)
    fresh = [r for r in rows if r["exposure"] == "fresh"]
    mixed = [r for r in fresh if r["category"] == "mixed"]
    ordinary = [r for r in fresh if r["category"] == "ordinary"]
    status, checks, delivery = decision(mixed, ordinary)
    panels = {}
    for scope, klass in (
        ("fresh", "mixed"),
        ("fresh", "ordinary"),
        ("fresh", "other-low"),
        ("temporal", "mixed"),
        ("temporal", "ordinary"),
    ):
        subset = [
            entries[r["index"]]
            for r in rows
            if r["category"] == klass and r["exposure"] == scope
        ]
        panels[scope + "_" + klass] = summarize(subset)
    groups = {}
    for key in ("receiver", "cohort", "group"):
        groups[key] = {
            v: summarize([entries[r["index"]] for r in mixed if r[key] == v])
            for v in sorted({r[key] for r in mixed})
        }
    result = {
        "status": status,
        "gates": checks,
        "delivery_pass": delivery,
        "exchange": exchange,
        "fresh_mixed_receivers": dict(
            sorted(Counter(r["receiver"] for r in mixed).items())
        ),
        "panels": panels,
        "mixed_by_group": groups,
        "exploratory_omissions": influence(mixed),
        "literals": signatures(entries),
        "legacy_hashes": len(entries),
        "elapsed_cpu_s": sum(r["total_cpu_s"] for r in entries),
        "record_wall_s": sum(r["total_wall_s"] for r in entries),
    }
    target = OUT if args.check else args.out
    emit(target, rows, host, entries, result, args.check)
    if not args.check:
        (target / "cross").mkdir(exist_ok=True, parents=True)
        for tag in ("generate", "restore", "web"):
            name = tag + ".json"
            (target / "cross" / name).write_bytes((args.cross / name).read_bytes())
    print(checks, "delivery", delivery)
    for name, p in panels.items():
        print(name, p["change"], p["profiles"]["arc"]["vs_minimum"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, default=SCORES)
    p.add_argument("--cross", type=Path, default=DEST)
    p.add_argument("--out", type=Path, default=OUT)
    p.add_argument("--check", action="store_true")
    analyze(p.parse_args())

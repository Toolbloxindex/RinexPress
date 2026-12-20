"""Fixed 144-site decision and sensitivity checks for the European archive test."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from fetch import ROOT, sha
from replication_analysis import DRAWS, demand, detail, flatten, group_summary, render
from west_fetch import study
from west_select import OUT


def station(inp, entry):
    r = flatten(inp, entry)
    r["service"] = "IGN" if inp["cohort"].startswith("IGN-") else inp["cohort"]
    r["corrected"] = entry["corrected_reference"]
    if r["corrected"]:
        demand(
            "standard_final" in entry
            and not all(
                entry["standard_final"][k]["verified"] for k in ("srnx", "scan")
            )
            and r["paired"],
            "Unexpected correction",
        )
    if r["recipe"] == "stored":
        demand(r["delivery_bytes"] == r["published_bytes"] + 88, "Literal expansion")
    else:
        demand(
            r["recipe"]
            in ("gzip-classic-32k", "gzip-zlib", "gzip-go-1.26.12", "gzip-go-1.27.5"),
            "Undisclosed outer recipe",
        )
    return r


def report(rows, draws=DRAWS):
    demand(len(rows) == len({r["site"] for r in rows}), "Station overlap")
    services = {
        k: [r for r in rows if r["service"] == k] for k in ("NSGI", "IGN", "ERGNSS")
    }
    buckets = {
        "all": rows,
        "NSGI+IGN": [r for r in rows if r["service"] != "ERGNSS"],
        **services,
    }
    groups = {k: detail(v, draws=draws) for k, v in buckets.items()}
    all_rows = groups["all"]
    required = {"NSGI": 22, "IGN": 44, "ERGNSS": 68}
    coverage = (
        all(
            groups[k]["sites"] >= threshold
            and groups[k]["paired"] >= 0.90 * groups[k]["sites"]
            for k, threshold in required.items()
        )
        and sum(d["paired"] > 0 for d in all_rows["by_group"].values()) == 32
    )
    gates = {}
    if coverage:
        for name in ("NSGI+IGN", "ERGNSS"):
            d = groups[name]
            gates[name + "_volume"] = d["aggregate_delivery_gain"] >= 0.4
            gates[name + "_lower"] = d["ci95_aggregate_delivery"][0] > 0.3
            gates[name + "_matched"] = d["matched"] >= 0.8 * d["sites"]
        for name in services:
            gates[name + "_floor"] = groups[name]["aggregate_delivery_gain"] >= 0.25
            gates[name + "_beats_min"] = groups[name]["median_exact_vs_best"] > 0
        gates.update(
            {
                "median": all_rows["median_exact_vs_best"] >= 0.05,
                "lower": all_rows["ci95_median_exact"][0] > 0,
                "net_bytes": all_rows["aggregate_exact_vs_best"] > 0,
                "wins": all_rows["exact_wins"] >= 0.75 * all_rows["sites"],
                "positive_days": all_rows["positive_dates"] >= 23,
                "encoder_cost": all_rows["median_cpu_ratio"] <= 1,
                "encode_speed": all_rows["median_rxp_encode_MBps"] >= 5,
                "decode_speed": all_rows["median_rxp_decode_MBps"] >= 5,
            }
        )
    slices = {
        "standard_binary": [r for r in rows if not r["corrected"]],
        "direct_and_standard": [
            r for r in rows if r["direct_input"] and not r["corrected"]
        ],
        "daily": [r for r in rows if r["cohort"] not in ("IGN-hourly", "IGN-1Hz")],
    }
    return {
        "sufficient_coverage": coverage,
        "acceptance": gates,
        "decision": ("PASS" if all(gates.values()) else "STOP")
        if coverage
        else "INCONCLUSIVE",
        "groups": groups,
        "strata": {
            k: group_summary([r for r in rows if r["cohort"] == k])
            for k in sorted({r["cohort"] for r in rows})
        },
        "sensitivity": {k: group_summary(part) for k, part in slices.items()},
        "corrected": [r["site"] for r in rows if r["corrected"]],
    }


def main(a):
    loader = study()
    selected = loader.load_list()
    inputs = json.loads((OUT / "inputs.json").read_bytes())
    demand(
        [{k: r[k] for k in selected[0]} for r in inputs] == selected,
        "Changed station sample",
    )
    valid = [r for r in inputs if "problem" not in r]
    previous = json.loads((ROOT / "studies/transfer/inputs.json").read_bytes())
    previous += json.loads((ROOT / "studies/development/inputs.json").read_bytes())
    for previous_study in ("replication", "edges"):
        previous += json.loads(
            (ROOT / "studies" / previous_study / "inputs.json").read_bytes()
        )
    digest_set = {r["crx_sha256"] for r in valid}
    demand(
        len(digest_set) == len(valid)
        and not digest_set.intersection({r.get("crx_sha256") for r in previous}),
        "Duplicate or reused payload",
    )
    source = OUT if a.check else a.source
    if (source / "measurements.jsonl").exists():
        entries = [
            json.loads(line)
            for line in (source / "measurements.jsonl").read_bytes().splitlines()
        ]
    else:
        entries = [
            json.loads((source / f"{r['id']:03d}.json").read_bytes()) for r in valid
        ]
    host = json.loads((source / "host.json").read_bytes())
    fp = host["fingerprint"]
    spec = {k: v for k, v in host.items() if k != "fingerprint"}
    demand(
        sha(json.dumps(spec, sort_keys=True).encode()) == fp
        and host["mode"] == "west"
        and host["model"] == 129,
        "Unrecognized host record",
    )
    demand(all(r["fingerprint"] == fp for r in entries), "Mixed configurations")
    rows = [station(x, y) for x, y in zip(valid, entries, strict=True)]
    result = report(rows)
    files = render(rows, host, entries, result)
    if a.check:
        for name, value in files.items():
            demand(
                value.encode() == (OUT / name).read_bytes(),
                "Recomputed output differs: " + name,
            )
        print("Recomputed all gates, tables and group summaries exactly.")
        return
    a.out.mkdir(exist_ok=True, parents=True)
    for name, value in files.items():
        (a.out / name).write_bytes(value.encode())
    print("Sufficient coverage", result["sufficient_coverage"])
    for k, v in result["acceptance"].items():
        print(k, v)
    for k, d in result["groups"].items():
        print(
            k,
            d["sites"],
            "sites",
            d["paired"],
            "paired",
            d.get("aggregate_delivery_gain"),
            "gross saving",
            d.get("median_exact_vs_best"),
            "median vs best",
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, default=ROOT / "cache/scores-west")
    p.add_argument("--out", type=Path, default=OUT)
    p.add_argument("--check", action="store_true")
    main(p.parse_args())

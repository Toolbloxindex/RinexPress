"""Registered date-transfer and independent operator decisions for the v0.5 build."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from fetch import ROOT, sha
from history_fetch import study
from history_select import OUT
from replication_analysis import DRAWS, demand, detail, flatten, group_summary, render


def station(inp, entry):
    r = flatten(inp, entry)
    r["prior"] = inp["prior"]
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
            in (
                "gzip-classic-32k",
                "gzip-zlib",
                "gzip-go-1.26.12",
                "gzip-go-1.27.5",
                "gzip-parallel-1m",
                "gzip-kp-1.20.4",
            ),
            "Undisclosed outer recipe",
        )
    return r


TARGETS = {
    "BKG": (154, 40, 30),
    "GA": (68, 12, 9),
    "RBMC": (57, 12, 9),
}


def decision(d, minimum, dates, positive):
    coverage = (
        d["sites"] >= minimum
        and d["paired"] >= 0.90 * d["sites"]
        and sum(v["paired"] > 0 for v in d["by_group"].values()) == dates
    )
    if not coverage:
        return {
            "coverage": False,
            "payload": {},
            "delivery": {},
            "payload_pass": None,
            "delivery_pass": None,
        }
    payload = {
        "standalone": d["median_direct_gain"] >= 0.10,
        "strongest": d["median_gain"] >= 0.05,
        "lower": d["ci95_median_payload"][0] > 0,
        "aggregate": d["aggregate_payload_vs_best"] > 0,
        "wins": d["payload_wins"] >= 0.8 * d["sites"],
        "dates": sum(v.get("median_gain", 0) > 0 for v in d["by_group"].values())
        >= positive,
        "encode": d["median_rxp_encode_MBps"] >= 5,
        "decode": d["median_rxp_decode_MBps"] >= 5,
    }
    delivery = {
        "volume": d["aggregate_delivery_gain"] >= 0.45,
        "volume_lower": d["ci95_aggregate_delivery"][0] > 0.35,
        "recreated": d["matched"] >= 0.85 * d["sites"],
        "median": d["median_exact_vs_best"] >= 0.05,
        "lower": d["ci95_median_exact"][0] > 0,
        "aggregate": d["aggregate_exact_vs_best"] > 0,
        "wins": d["exact_wins"] >= 0.8 * d["sites"],
        "dates": d["positive_dates"] >= positive,
        "encoding_cost": d["median_cpu_ratio"] <= 1,
    }
    return {
        "coverage": True,
        "payload": payload,
        "delivery": delivery,
        "payload_pass": all(payload.values()),
        "delivery_pass": all(delivery.values()) and all(payload.values()),
    }


def report(rows, draws=DRAWS):
    demand(len(rows) == len({r["site"] for r in rows}), "Station overlap")
    groups = {}
    checks = {}
    for service, targets in TARGETS.items():
        subset = [r for r in rows if r["cohort"] == service]
        demand(
            service == "BKG" or all(r["prior"] == "new" for r in subset),
            "Fresh external sites required",
        )
        d = detail(subset, draws=draws)
        d["corrected"] = [r["site"] for r in subset if r["corrected"]]
        d["unmodified_only"] = group_summary([r for r in subset if not r["corrected"]])
        d["original_and_standard"] = group_summary(
            [r for r in subset if r["direct_input"] and not r["corrected"]]
        )
        d["prior_exposure"] = {
            k: group_summary([r for r in subset if r["prior"] == k])
            for k in ("new", "prefix", "full")
        }
        d["positive_payload_dates"] = sum(
            v.get("median_gain", 0) > 0 for v in d["by_group"].values()
        )
        d["worst_payload_site"] = min(
            (r for r in subset if r["paired"]), key=lambda r: r["gain"], default={}
        ).get("site")
        groups[service] = d
        checks[service] = decision(d, *targets)
    bkg = [r for r in rows if r["cohort"] == "BKG"]
    eras = {
        k: group_summary([r for r in bkg if lo <= int(r["year"]) <= hi])
        for k, lo, hi in [("2019-2022", 2019, 2022), ("2023-2026", 2023, 2026)]
    }
    return {
        "sufficient_coverage": all(d["coverage"] for d in checks.values()),
        "all_gates_met": all(d["delivery_pass"] is True for d in checks.values()),
        "all_payload_gates_met": all(
            d["payload_pass"] is True for d in checks.values()
        ),
        "acceptance": checks,
        "groups": groups,
        "BKG_era": eras,
        "draws": draws,
        "seed": 20261221,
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
    for previous_study in ("replication", "edges", "west"):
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
        and host["mode"] == "history"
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
        print(
            k,
            "delivery",
            v["delivery_pass"],
            "text",
            v["payload_pass"],
            "failed",
            [n for t in ("payload", "delivery") for n, ok in v[t].items() if not ok],
        )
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
    p.add_argument("--source", type=Path, default=ROOT / "cache/scores-history")
    p.add_argument("--out", type=Path, default=OUT)
    p.add_argument("--check", action="store_true")
    main(p.parse_args())

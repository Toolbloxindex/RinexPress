"""Post-trial byte audit and serial crossover. No additional transfers."""

import argparse
import json
from pathlib import Path
from types import SimpleNamespace

from native_pacing import load, require
from receiver_budget import quote, report
from receiver_trial import JOBS, OUT, analyze


def comparisons():
    result = analyze(OUT)
    require(result == load(OUT / "summary.json"), "Primary analysis changed")
    env = load(OUT / "environment.json")
    totals = {"cpu_s": 0.0, "nonwire_s": 0.0, "wire_s": 0.0}
    matched = {route: [] for route in sorted(set(JOBS))}
    for j, key in enumerate(JOBS):
        rec = load(OUT / f"r{j:02d}.json")
        time = rec["elapsed_s"] - rec["wire_s"]
        totals["cpu_s"] += rec["cpu_s"]
        totals["wire_s"] += rec["wire_s"]
        totals["nonwire_s"] += time
        if key != "direct":
            time += (
                env["prepare"]["wall_s"] + env["methods"][key]["selection"]["wall_s"]
            )
        matched[key].append(time)
    for phase in (
        env["prepare"],
        env["prebuild"],
        *[v["selection"] for v in env["methods"].values()],
    ):
        totals["cpu_s"] += phase["cpu_s"]
        totals["nonwire_s"] += phase["wall_s"]
    routes = {}
    for name in ("selected", "full"):
        software = result["software_bytes"][name]
        packet = env["wire"][name]["bytes"] - software - 104
        wire = env["wire"]["direct"]["bytes"]
        routes[name] = []
        for own, baseline in zip(matched[name], matched["direct"], strict=True):
            delta = own - baseline
            info = quote(wire, packet, software, 1, delta)
            require(
                info["combined_wire_bytes"] == env["wire"][name]["bytes"], "Framing"
            )
            info["with_prebuild_mbps"] = quote(
                wire, packet, software, 1, delta + env["prebuild"]["wall_s"]
            )["break_even_mbps"]
            routes[name].append(info)
    return {"timed_work": totals, "nonwire_s": matched, "estimates": routes}


def audit_packet(packet):
    env = load(OUT / "environment.json")
    found = {}
    for requested, method in [
        ("linux-subset", "selected"),
        ("linux-all", "full"),
        ("installed", None),
    ]:
        obj = report(
            SimpleNamespace(
                packet=packet,
                pin=env["receipt"]["indexSHA256"],
                receiver=requested,
                software_bytes=None,
                mbps=1,
                work_seconds=None,
            )
        )
        require(
            obj["direct_wire_bytes"] == env["wire"]["direct"]["bytes"]
            and obj["required_mask"] == env["methods"]["selected"]["mask"],
            "Advisory budget mismatch",
        )
        if method:
            require(
                obj["combined_wire_bytes"] == env["wire"][method]["bytes"],
                "Wire mismatch",
            )
        found[requested] = obj["packet_wire_bytes"]
        print(
            requested,
            obj["combined_wire_bytes"],
            "bytes at 1 Mb/s, extra work budget",
            obj["work_budget_s"],
            "s",
        )
    require(len(set(found.values())) == 1, "Unequal payload framing")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    p.add_argument("--packet", type=Path)
    args = p.parse_args()
    facts = comparisons()
    if args.packet:
        audit_packet(args.packet)
    dest = OUT / "sensitivity.json"
    if args.check or dest.exists():
        require(load(dest) == facts, "Sensitivity changed")
    else:
        dest.write_bytes((json.dumps(facts, indent=2, allow_nan=False) + "\n").encode())
    print(
        "Selected crossovers, Mb/s",
        [r["break_even_mbps"] for r in facts["estimates"]["selected"]],
    )

"""Audit eight-megabit sender measurements, raw identities and recipe transitions."""

import argparse
import itertools
import json
from collections import Counter
from pathlib import Path

import flow_plan
from dispatch_plan import (
    CACHE,
    INPUTS,
    OUT,
    PANELS,
    ROOT,
    ROUTES,
    archive,
    formatted,
    read,
    require,
    sha,
    verify,
)
from dispatch_wire import boundaries, deadline_ns
from flow_report import (
    NS,
    acceptable,
    ambient,
    audit_cpu,
    csv_rows,
    decision,
    packets,
    percentile,
)
from flow_wire import ACK, HEADER

WRITERS = {
    "gzip-go-1.26.12": (2, (0,)),
    "gzip-zlib": (3, (1, 6, 9)),
    "gzip-go-1.27.5": (4, (5,)),
    "gzip-classic-32k": (5, (6,)),
    "gzip-parallel-1m": (6, (5,)),
    "gzip-kp-1.20.4": (7, (5,)),
    "gzip-128k": (8, (6,)),
}
FALLBACK = "Restored bytes do not match the recorded source."


def gate(elapsed, sender, same_wire):
    hint = elapsed["hinted"]
    return {
        "sender": 5 * sender["hinted"] <= 4 * sender["release"],
        "release": 100 * hint <= 102 * elapsed["release"],
        "identical": same_wire,
        **{k: 10 * hint <= 9 * elapsed[k] for k in ("direct", "plain3", "plain9")},
    }


def verify_tests():
    times = {k: 170 for k in ROUTES}
    times.update(release=150, hinted=153)
    cpu = {"release": 100, "hinted": 80}
    require(all(gate(times, cpu, True).values()), "Boundary equality")
    for route in ("release", "direct", "plain3", "plain9"):
        altered = {**times, route: times[route] - 1}
        require(not gate(altered, cpu, True)[route], "Elapsed rejection")
    require(not gate(times, {**cpu, "hinted": 81}, True)["sender"], "CPU rejection")
    require(not gate(times, cpu, False)["identical"], "Identity rejection")
    require(
        acceptable(99, 100)
        and acceptable(115, 100)
        and not acceptable(98, 100)
        and not acceptable(116, 100),
        "Pacing thresholds",
    )
    require(
        list(boundaries(40000, 8)) == [(20000, 20_000_000), (40000, 40_036_000)],
        "New wire ceiling",
    )


def audit_strategies(run, files):
    route = run["case"]["route"]
    prior = None
    for v, entry in zip(files, run["sender"]["messages"], strict=True):
        candidate = entry["source"]["candidate"] or {}
        packet = entry["source"]["packet"]
        evidence = candidate.get("writer")
        v.update(
            wire_sha256=packet["body_sha256"],
            frame_sha256=packet["header_sha256"],
            feedback_sha256=packet["ack_sha256"],
        )
        if route in ("release", "direct"):
            require(evidence is None, "Control route changed")
            continue
        t = evidence
        require(t and t["strategy"] == route and t["prior"] == prior, "Writer state")
        choice = t["selection"]
        require(
            choice
            in (
                "hint",
                "cold",
                "size",
                "unknown",
                "writer_unavailable",
                "invalid_source",
                "fallback",
            ),
            "Writer selection",
        )
        require(
            t["zstd"] == {"hinted": 7, "plain3": 3, "plain9": 9}[route]
            and type(t["attempted"]) is bool
            and type(t["rejected"]) is bool,
            "Dispatch parameters",
        )
        attempted = t["attempted"]
        rejected = t["rejected"]
        require(not attempted or prior is not None, "Hint without prior success")
        if rejected:
            require(
                attempted
                and choice != "hint"
                and t["reason"].startswith(FALLBACK)
                and t["rejected_bytes"] == t["predicted_size"],
                "Unexplained fallback",
            )
        else:
            require(
                t["reason"] is None
                and t["rejected_bytes"] is None
                and attempted == (choice == "hint"),
                "Attempt state",
            )
        if choice == "fallback":
            require(rejected, "Fallback without failed hint")
        if choice == "hint":
            require(
                prior == t["after"] and t["predicted_size"] == candidate["bytes"], "Hit"
            )
        if choice == "cold":
            require(prior is None, "Cold state")
        if choice == "size":
            require(
                t["predicted_size"] >= v["source_bytes"] and not v["packed"],
                "Size rejection",
            )
        if candidate["recipe"] == "stored":
            require(
                not v["packed"] and t["mode"] is None and t["after"] == prior,
                "Unknown source retained",
            )
        else:
            number, levels = WRITERS[candidate["recipe"]]
            require(
                t["after"][0] == number
                and t["after"][1] in levels
                and t["mode"] == (129 if route == "hinted" else 255),
                "Proven recipe and payload",
            )
        v.update(
            selection=choice,
            attempted=attempted,
            rejected=rejected,
            mode=t["mode"],
            zstd=t["zstd"],
            predicted_bytes=t["predicted_size"],
            prior_kind=prior[0] if prior else None,
            proven_kind=t["after"][0] if t["after"] else None,
        )
        prior = t["after"]


def audit_run(run, rows, cores):
    case = run["case"]
    if "problem" in run:
        return {
            **case,
            "problem": run["problem"],
            "integrity": run["integrity"],
            "valid": False,
        }, []
    sender = run["sender"]
    receiver = run["receiver"]
    begin = sender["start_ns"]
    end = sender["end_ns"]
    require(
        begin < end
        and begin <= receiver["start_ns"] < receiver["end_ns"]
        and receiver["ok"],
        "Run timing",
    )
    require(
        run["equality"] == [x["source_sha256"] for x in rows],
        "Independent byte comparisons",
    )
    require(
        run["before"]["clock_ns"] <= begin
        and run["after"]["clock_ns"] >= max(end, receiver["end_ns"]),
        "Counter timing",
    )
    sender_cpu = audit_cpu(sender)
    receiver_cpu = audit_cpu(receiver)
    placement = all(
        e["cpu"]["affinity"] == [k]
        for e, k in zip((sender, receiver), cores, strict=True)
    )
    files = []
    lags = []
    scheduled = active = 0
    sent = begin
    replies = sender["replies"]
    completions = []
    indexed = zip(rows, sender["messages"], receiver["records"], replies, strict=True)
    for i, (expected, record, rec, reply) in enumerate(indexed):
        source = record["source"]
        wire = record["wire"]
        packet = packets(source, rec, reply, expected, case["route"], i)
        duration = wire["deadline_ns"]
        target = wire["start_ns"] + duration
        require(
            duration == deadline_ns(packet["paced_bytes"], case["mbps"]),
            "Pacing allocation",
        )
        require(
            begin <= source["start_ns"] < source["end_ns"] <= wire["start_ns"]
            and wire["start_ns"] >= sent,
            "Sender order",
        )
        require(
            source["read_ns"] > 0 and min(source["cpu_ns"], rec["cpu_ns"]) > 0,
            "Stage costs",
        )
        require(
            target
            <= rec["arrived_ns"]
            <= rec["start_ns"]
            <= rec["decoded_ns"]
            <= rec["ack_start_ns"]
            <= reply["arrival_ns"]
            <= end,
            "Delivery order",
        )
        require(
            rec["ack_start_ns"] <= rec["ack_end_ns"] <= receiver["end_ns"]
            and rec["arrived_ns"] >= receiver["start_ns"],
            "Feedback order",
        )
        require(target <= wire["end_ns"] <= end, "Pacing completion")
        if i:
            wait_for = (
                replies[i - 1]["arrival_ns"]
                if case["route"] == "serial"
                else sender["messages"][i - 1]["wire"]["start_ns"]
            )
            require(
                source["start_ns"] >= wait_for,
                "Too many prepared objects or serial overlap",
            )
            require(
                rec["start_ns"] >= receiver["records"][i - 1]["ack_end_ns"]
                and reply["arrival_ns"] >= replies[i - 1]["arrival_ns"],
                "Recovery order",
            )
        if i >= 2:
            require(
                wire["start_ns"] >= replies[i - 2]["arrival_ns"],
                "Too many frames in flight",
            )
        prior = 0
        steps = boundaries(packet["paced_bytes"] - ACK.size, case["mbps"])
        for (_, limit), delay in zip(steps, wire["completion_lag_ns"], strict=True):
            require(
                isinstance(delay, int) and delay >= 0 and limit + delay >= prior,
                "Impossible pacing",
            )
            lags.append(delay)
            prior = limit + delay
        require(wire["start_ns"] + prior == wire["end_ns"], "Truncated wire timing")
        active += prior
        scheduled += duration
        sent = wire["end_ns"]
        candidate = source["candidate"] or {}
        files.append(
            {
                **case,
                "ordinal": i,
                "id": expected["id"],
                "site": expected.get("site", "simulated"),
                "source_bytes": expected["published_bytes"],
                "candidate_bytes": candidate.get("bytes"),
                "candidate_sha256": candidate.get("sha256"),
                "recipe": candidate.get("recipe"),
                "packed": packet["packed"],
                "body_bytes": packet["body_bytes"],
                "wire_bytes": packet["paced_bytes"],
                "prepare_s": (source["end_ns"] - source["start_ns"]) / NS,
                "sender_cpu_s": source["cpu_ns"] / NS,
                "receiver_cpu_s": rec["cpu_ns"] / NS,
                "encode_s": candidate.get("encode_ns", 0) / NS,
                "verify_s": candidate.get("verify_ns", 0) / NS,
                "wire_s": prior / NS,
                "scheduled_s": duration / NS,
                "target_ns": duration,
                "receiver_s": (rec["ack_start_ns"] - rec["start_ns"]) / NS,
                "readback_s": (rec["ack_start_ns"] - rec["decoded_ns"]) / NS,
                "latency_s": (reply["arrival_ns"] - source["start_ns"]) / NS,
                "completion_s": (reply["arrival_ns"] - begin) / NS,
            }
        )
        completions.append(reply["arrival_ns"])
    require(completions[-1] <= end, "Incomplete feedback")
    total_bytes = sum(r["wire_bytes"] for r in files)
    original = sum(r["source_bytes"] for r in files)
    direct_bytes = original + len(files) * (HEADER.size + ACK.size)
    ideal = max(sender_cpu, receiver_cpu, scheduled)
    service = max(sender_cpu, receiver_cpu)
    serial_lower = sum(
        r["sender_cpu_s"] + r["scheduled_s"] + r["receiver_cpu_s"] for r in files
    )
    current_prefix = 0
    wire_free = 0
    completed = []
    # Conditional ideal serial service per stage. Include the waiting and feedback limits.
    for i, r in enumerate(files):
        service_end = current_prefix + r["sender_cpu_s"]
        current_prefix = max(service_end, wire_free, completed[i - 2] if i >= 2 else 0)
        wire_free = current_prefix + r["scheduled_s"]
        arrival = max(wire_free, completed[i - 1] if i else 0) + r["receiver_cpu_s"]
        completed.append(arrival)
    elapsed = end - begin
    nominal_direct = deadline_ns(direct_bytes, case["mbps"])
    bare_direct = deadline_ns(original, case["mbps"])
    valid_pace = acceptable(active, scheduled)
    summary = {
        **case,
        "valid": valid_pace and placement,
        "integrity": False,
        "problem": None,
        "valid_pace": valid_pace,
        "valid_placement": placement,
        "files": len(files),
        "packed": sum(r["packed"] for r in files),
        "original_bytes": original,
        "direct_wire_bytes": direct_bytes,
        "body_bytes": sum(r["body_bytes"] for r in files),
        "wire_bytes": total_bytes,
        "wire_saving": 1 - total_bytes / direct_bytes,
        "elapsed_ns": elapsed,
        "elapsed_s": elapsed / NS,
        "sender_cpu_s": sender_cpu / NS,
        "receiver_cpu_s": receiver_cpu / NS,
        "cpu_ns": sender_cpu + receiver_cpu,
        "sender_load": sender_cpu / elapsed,
        "receiver_load": receiver_cpu / elapsed,
        "wire_occupancy": active / elapsed,
        "wire_s": active / NS,
        "scheduled_s": scheduled / NS,
        "pace": active / scheduled,
        "chunks": len(lags),
        "lag_p95_ms": percentile(lags) / 1e6,
        "lag_peak_ms": max(lags) / 1e6,
        "late_over_slot": sum(v > 20_000_000 for v in lags),
        "service_only_s": service / NS,
        "ideal_overlap_s": ideal / NS,
        "ideal_gain_vs_direct_wire": 1 - ideal / nominal_direct,
        "bare_direct_s": bare_direct / NS,
        "gain_vs_bare_direct": 1 - elapsed / bare_direct,
        "ideal_gain_vs_bare_direct": 1 - ideal / bare_direct,
        "ideal_10pct_max_mbps": 0.0
        if 10 * total_bytes > 9 * direct_bytes
        else 0.9 * direct_bytes * 8000 / service,
        "ideal_strict_max_mbps": 0.0
        if total_bytes >= direct_bytes
        else direct_bytes * 8000 / service,
        "per_file_service_sum_s": serial_lower,
        "bounded_ideal_s": max(ideal / NS, completed[-1]),
        "origin_mbps": 8 * original * 1000 / elapsed,
        "limiter": max(
            (sender_cpu, "sender"), (receiver_cpu, "receiver"), (scheduled, "wire")
        )[1],
    }
    return summary, files


def compare(records, files):
    require(len(records) == 5 and set(records) == set(ROUTES), "Route membership")
    if any(v.get("integrity") for v in records.values()):
        return {"decision": "STOP", "reason": "Incorrect bytes"}
    if not all(v["valid"] for v in records.values()):
        return {
            "decision": "INCONCLUSIVE",
            "reason": "Missing, unpaced or invalid placement",
        }
    elapsed = {k: v["elapsed_ns"] for k, v in records.items()}
    sender = {k: v["sender_cpu_ns"] for k, v in records.items()}
    receivers = {k: v["receiver_cpu_ns"] for k, v in records.items()}
    originals = {k: v["wire_bytes"] for k, v in records.items()}
    offers = {k: files[v["index"]] for k, v in records.items()}
    differences = []
    for a, b in zip(offers["hinted"], offers["release"], strict=True):
        require(a["id"] == b["id"], "File order")
        if not all(
            a[x] == b[x]
            for x in ("wire_sha256", "wire_bytes", "frame_sha256", "feedback_sha256")
        ):
            differences.append(a["id"])
    checks = gate(elapsed, sender, not differences)
    rival_stats = {}
    for route in ("release", "direct", "plain3", "plain9"):
        current = offers["hinted"]
        baseline = offers[route]
        require(
            all(a["id"] == b["id"] for a, b in zip(current, baseline, strict=True)),
            "Rival order",
        )
        rival_stats[route] = {
            "gain": 1 - elapsed["hinted"] / elapsed[route],
            "elapsed_saved_s": (elapsed[route] - elapsed["hinted"]) / NS,
            "sender_cpu_saved_s": (sender[route] - sender["hinted"]) / NS,
            "receiver_cpu_saved_s": (receivers[route] - receivers["hinted"]) / NS,
            "prefix_slower_ids": [
                a["id"]
                for a, b in zip(current, baseline, strict=True)
                if a["completion_s"] >= b["completion_s"]
            ],
            "file_latency_slower_ids": [
                a["id"]
                for a, b in zip(current, baseline, strict=True)
                if a["latency_s"] >= b["latency_s"]
            ],
        }
    return {
        "decision": "PROMISING" if all(checks.values()) else "STOP",
        "checks": checks,
        "different": differences,
        "vs": rival_stats,
        "wire_bytes": originals,
        "sender_fraction_saved": 1 - sender["hinted"] / sender["release"],
        "limiter": records["hinted"]["limiter"],
        "gain_vs_zero_cost_direct": records["hinted"]["gain_vs_bare_direct"],
    }


def summarize(plan, host, end, monitor, records):
    require(
        host["identity"] == INPUTS
        and host["parent_inputs"] == flow_plan.INPUTS
        and host["release"] == plan["release"],
        "Source material",
    )
    require(
        host["libc"][0] == "glibc"
        and host["zlib"] == "1.3.1"
        and host["zstd"] == "1.5.7",
        "Runtime",
    )
    require(host["go_max_procs"] == "1" and host["cores"] == [0, 2], "Two-core limit")
    require(host["limit_s"] == 3600 and end["records"] == len(records), "Budget")
    wall = end["mono_stop_ns"] - host["mono_start_ns"]
    require(wall > 0, "Invalid clock")
    checks = monitor["readings"]
    require(
        checks
        and all(
            len(r["logical_cpu_percent"]) >= 2
            and all(0 <= v <= 100 for v in r["logical_cpu_percent"])
            for r in checks
        ),
        "Host activity",
    )
    require(
        all(a["utc_ns"] <= b["utc_ns"] for a, b in itertools.pairwise(checks)),
        "Host clock",
    )
    cases = []
    files = {}
    before = host["mono_start_ns"]
    for offer in plan["schedule"]:
        index = offer["index"]
        row = (
            records[index]
            if index < len(records)
            else {"case": offer, "problem": "Not executed", "integrity": False}
        )
        require(row["case"] == offer, "Changed schedule")
        details, parts = audit_run(row, plan["panels"][offer["panel"]], host["cores"])
        if "problem" not in row:
            require(
                before
                <= row["before"]["clock_ns"]
                < row["after"]["clock_ns"]
                <= end["mono_stop_ns"],
                "Concurrent transfers",
            )
            before = row["after"]["clock_ns"]
            details.update(ambient(row, host, monitor))
            if before - host["mono_start_ns"] > host["limit_s"] * NS:
                details.update(valid=False, problem="Budget")
            audit_strategies(row, parts)
            details.update(
                sender_cpu_ns=audit_cpu(row["sender"]),
                receiver_cpu_ns=audit_cpu(row["receiver"]),
                hint_trials=sum(x.get("attempted", False) for x in parts),
                hint_rejected=sum(x.get("rejected", False) for x in parts),
                hint_accepted=sum(x.get("selection") == "hint" for x in parts),
                skipped_writer=sum(x.get("selection") == "size" for x in parts),
            )
        files[index] = parts
        cases.append(details)
    panels = {}
    for panel in PANELS:
        rounds = []
        for rep in (1, 2):
            trials = {
                r["route"]: r
                for r in cases
                if r["panel"] == panel and r["round"] == rep
            }
            rounds.append(compare(trials, files))
        panels[panel] = {
            "rounds": rounds,
            "decision": decision([x["decision"] for x in rounds]),
        }
    complete = [r for r in cases if r.get("files")]
    accepted = [r for r in cases if r["valid"]]
    all_files = [x for group in files.values() for x in group]
    # The repeat must send the same checked bytes even if its timings differ.
    stable = {}
    instability = []
    for r in all_files:
        key = r["panel"], r["route"], r["id"]
        pair = r["wire_sha256"], r["wire_bytes"]
        if stable.setdefault(key, pair) != pair:
            instability.append(list(key))
    result = {
        "decision": decision([x["decision"] for x in panels.values()]),
        "by_panel": panels,
        "runs": len(records),
        "valid": len(accepted),
        "failures": [r["index"] for r in cases if not r["valid"]],
        "independent_units": 0,
        "elapsed_s": wall / NS,
        "timed_s": sum(r["elapsed_ns"] for r in complete) / NS,
        "cpu_s": sum(r["cpu_ns"] for r in complete) / NS,
        "verified_files": len(all_files),
        "verified_bytes": sum(r["source_bytes"] for r in all_files),
        "paced_bytes": sum(r["wire_bytes"] for r in all_files),
        "repeat_differences": instability,
        "host_samples": len(checks),
        "min_available_bytes": min(v["free_bytes"] for v in checks),
        "schedule_complete": len(records) == 30
        and monitor["returncode"] == 0
        and wall <= 3600 * NS,
        "pace_min": min((r["pace"] for r in complete), default=None),
        "pace_max": max((r["pace"] for r in complete), default=None),
        "chunks": sum(r["chunks"] for r in complete),
        "late_over_slot": sum(r["late_over_slot"] for r in complete),
        "by_route": {
            route: {
                "transfers": len([r for r in complete if r["route"] == route]),
                "verified": len([r for r in all_files if r["route"] == route]),
                "selections": dict(
                    sorted(
                        Counter(
                            r.get("selection", "control")
                            for r in all_files
                            if r["route"] == route
                        ).items()
                    )
                ),
                "recipes": dict(
                    sorted(
                        Counter(
                            r.get("recipe") or "original"
                            for r in all_files
                            if r["route"] == route
                        ).items()
                    )
                ),
            }
            for route in ROUTES
        },
    }
    if result["decision"] == "PROMISING" and not result["schedule_complete"]:
        result["decision"] = "INCONCLUSIVE"
    return result, cases, all_files


def analyze(args):
    verify_tests()
    plan = verify()
    src = OUT if args.check else CACHE
    host = read(src / "start.json")
    end = read(src / "end.json")
    monitor = read(src / "windows.json")
    require(0 <= end["records"] <= len(plan["schedule"]), "Too many trials")
    if args.check_source:
        for path, digest in host["tools"].items():
            require(
                sha((ROOT / "tools" / path).read_bytes()) == digest,
                "Measurement software revision",
            )
    if args.check:
        records = [
            json.loads(line) for line in (src / "runs.jsonl").read_bytes().splitlines()
        ]
    else:
        records = [read(src / f"{i:02d}.json") for i in range(end["records"])]
    result, cases, files = summarize(plan, host, end, monitor, records)
    values = {
        "start.json": formatted(host),
        "end.json": formatted(end),
        "windows.json": formatted(monitor),
        "runs.jsonl": b"".join(
            (json.dumps(x, allow_nan=False, separators=(",", ":")) + "\n").encode()
            for x in records
        ),
        "by_transfer.csv": csv_rows(cases),
        "by_file.csv": csv_rows(files),
        "summary.json": formatted(result),
    }
    if (src / "failure.json").exists():
        values["failure.json"] = (src / "failure.json").read_bytes()
    for path, content in values.items():
        dest = (OUT if args.check else args.out) / path
        if args.check:
            require(dest.read_bytes() == content, "Study changed " + path)
        else:
            archive(dest, content)
    print(
        result["decision"],
        result["valid"],
        "valid transfers,",
        result["verified_files"],
        "verified deliveries",
    )
    for group, panel in result["by_panel"].items():
        print(
            group,
            panel["decision"],
            [r.get("checks", r.get("reason")) for r in panel["rounds"]],
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    p.add_argument("--check-source", action="store_true")
    p.add_argument("--out", type=Path, default=OUT)
    p.add_argument("--test", action="store_true")
    args = p.parse_args()
    if args.test:
        verify_tests()
    else:
        analyze(args)

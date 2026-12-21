"""Audit the bounded transfer experiment from the archived timing and identity receipts."""

import argparse
import csv
import io
import itertools
import json
import math
import re
from collections import Counter
from pathlib import Path

from flow_plan import (
    CACHE,
    INPUTS,
    OUT,
    ROOT,
    ROUTES,
    archive,
    formatted,
    read,
    require,
    sha,
    verify,
)
from flow_wire import ACK, HEADER, MAGIC, Expected, boundaries, deadline_ns

NS = 1_000_000_000
GRADES = ("PROMISING", "STOP", "INCONCLUSIVE")
RECIPES = {
    "gzip-go-1.26.12",
    "gzip-zlib",
    "gzip-go-1.27.5",
    "gzip-classic-32k",
    "gzip-parallel-1m",
    "gzip-kp-1.20.4",
    "gzip-128k",
    "stored",
}


def acceptable(actual, nominal):
    return 99 * nominal <= 100 * actual <= 115 * nominal


def gate(direct_ns, serial_ns, pipeline_ns, serial_cpu_ns, pipeline_cpu_ns):
    return {
        "direct": 10 * pipeline_ns <= 9 * direct_ns,
        "serial": 10 * pipeline_ns <= 9 * serial_ns,
        "cpu": 4 * pipeline_cpu_ns <= 5 * serial_cpu_ns,
    }


def decision(values):
    require(values and set(values) <= set(GRADES), "Unknown decision")
    if "STOP" in values:
        return "STOP"
    return "INCONCLUSIVE" if "INCONCLUSIVE" in values else "PROMISING"


def tests():
    baseline = (100, 100, 90, 100, 125)
    require(all(gate(*baseline).values()), "Boundary equality")
    for args in [
        (99, 100, 90, 100, 125),
        (100, 99, 90, 100, 125),
        (100, 100, 90, 100, 126),
    ]:
        require(not all(gate(*args).values()), "Improper acceptance")
    require(all(gate(100, 100, 89, 100, 124).values()), "Improper refusal")
    for observed in [99, 100, 115]:
        require(acceptable(observed, 100), "Pace boundary")
    require(not acceptable(98, 100) and not acceptable(116, 100), "Pace violation")
    require(deadline_ns(2500, 1) == 20_000_000, "20 ms slot")
    require(
        list(boundaries(5000, 1)) == [(2500, 20_000_000), (5000, 40_288_000)],
        "ACK allowance",
    )
    require(HEADER.size == 84 and ACK.size == 36, "Frame format")
    require(decision(["STOP", "INCONCLUSIVE"]) == "STOP", "Mixed outcome")
    require(decision(["PROMISING", "INCONCLUSIVE"]) == "INCONCLUSIVE", "Missing run")
    require(decision(["PROMISING"] * 4) == "PROMISING", "Complete pilot")


def percentile(values, p=0.95):
    return sorted(values)[math.ceil(len(values) * p) - 1] if values else None


def audit_cpu(endpoint):
    m = endpoint["cpu"]
    require(
        m["process_ns"] > 0 and m["child_ns"] >= 0 and m["max_rss_kib"] > 0, "CPU time"
    )
    return m["process_ns"] + m["child_ns"]


def packets(source, rec, ack, expected, route, index):
    identity = Expected.from_row(expected)
    packet = source["packet"]
    require(
        all(
            r["id"] == identity.number and r["index"] == index
            for r in (source, rec, ack)
        ),
        "File ordering",
    )
    require(
        source["source_bytes"] == identity.size
        and source["source_sha256"] == rec["disk_sha256"] == identity.digest.hex(),
        "Source identity",
    )
    body = packet["body_bytes"]
    digest = packet["body_sha256"]
    packed = packet["packed"]
    require(
        type(packed) is bool
        and 0 < body <= identity.size
        and packed == (body < identity.size),
        "Size selection",
    )
    require(packet["paced_bytes"] == HEADER.size + body + ACK.size, "Wire size")
    require(re.fullmatch(r"[a-f0-9]{64}", digest), "Body digest")
    header = HEADER.pack(
        MAGIC,
        index,
        int(packed),
        identity.number,
        identity.size,
        body,
        identity.digest,
        bytes.fromhex(digest),
    )
    require(packet["header_sha256"] == sha(header), "Header proof")
    require(
        packet["ack_sha256"] == ack["ack_sha256"] == sha(identity.acknowledgement()),
        "ACK proof",
    )
    require(
        all(
            packet[key] == rec[key]
            for key in (
                "header_sha256",
                "body_sha256",
                "body_bytes",
                "packed",
                "ack_sha256",
            )
        ),
        "Receiver mismatch",
    )
    if not packed:
        require(
            (body, digest) == (identity.size, identity.digest.hex()),
            "Raw copy mismatch",
        )
    candidate = source["candidate"]
    if route == "direct":
        require(candidate is None and not packed, "Direct must send the original")
    else:
        require(candidate and candidate["recipe"] in RECIPES, "Missing candidate")
        require(
            candidate["encode_ns"] > 0 and candidate["verify_ns"] > 0,
            "Missing preparation",
        )
        require(
            candidate["encode_ns"] + candidate["verify_ns"] + source["read_ns"]
            <= source["end_ns"] - source["start_ns"],
            "Preparation order",
        )
        n = candidate["bytes"]
        require(
            88 <= n <= identity.size + 88
            and ((n == identity.size + 88) == (candidate["recipe"] == "stored")),
            "Archive size",
        )
        require(
            re.fullmatch(r"[a-f0-9]{64}", candidate["sha256"])
            and (n < identity.size) == packed,
            "Candidate size",
        )
        if packed:
            require((body, digest) == (n, candidate["sha256"]), "Archive identity")
    return packet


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


def ambient(run, host, monitor):
    start, end = run["utc_start_ns"], run["utc_stop_ns"]
    samples = [r for r in monitor["readings"] if start < r["utc_ns"] <= end]
    rates = [
        sum(r["logical_cpu_percent"]) / len(r["logical_cpu_percent"]) for r in samples
    ]
    data = {
        "host_samples": len(samples),
        "host_mean_pct": sum(rates) / len(rates) if rates else None,
        "host_max_pct": max(rates, default=None),
        "host_min_free_bytes": min((r["free_bytes"] for r in samples), default=None),
    }
    for endpoint, core in zip(("sender", "receiver"), host["cores"], strict=True):
        a, b = [run[k]["ticks"]["cpu" + str(core)] for k in ("before", "after")]
        require(len(a) == len(b) == 8, "Linux counter shape")
        total = sum(b) - sum(a)
        busy = total - (b[3] - a[3]) - (b[4] - a[4])
        require(total > 0, "CPU sampling")
        data[endpoint + "_guest_busy"] = busy / total
        data[endpoint + "_outside_s"] = (
            busy / host["ticks_per_s"] - audit_cpu(run[endpoint]) / NS
        )
    return data


def comparison(offers, files):
    if any(v.get("integrity") for v in offers):
        return {"decision": "STOP", "reason": "Incorrect bytes"}
    if not all(v["valid"] for v in offers):
        return {
            "decision": "INCONCLUSIVE",
            "reason": "Missing, unpaced or invalid placement",
        }
    lookup = {r["route"]: r for r in offers}
    require(len(offers) == 3 and set(lookup) == set(ROUTES), "Route membership")
    direct, serial, pipe = [lookup[k] for k in ROUTES]
    checks = gate(
        direct["elapsed_ns"],
        serial["elapsed_ns"],
        pipe["elapsed_ns"],
        serial["cpu_ns"],
        pipe["cpu_ns"],
    )
    exact_gain = 1 - pipe["elapsed_ns"] / direct["elapsed_ns"]
    serial_gain = 1 - pipe["elapsed_ns"] / serial["elapsed_ns"]
    examples = [files[r["index"]] for r in (direct, serial, pipe)]
    points = list(zip(*examples, strict=True))
    require(all(a["id"] == b["id"] == c["id"] for a, b, c in points), "File order")
    return {
        "decision": "PROMISING" if all(checks.values()) else "STOP",
        "checks": checks,
        "gain_vs_direct": exact_gain,
        "gain_vs_serial": serial_gain,
        "saved_vs_direct_s": direct["elapsed_s"] - pipe["elapsed_s"],
        "saved_vs_serial_s": serial["elapsed_s"] - pipe["elapsed_s"],
        "cpu_ratio": pipe["cpu_ns"] / serial["cpu_ns"],
        "cpu_increment_vs_direct_s": (pipe["cpu_ns"] - direct["cpu_ns"]) / NS,
        "ideal_gain_vs_observed_direct": 1
        - pipe["ideal_overlap_s"] / direct["elapsed_s"],
        "bounded_gain_vs_observed_direct": 1
        - pipe["bounded_ideal_s"] / direct["elapsed_s"],
        "prefix_slower_ids": [
            a["id"] for a, _, c in points if c["completion_s"] >= a["completion_s"]
        ],
        "own_latency_slower_ids": [
            a["id"] for a, _, c in points if c["latency_s"] >= a["latency_s"]
        ],
        "packed_fallback_ids": [c["id"] for _, _, c in points if not c["packed"]],
    }


def panel_checks(label, cases, files):
    outcome = {}
    for speed in [1, 5, 20]:
        rounds = []
        for trial in [1] if speed == 20 else [1, 2]:
            selected = [
                r
                for r in cases
                if r["panel"] == label and r["mbps"] == speed and r["round"] == trial
            ]
            pair = comparison(selected, files)
            if speed == 20:
                pair["status"] = pair.pop("decision")
                pair.pop("checks", None)
            rounds.append(pair)
        if speed == 20:
            pair = rounds[0]
            status = pair.pop("status")
            if status in ("STOP", "PROMISING") and "gain_vs_direct" in pair:
                status = "DESCRIPTIVE"
            outcome[str(speed)] = {"status": status, "rounds": rounds}
        else:
            outcome[str(speed)] = {
                "decision": decision([p["decision"] for p in rounds]),
                "rounds": rounds,
            }
    return outcome


def summarize(plan, host, end, monitor, records):
    require(
        host["identity"] == INPUTS and host["release"] == plan["release"],
        "Source material",
    )
    require(
        host["libc"][0] == "glibc"
        and host["zlib"] == "1.3.1"
        and host["zstd"] == "1.5.7",
        "Runtime",
    )
    require(host["go_max_procs"] == "1" and host["cores"] == [0, 2], "Two-core limit")
    require(host["limit_s"] == 5400 and end["records"] == len(records), "Budget")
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
    candidates = {}
    before = host["mono_start_ns"]
    for offer in plan["schedule"]:
        index = offer["index"]
        if index < len(records):
            row = records[index]
        else:
            row = {"case": offer, "problem": "Not executed", "integrity": False}
        require(offer == row["case"], "Out-of-order run, duplicate or substitution")
        summary, components = audit_run(
            row, plan["panels"][offer["panel"]], host["cores"]
        )
        if "problem" not in row:
            require(
                before
                <= row["before"]["clock_ns"]
                < row["after"]["clock_ns"]
                <= end["mono_stop_ns"],
                "Concurrent run",
            )
            before = row["after"]["clock_ns"]
            summary.update(ambient(row, host, monitor))
            if before - host["mono_start_ns"] > host["limit_s"] * NS:
                summary.update(valid=False, problem="Budget")
            for component in components:
                if offer["route"] == "direct":
                    continue
                key = offer["panel"], component["ordinal"]
                proof = tuple(
                    component[k]
                    for k in ("candidate_bytes", "candidate_sha256", "recipe", "packed")
                )
                require(
                    candidates.setdefault(key, proof) == proof, "Inconsistent candidate"
                )
        cases.append(summary)
        files[index] = components
    complete = [r for r in cases if r.get("files")]
    accepted = [r for r in cases if r["valid"]]
    panels = {p: panel_checks(p, cases, files) for p in plan["panels"]}
    primary = [v[k]["decision"] for v in panels.values() for k in ("1", "5")]
    all_files = [f for group in files.values() for f in group]
    duration = sum(r["elapsed_ns"] for r in complete) / NS
    software_total = sum(r["cpu_ns"] for r in complete) / NS
    result = {
        "decision": decision(primary),
        "by_panel": panels,
        "runs": len(records),
        "valid": len(accepted),
        "failures": [r["index"] for r in cases if not r["valid"]],
        "independent_units": 0,
        "elapsed_s": wall / NS,
        "timed_s": duration,
        "cpu_s": software_total,
        "verified_files": len(all_files),
        "verified_bytes": sum(x["source_bytes"] for x in all_files),
        "paced_bytes": sum(x["wire_bytes"] for x in all_files),
        "candidate_identities": len(candidates),
        "recipes": dict(sorted(Counter(v[2] for v in candidates.values()).items())),
        "host_samples": len(checks),
        "host_max_logical": max(len(r["logical_cpu_percent"]) for r in checks),
        "min_available_bytes": min(r["free_bytes"] for r in checks),
        "frame_bytes": HEADER.size,
        "ack_bytes": ACK.size,
        "schedule_complete": len(records) == 30
        and monitor["returncode"] == 0
        and wall <= 5400 * NS,
        "pace_min": min((r["pace"] for r in complete), default=None),
        "pace_max": max((r["pace"] for r in complete), default=None),
        "chunks": sum(r["chunks"] for r in complete),
        "late_over_slot": sum(r["late_over_slot"] for r in complete),
    }
    if result["decision"] == "PROMISING" and not result["schedule_complete"]:
        result["decision"] = "INCONCLUSIVE"
    return result, cases, all_files


def csv_rows(rows):
    text = io.StringIO(newline="")
    cols = list(dict.fromkeys(k for r in rows for k in r))
    writer = csv.DictWriter(text, cols, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return text.getvalue().encode()


def analyze(args):
    tests()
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
        "valid comparisons,",
        result["verified_files"],
        "verified deliveries",
    )
    for group, tests_by_speed in result["by_panel"].items():
        for speed, entry in tests_by_speed.items():
            print(
                group,
                speed,
                entry.get("decision", entry.get("status")),
                [case.get("gain_vs_direct") for case in entry["rounds"]],
            )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    p.add_argument("--check-source", action="store_true")
    p.add_argument("--out", type=Path, default=OUT)
    p.add_argument("--test", action="store_true")
    args = p.parse_args()
    if args.test:
        tests()
    else:
        analyze(args)

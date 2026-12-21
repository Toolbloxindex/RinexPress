"""Verify producer measurements, compute the frozen decision and publish per-file windows."""

import argparse
import csv
import json
from collections import Counter
from io import StringIO
from math import ceil

from early_compare import FIXED, OUT, ROUTES, STEP, digest, prior, require, sources
from early_model import CLOSE, DELAYS, LEADS, LIMIT, NS, RATES, baseline, schedule

PRIMARY = "held"


def quantiles(numbers):
    values = sorted(x for x in numbers if x is not None)
    if not values:
        return {"n": 0}
    return {"n": len(values)} | {
        name: values[max(0, ceil(fraction * len(values)) - 1)] / NS
        for name, fraction in (
            ("min", 0),
            ("p50", 0.5),
            ("p90", 0.9),
            ("p95", 0.95),
            ("p99", 0.99),
            ("max", 1),
        )
    }


def validate(row, prev, result):
    require(result["id"] == row["id"], "Assignment order")
    require(result["cpu_ns"] > 0 and result["elapsed_ns"] > 0, "Missing time")
    if result.get("clock_error"):
        require(not result["routes"], "Ambiguous epoch decision")
        return
    clock = prev["clock"]
    require(
        result["epochs"] == clock["count"]
        and result["first_ticks"] == clock["first_ticks"]
        and result["last_ticks"] == clock["last_ticks"],
        "Epoch bounds",
    )
    require(set(result["routes"]) == set(ROUTES), "Missing method")
    for mode, data in result["routes"].items():
        if data.get("failure"):
            continue
        require(
            data["source_sha256"] == row["source_sha256"]
            and data["crx_sha256"] == row["crx_sha256"],
            "Product hash",
        )
        require(data["receiver_ns"] > 0, "Receiver clock")
        header, length = result["header_bytes"], row["crx_bytes"]
        origin = header if mode == "body" else 0
        blocks = list(range(origin, length, STEP))
        queue = data["jobs"]
        require(
            [x["block"] for x in sorted(queue, key=lambda x: x["block"])]
            == list(range(len(blocks))),
            "Block membership",
        )
        require(
            queue == sorted(queue, key=lambda x: (x["close"], x["ticks"], x["block"])),
            "Job order",
        )
        ticks = []
        for j in sorted(queue, key=lambda x: x["block"]):
            n = j["block"]
            a, b = blocks[n], min(blocks[n] + STEP, length)
            ticks.append(j["ticks"])
            require(j["wire_bytes"] > 64 and j["sender_ns"] > 0, "Empty job")
            require(
                (j["start"], j["end"], j["final"], j["close"])
                == (
                    a,
                    b,
                    b == length,
                    b == length or (mode == "held" and a - 32768 < header),
                ),
                "Invalid source dependency",
            )
        require(
            ticks == sorted(ticks)
            and ticks[0] >= result["first_ticks"]
            and ticks[-1] == result["last_ticks"],
            "Release outside clock",
        )
        if mode != "body":
            require(
                sum(x["wire_bytes"] for x in queue)
                == row["published_bytes"] + 64 * len(blocks) + 1024,
                "Framing",
            )


def calculate(assignments, results):
    for (r, p), data in zip(assignments, results, strict=True):
        validate(r, p, data)
    errors = Counter(item["clock_error"] for item in results if item.get("clock_error"))
    complete = [p["clock"]["complete_grid"] for _, p in assignments]
    valid = [
        r
        for (r, _), v in zip(assignments, results, strict=True)
        if not v.get("clock_error")
        and all(not d.get("failure") for d in v["routes"].values())
    ]
    days = Counter(r["group"] for r in valid)
    sites = Counter(r["site"] for r in valid)
    coverage = (
        len(valid) >= 510
        and len(sites) == 11
        and len(days) == 2
        and min(days.values(), default=0) >= 240
    )
    summary = {
        "assigned": len(assignments),
        "valid_all": len(valid),
        "clock_errors": dict(errors),
        "valid_by_date": dict(days),
        "valid_by_site": dict(sites),
        "complete_grids": sum(complete),
        "coverage": coverage,
        "completed": {},
        "early": {},
    }
    deadlines = [p["clock"]["last_ticks"] * 100 + LIMIT for r, p in assignments]
    after = {}
    for rate in RATES:
        together = [baseline(p, rate) for r, p in assignments]
        after[rate] = together
        summary["completed"][str(rate)] = {
            label: {
                "on_time": sum(
                    x[label] <= t for x, t in zip(together, deadlines, strict=True)
                ),
                "latency_s": quantiles(
                    [
                        x[label] - t + LIMIT
                        for x, t in zip(together, deadlines, strict=True)
                    ]
                ),
            }
            for label in ("direct", "delivery")
        }
    summary["original_bytes"] = sum(r["published_bytes"] for r, _ in assignments)
    summary["delivery_wire_bytes"] = sum(
        p["methods"]["delivery"]["size"] + 1024 for _, p in assignments
    )
    windows = []
    for mode in ROUTES:
        items = [x["routes"].get(mode) for x in results]
        ok = [d for d in items if d and not d.get("failure")]
        jobs = [job for d in ok for job in d["jobs"]]
        stats = {
            "passes": len(ok),
            "failures": sum(bool(d and d.get("failure")) for d in items),
            "blocks": len(jobs),
            "wire_bytes": sum(j["wire_bytes"] for j in jobs),
            "held_bytes": sum(j["wire_bytes"] for j in jobs if j["close"]),
            "producer_cpu_s": sum(j["sender_ns"] for j in jobs) / NS,
            "receiver_cpu_s": sum(d["receiver_ns"] for d in ok) / NS,
            "scenarios": {},
            "groups": {},
        }
        summary["early"][mode] = stats
        for rate in RATES:
            for delay in DELAYS:
                scenario = {"success": {str(lead): 0 for lead in LEADS}}
                stats["scenarios"][f"{rate}/{delay}"] = scenario
                leads, matches, occupancy, latency = [], [], [], []
                for i, d in enumerate(items):
                    r, p = assignments[i]
                    target = deadlines[i]
                    ref = after[rate][i]
                    plan = (
                        schedule(d, rate, delay) if d and not d.get("failure") else None
                    )
                    hits = {
                        str(lead): bool(plan and plan.finish(lead * NS) <= target)
                        for lead in LEADS
                    }
                    for key, success in hits.items():
                        scenario["success"][key] += int(success)
                    if plan:
                        leads.append(plan.before_close(target))
                        matches.append(plan.before_close(ref["delivery"]))
                        occupancy.append(plan.occupancy)
                        latency.append(plan.finish(120 * NS) - target + LIMIT)
                    if (rate, delay) != (16500, 0):
                        continue
                    good = hits["120"]
                    for group, value in (
                        ("site", r["site"]),
                        ("date", r["group"]),
                        ("source", r["source"]),
                        ("grid", str(complete[i])),
                        ("receiver", r["receiver"]),
                    ):
                        tab = stats["groups"].setdefault(group, {})
                        bin_ = tab.setdefault(
                            value,
                            {
                                "assigned": 0,
                                "direct": 0,
                                "delivery": 0,
                                "success": dict.fromkeys(hits, 0),
                            },
                        )
                        bin_["assigned"] += 1
                        bin_["direct"] += int(ref["direct"] <= target)
                        bin_["delivery"] += int(ref["delivery"] <= target)
                        for key, hit in hits.items():
                            bin_["success"][key] += int(hit)
                    windows.append(
                        {
                            "id": r["id"],
                            "site": r["site"],
                            "date": r["group"],
                            "slot": r["slot"],
                            "source": r["source"],
                            "complete_grid": int(complete[i]),
                            "route": mode,
                            "published_bytes": r["published_bytes"],
                            "delivery_wire_bytes": p["methods"]["delivery"]["size"]
                            + 1024,
                            "early_wire_bytes": sum(x["wire_bytes"] for x in d["jobs"])
                            if plan
                            else None,
                            "deadline_ns_after_close": target - CLOSE,
                            "direct_ns_after_close": ref["direct"] - CLOSE,
                            "delivery_ns_after_close": ref["delivery"] - CLOSE,
                            "early_120_ns_after_close": plan.finish(120 * NS) - CLOSE
                            if plan
                            else None,
                            "early_120_success": int(good),
                            "minimum_lead_ns": plan.before_close(target)
                            if plan
                            else None,
                            "match_delivery_lead_ns": plan.before_close(ref["delivery"])
                            if plan
                            else None,
                            "latest_start_ns_after_close": (
                                plan.latest(target) - CLOSE
                                if plan and plan.latest(target) is not None
                                else None
                            ),
                            "earliest_finish_ns_after_close": plan.ready_finish - CLOSE
                            if plan
                            else None,
                            "wire_ns": plan.occupancy if plan else None,
                        }
                    )
                scenario["minimum_lead_s"] = quantiles(leads)
                scenario["match_delivery_lead_s"] = quantiles(matches)
                scenario["early_120_latency_s"] = quantiles(latency)
                scenario["occupancy_s"] = quantiles(occupancy)
        primary = stats["scenarios"]["16500/0"]
        enough = sum(
            10 * x["success"]["120"] >= 9 * x["assigned"]
            for x in stats["groups"]["site"].values()
        )
        stats["sites_at_90"] = enough
        passes = 100 * primary["success"]["120"] >= 95 * len(items) and enough >= 9
        stats["verdict"] = (
            "STOP"
            if stats["failures"]
            else "INCONCLUSIVE"
            if not coverage
            else "PROMISING"
            if passes
            else "STOP"
        )
    summary["verdict"] = summary["early"][PRIMARY]["verdict"]
    return summary, windows


def main(check, check_source):
    info = json.loads((OUT / "environment.json").read_bytes())
    require(info["elapsed_s"] <= 3600 and len(info["affinity"]) == 1, "Budget")
    require(
        all(info["sources"][k] == v for k, v in FIXED.items()), "Measurement inputs"
    )
    if check_source:
        require(info["sources"] == sources(), "Measurement code")
    measurements = (OUT / "measurements.jsonl").read_bytes()
    results = [json.loads(v) for v in measurements.splitlines()]
    summary, windows = calculate(prior(), results)
    summary["measurements_sha256"] = digest(measurements)
    summary["environment_sha256"] = digest((OUT / "environment.json").read_bytes())
    text = StringIO()
    writer = csv.DictWriter(text, fieldnames=list(windows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(windows)
    for name, body in (
        ("summary.json", json.dumps(summary, indent=2, sort_keys=True) + "\n"),
        ("windows.csv", text.getvalue()),
    ):
        path = OUT / name
        if check:
            require(path.read_bytes() == body.encode(), f"Mismatch in {name}")
        else:
            with path.open("xb") as file:
                file.write(body.encode())
    print(summary["verdict"], summary["early"][PRIMARY]["scenarios"]["16500/0"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--check-source", action="store_true")
    args = parser.parse_args()
    main(args.check, args.check_source)

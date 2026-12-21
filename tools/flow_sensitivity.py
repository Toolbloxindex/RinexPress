"""Separate, offline propagation and service calculations. No physical decisions change."""

import argparse
import csv
import hashlib
import io
import itertools
import json
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "studies/flow"
RTT = (0, 20, 50, 100, 250, 500, 1000, 2000)
QUARTERS = (4, 5, 6, 8, 20)
ROUTES = ("direct", "serial", "pipeline")


def require(ok, why):
    if not ok:
        raise ValueError(why)


def projected(times, serial, delay_ms, prepare_quarters, service_quarters):
    """Integer finish time given constant propagation, pacing and a two-packet cap."""
    sent = prior_wire = previous = earlier = 0
    for p, w, r in times:
        prep = (p * prepare_quarters + 3) // 4
        recovery = (r * service_quarters + 3) // 4
        if serial:
            sent = previous + prep
        else:
            sent = max(sent + prep, sent + prior_wire, earlier)
        prior_wire = w
        earlier, previous = (
            previous,
            max(sent + w + delay_ms * 1_000_000, previous) + recovery,
        )
    return previous


def calibrated(valid, measured, model):
    return bool(valid and measured and model and 50 * abs(model - measured) <= measured)


def test():
    # One-way processing order, a waiting receiver and a filled two-frame window.
    cases = [(2, 4, 3)] * 3
    require(projected(cases, False, 0, 4, 4) == 17, "Overlap clock")
    require(projected(cases, True, 0, 4, 4) == 27, "Serial clock")
    require(projected([(1, 1, 1)], False, 1, 5, 6) == 1_000_005, "Round up")
    require(
        projected([(1, 2, 1)] * 3, False, 1, 4, 4) == 2_000_007,
        "Third frame must wait",
    )
    require(
        projected([(2, 3, 10)] * 4, False, 0, 4, 4) == 45,
        "Occupied receiver",
    )
    require(calibrated(True, 100, 102) and calibrated(True, 100, 98), "Boundary")
    require(
        not calibrated(True, 100, 103)
        and not calibrated(True, 100, 97)
        and not calibrated(False, 100, 100),
        "Fit rejection",
    )


def setup():
    cases = list(csv.DictReader(io.StringIO((OUT / "by_transfer.csv").read_text())))
    events = [
        json.loads(line) for line in (OUT / "runs.jsonl").read_bytes().splitlines()
    ]
    require(len(cases) == 30 and len(events) <= len(cases), "Physical events")
    timings, calibration = {}, []
    for i, case in enumerate(cases):
        label, rate, pair = case["panel"], int(case["mbps"]), int(case["round"])
        route = case["route"]
        require(i == int(case["index"]) and route in ROUTES, "Case identity")
        key = label, rate, pair
        cohort = timings.setdefault(key, {})
        require(route not in cohort, "Duplicate route")
        spans, elapsed, estimate = None, None, None
        if i < len(events):
            record = events[i]
            require(
                record["case"]
                == {
                    "panel": label,
                    "mbps": rate,
                    "round": pair,
                    "route": route,
                    "index": i,
                },
                "Transfer changed",
            )
            if "problem" not in record:
                sender = record["sender"]
                elapsed = sender["end_ns"] - sender["start_ns"]
                require(elapsed > 0 and elapsed == int(case["elapsed_ns"]), "Wall time")
                spans = []
                for item, rx in zip(
                    sender["messages"], record["receiver"]["records"], strict=True
                ):
                    source = item["source"]
                    wire = item["wire"]
                    spans.append(
                        (
                            source["end_ns"] - source["start_ns"],
                            wire["end_ns"] - wire["start_ns"],
                            rx["ack_start_ns"] - rx["start_ns"],
                        )
                    )
                require(len(spans) == 16 and min(map(min, spans)) > 0, "Stage times")
                estimate = projected(spans, route == "serial", 0, 4, 4)
        valid = case["valid"] == "True"
        ok = calibrated(valid, elapsed, estimate)
        cohort[route] = (spans, ok)
        calibration.append(
            {
                "index": i,
                "panel": label,
                "mbps": rate,
                "round": pair,
                "route": route,
                "measured_ns": elapsed,
                "predicted_ns": estimate,
                "signed_error": None if elapsed is None else estimate / elapsed - 1,
                "observed_valid": valid,
                "calibrated": ok,
            }
        )
    require(
        len(timings) == 10 and all(set(v) == set(ROUTES) for v in timings.values()),
        "Paired rounds",
    )
    return timings, calibration


def faster(a, b):
    return 10 * b <= 9 * a


def cell(key, paths, delay, preparation, service):
    panel, speed, rep = key
    times = {
        k: projected(v[0], k == "serial", delay, preparation, service) if v[0] else None
        for k, v in paths.items()
    }
    direct, serial, pipe = (times[k] for k in ROUTES)
    against_direct = paths["direct"][1] and paths["pipeline"][1]
    against_serial = paths["serial"][1] and paths["pipeline"][1]
    both = against_direct and against_serial
    return {
        "panel": panel,
        "mbps": speed,
        "round": rep,
        "rtt_ms": delay,
        "preparation_multiplier": preparation / 4,
        "recovery_multiplier": service / 4,
        "direct_ns": direct,
        "serial_ns": serial,
        "pipeline_ns": pipe,
        "calibrated_vs_direct": against_direct,
        "calibrated_vs_serial": against_serial,
        "gain_vs_direct": 1 - pipe / direct if against_direct else None,
        "gain_vs_serial": 1 - pipe / serial if against_serial else None,
        "both_ten_percent": faster(direct, pipe) and faster(serial, pipe)
        if both
        else None,
    }


def aggregate(rows):
    by_key = {}
    for row in rows:
        key = row["panel"], row["mbps"]
        by_key.setdefault(key, {}).setdefault(
            (row["rtt_ms"], row["preparation_multiplier"], row["recovery_multiplier"]),
            [],
        ).append(row["both_ten_percent"])
    result = []
    for (panel, speed), grid in sorted(by_key.items()):
        require(
            len(grid) == 200
            and all(len(v) == (2 if speed < 20 else 1) for v in grid.values()),
            "Scenario count",
        )
        qualified = {key: v for key, v in grid.items() if None not in v}
        pass_count = sum(all(v) for v in qualified.values())
        result.append(
            {
                "panel": panel,
                "mbps": speed,
                "rounds": 2 if speed < 20 else 1,
                "calibrated_points": len(qualified),
                "both_ten_percent": pass_count,
            }
        )
    return result


def csv_rows(rows):
    text = io.StringIO(newline="")
    out = csv.DictWriter(text, fieldnames=list(rows[0]), lineterminator="\n")
    out.writeheader()
    out.writerows(rows)
    return text.getvalue().encode()


def save(name, value, check):
    path = OUT / name
    if check or path.exists():
        require(path.read_bytes() == value, "Supplement mismatch " + name)
    else:
        with path.open("xb") as file:
            file.write(value)


def create(check):
    timings, calibration = setup()
    cases = [
        cell(key, value, d, p, r)
        for key, value in timings.items()
        for d, p, r in itertools.product(RTT, QUARTERS, QUARTERS)
    ]
    require(len(cases) == 2000, "Sensitivity size")
    example = [
        row
        for row in cases
        if row["rtt_ms"] == 100
        and row["preparation_multiplier"] == 1
        and row["recovery_multiplier"] == 2
    ]
    require(len(example) == 10, "Example count")
    result = {
        "inputs": {
            name: hashlib.sha256((OUT / name).read_bytes()).hexdigest()
            for name in ("runs.jsonl", "by_transfer.csv", "SENSITIVITY.md")
        },
        "calibrated": sum(r["calibrated"] for r in calibration),
        "cases": len(cases),
        "example": example,
        "all_rounds": aggregate(cases),
    }
    save("calibration.csv", csv_rows(calibration), check)
    save("sensitivity.csv", csv_rows(cases), check)
    save(
        "sensitivity.json",
        (json.dumps(result, indent=2, allow_nan=False) + "\n").encode(),
        check,
    )
    print(
        "Calibrated", result["calibrated"], "of 30. Evaluated", len(cases), "scenarios."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    test()
    if not args.self_test:
        create(args.check)

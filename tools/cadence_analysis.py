"""Evaluate the frozen mirror capacity model without contacting source services."""

import argparse
import json
import math
import time
from collections import Counter, defaultdict
from pathlib import Path

from cadence_inventory import (
    NAME,
    NS,
    OUT,
    PINS,
    STUDY,
    archive,
    csv_bytes,
    delay_ns,
    read,
    require,
    restored,
    sha,
    source,
)
from cadence_model import (
    CLOSE,
    FRAMING,
    PRIMARY,
    RATES,
    SEQUENCES,
    Object,
    Sample,
    as_seconds,
    combine,
    gate,
    minimum_rate,
    profile,
    resample,
    schedule,
    simulate,
    totals,
)

ROUTES = ("direct", "archive", "stress", "pass_unknown", "supported")
DELAYS = ("nominal", "modified")


def formatted(x):
    return (json.dumps(x, indent=2, allow_nan=False) + "\n").encode()


def work(sample, stage):
    value = sample[stage]["cpu_s"]
    require(math.isfinite(value) and value > 0, "CPU time")
    return round(value * NS)


def basis(study):
    host = read(study / "host.json")
    summary = read(study / "summary.json")
    require(
        host["mode"] == "australia"
        and summary["coverage"]["acquired"] == 256
        and summary["compatibility"] == 256,
        "Incomplete trial",
    )
    for field, digest in PINS.items():
        name = field + ".json"
        require(
            host["study"][name] == digest == sha((study / name).read_bytes()),
            "Study changed",
        )
    scores = (study / "measurements.jsonl").read_bytes()
    rows = source("inputs")
    files = []
    for row, line in zip(rows, scores.splitlines(), strict=True):
        entry = json.loads(line)
        require(
            all(
                entry[k] == row[k]
                for k in (
                    "id",
                    "slot",
                    "site",
                    "group",
                    "published_bytes",
                    "source_sha256",
                    "crx_sha256",
                )
            ),
            "Measurement identity",
        )
        require(
            entry["fingerprint"] == host["fingerprint"] and entry["legacy_compatible"],
            "Changed implementation",
        )
        m = entry["methods"]["delivery"]
        require(
            m["verified"]
            and m["payload_verified"]
            and 88 <= m["size"] <= row["published_bytes"] + 88,
            "Delivery failure",
        )
        files.append(
            {
                "id": row["id"],
                "source_sha256": row["source_sha256"],
                "archive_sha256": m["sha256"],
                "bytes": m["size"],
                "recipe": m["recipe"],
                "encode_ns": work(m, "encode"),
                "verify_ns": work(m, "verify"),
                "decode_ns": work(m, "decode"),
            }
        )
    require(
        sum(r["bytes"] for r in files) == summary["cost"]["delivery"]["bytes"],
        "Byte total",
    )
    return {
        "fingerprint": host["fingerprint"],
        "scores_sha256": sha(scores),
        "summary_sha256": sha((study / "summary.json").read_bytes()),
        "measurements": files,
    }


def prepare(metadata, evidence):
    selected = {}
    for row, sample in zip(source("inputs"), evidence["measurements"], strict=True):
        require(
            row["id"] == sample["id"]
            and row["source_sha256"] == sample["source_sha256"],
            "Measurement provenance",
        )
        name = row["url"].rsplit("/", 1)[1]
        selected[name] = Sample(
            row["published_bytes"],
            sample["bytes"],
            sample["encode_ns"] + sample["verify_ns"],
            sample["decode_ns"],
        )
    grouped = defaultdict(lambda: defaultdict(list))
    for item in metadata:
        name = item["filename"]
        hit = NAME.fullmatch(name)
        lag = delay_ns(name, item["last_modified"])
        grouped[hit[3]][hit[4] + hit[5]].append(
            Object(name, hit[2], item["bytes"], lag, selected.get(name))
        )
    require(
        len(grouped) == 8 and all(len(day) == 4 for day in grouped.values()),
        "Full assignment",
    )
    for slots in grouped.values():
        members = []
        for rows in slots.values():
            codes = tuple(r.filename[:4] for r in rows if r.measured is not None)
            require(len(set(codes)) == len(codes) == 8, "Distinct observed sites")
            require(rows == sorted(rows, key=lambda r: r.filename), "Filename order")
            members.append(codes)
        require(len(set(members)) == 1, "Resampling order")
    return grouped


def measure_slot(day, slot, rows, spread):
    sample = totals(profile(rows))
    count = len(rows)
    raw = sum(x.raw for x in rows)
    jobs = {r: schedule(rows, r) for r in ROUTES}
    nominal = {r: simulate(jobs[r], PRIMARY) for r in ROUTES}
    charged = sum(j.size for j in jobs["archive"])
    base_direct = sum(j.size for j in jobs["pass_unknown"])
    require(sum(j.size for j in jobs["direct"]) == raw, "Direct volume")
    max_bytes = PRIMARY * 900 * 1000 // 8
    unknown = raw - sample.raw
    bounds = max(0, base_direct - max_bytes)
    wait = max(max(0, item.release) for item in rows)
    details = {
        "day": day,
        "slot": slot,
        "files": count,
        "station_codes": len({r.filename[:4] for r in rows}),
        "zero_length": sum(r.raw == 0 for r in rows),
        "raw_bytes": raw,
        "measured_bytes": sample.raw,
        "measured_fraction": sample.raw / raw,
        "measured_packed": sample.payload,
        "receiver_files": sum(r.source == "R" for r in rows),
        "receiver_bytes": sum(r.raw for r in rows if r.source == "R"),
        "framing_bytes": count * FRAMING,
        "archive_bytes": charged,
        "saving": 1 - charged / raw,
        "wire_only_deficit": max(0, raw - max_bytes),
        "unknown_raw_bytes": unknown,
        "additional_unknown_saving_needed": bounds,
        "minimum_fraction_unknown_bytes_saved": bounds / unknown if unknown else None,
        "maximum_wait_s": wait / NS,
        "zero_cost_with_wait": wait <= CLOSE,
        "objects_already_late": sum(r.release > CLOSE for r in rows),
        "negative_lags": sum(r.release < 0 for r in rows),
        "resampled_low_s": spread["central_s"][0],
        "resampled_high_s": spread["central_s"][1],
        "resampled_min_s": spread["range_s"][0],
        "resampled_max_s": spread["range_s"][1],
        "resampled_on_time": spread["within"],
    }
    for route, item in nominal.items():
        details[route + "_s"] = item["finish_ns"] / NS
    for route in ("direct", "archive"):
        details[route + "_required_kbps"] = minimum_rate(jobs[route])
        for kind in DELAYS:
            scenario = simulate(schedule(rows, route, kind), PRIMARY)
            details[route + "_" + kind + "_s"] = scenario["finish_ns"] / NS
    rates = []
    for speed in RATES:
        for route in ("direct", "archive"):
            result = simulate(jobs[route], speed)
            rates.append(
                {
                    "day": day,
                    "slot": slot,
                    "kbps": speed,
                    "route": route,
                    **as_seconds(result),
                    "runs_in_time": result["finish_ns"] <= CLOSE,
                }
            )
    return details, rates, nominal


def hourclock(day, slots):
    cases = []
    for timing in ("ready", *DELAYS):
        for route in ("direct", "archive"):
            jobs = [
                job
                for i, slot in enumerate(slots)
                for job in schedule(slot, route, timing, i * CLOSE)
            ]
            if timing == "modified":
                # Stable release order, with nominal slot and filename for ties.
                jobs.sort(key=lambda job: job.release)
            for kbps in RATES:
                result = simulate(jobs, kbps)
                cases.append(
                    {
                        "day": day,
                        "timing": timing,
                        "route": route,
                        "kbps": kbps,
                        **as_seconds(result),
                        "past_hour_s": max(0, result["finish_ns"] - 4 * CLOSE) / NS,
                        "clear": result["finish_ns"] <= 4 * CLOSE,
                    }
                )
    return cases


def stats(table, rates, continuous):
    return {
        "files": sum(r["files"] for r in table),
        "assigned_quarters": len(table),
        "measured_bytes": sum(r["measured_bytes"] for r in table),
        "measured_packed": sum(r["measured_packed"] for r in table),
        "zero_length": sum(r["zero_length"] for r in table),
        "receiver_generated": sum(r["receiver_files"] for r in table),
        "receiver_bytes": sum(r["receiver_bytes"] for r in table),
        "negative_lags": sum(r["negative_lags"] for r in table),
        "objects_already_late": sum(r["objects_already_late"] for r in table),
        "zero_cost_ceiling": sum(r["zero_cost_with_wait"] for r in table),
        "quarterly": {
            str(v): {
                route: {
                    "within": sum(
                        r["runs_in_time"]
                        for r in rates
                        if r["kbps"] == v and r["route"] == route
                    ),
                    "serial_within": sum(
                        r["serial_s"] <= 900
                        for r in rates
                        if r["kbps"] == v and r["route"] == route
                    ),
                    "ideal_within": sum(
                        r["ideal_s"] <= 900
                        for r in rates
                        if r["kbps"] == v and r["route"] == route
                    ),
                    "limiter": dict(
                        sorted(
                            Counter(
                                r["limiter"]
                                for r in rates
                                if r["kbps"] == v and r["route"] == route
                            ).items()
                        )
                    ),
                }
                for route in ("direct", "archive")
            }
            for v in RATES
        },
        "continuous": {
            str(v): {
                timing: {
                    route: sum(
                        r["clear"]
                        for r in continuous
                        if r["kbps"] == v
                        and r["route"] == route
                        and r["timing"] == timing
                    )
                    for route in ("direct", "archive")
                }
                for timing in ("ready", *DELAYS)
            }
            for v in RATES
        },
        "isolated_primary": {
            key: sum(r[key + "_s"] <= 900 for r in table)
            for key in (
                *ROUTES,
                "direct_nominal",
                "direct_modified",
                "archive_nominal",
                "archive_modified",
            )
        },
    }


def analyze(metadata, evidence):
    grouped = prepare(metadata, evidence)
    dates = {}
    table = []
    rates = []
    continuous = []
    raw = []
    proposed = []
    pressure = []
    histograms = []
    for day, parts in sorted(grouped.items()):
        slots = [parts[k] for k in sorted(parts)]
        histogram, spread = resample(slots)
        histograms.append(histogram)
        applied = 0
        statuses = []
        for label, rows, uncertainty in zip(sorted(parts), slots, spread, strict=True):
            detail, ratecases, nominal = measure_slot(day, label, rows, uncertainty)
            table.append(detail)
            rates.extend(ratecases)
            raw.append(nominal["direct"]["finish_ns"])
            proposed.append(nominal["archive"]["finish_ns"])
            applied += nominal["stress"]["finish_ns"]
            statuses.append(nominal["archive"]["finish_ns"] <= CLOSE)
        continuous.extend(hourclock(day, slots))
        pressure.append(applied)
        codes = Counter(r.filename[:4] for slot in slots for r in slot)
        dates[day] = {
            "direct_bytes": sum(x.raw for slot in slots for x in slot),
            "sites": len(codes),
            "partial_or_repeated_codes": sum(n != 4 for n in codes.values()),
            "stressed_s": applied / NS,
            "spare_stressed_s": (4 * CLOSE - applied) / NS,
            "clear": sum(statuses),
            "multiplicity": {str(h): n for h, n in sorted(histogram.items())},
        }
        print("Verified", day, len(codes), "station codes", flush=True)
    threshold = gate(
        sum(r["raw_bytes"] for r in table),
        sum(r["archive_bytes"] for r in table),
        raw,
        proposed,
        pressure,
    )
    summary = {
        "decision": threshold["decision"],
        "primary_kbps": PRIMARY,
        "independent_units": 0,
        "primary": threshold,
        "by_date": dates,
        "uncertainty": combine(histograms),
        "draws_per_hour": SEQUENCES,
        "metadata_sha256": sha(csv_bytes(metadata)),
        "basis_sha256": sha(formatted(evidence)),
        **stats(table, rates, continuous),
    }
    return {
        "basis.json": formatted(evidence),
        "by_quarter.csv": csv_bytes(table),
        "by_rate.csv": csv_bytes(rates),
        "continuous.csv": csv_bytes(continuous),
        "summary.json": formatted(summary),
    }


def main(args):
    start, cpu = time.monotonic(), time.process_time()
    metadata = restored()
    prior = args.australia or STUDY
    if (
        args.check
        and args.australia is None
        and not (prior / "measurements.jsonl").exists()
    ):
        data = read(OUT / "basis.json")
        print(
            "Checking the archived projection only. Provide --australia PATH to verify measurement identities."
        )
    else:
        data = basis(prior)
    results = analyze(metadata, data)
    require(time.monotonic() - start <= 3600, "Analysis ceiling")
    for target, blob in results.items():
        archive(OUT / target, blob, args.check)
    summary = json.loads(results["summary.json"])
    print(summary["decision"], summary["primary"])
    print(f"Wall {time.monotonic() - start:.3f}s CPU {time.process_time() - cpu:.3f}s")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--australia", type=Path)
    p.add_argument("--check", action="store_true")
    main(p.parse_args())

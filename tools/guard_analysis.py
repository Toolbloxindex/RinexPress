"""Score forecast errors separately from full-size dispatch and fidelity guarantees."""

import argparse
import csv
import json
from collections import Counter
from io import StringIO
from pathlib import Path

from guard import LIMIT, choose
from guard_compare import OUT, PINS, ROOT, cases, digest, identities, require


def bounded(original, candidate, extra=0):
    route = choose(original, candidate, compatible=True, verified=True, extra=extra)
    require(
        choose(original, candidate, compatible=False, verified=True, extra=extra)
        == "original",
        "Unknown decoder",
    )
    value = candidate + extra if route == "candidate" else original
    require(value == min(original, candidate + extra), "Size cap")
    return value


def detail(case, observed):
    s, methods = case["source"], case["methods"]
    require(
        observed["key"] == case["key"]
        and observed["prefix_bytes"] == min(LIMIT, s["published_bytes"])
        and observed["cpu_ns"] > 0
        and observed["elapsed_ns"] > 0
        and observed["source_sha256"] == s["source_sha256"]
        and observed["crx_sha256"] == s["crx_sha256"],
        "Probe identity",
    )
    source = s["published_bytes"]
    size = methods["rxp"]["bytes"]
    mixed = observed["declarations"]["category"] == "mixed"
    skip = source if mixed else size
    growth = size >= source
    row = {
        "key": case["key"],
        "site": s["site"],
        "date": s["group"],
        "subset": case["subset"],
        "deep": int(case["deep"]),
        "classification": observed["declarations"]["category"],
        "prefix_bytes": observed["prefix_bytes"],
        "prefix_cpu_ns": observed["cpu_ns"],
        "prefix_wall_ns": observed["elapsed_ns"],
        "flagged": int(mixed),
        "nonshrinking": int(growth),
        "miss": int(growth and not mixed),
        "lost_opportunity": int(mixed and not growth),
        "lost_tenth": int(mixed and size * 10 <= 9 * source),
        "original": source,
        "observation_min": case["reference"],
        "rxp": size,
        "pre_skip": skip,
        "post_check": bounded(source, size),
        "post_1024": bounded(source, size, 1024),
        "both": bounded(source, skip),
        "encode_cpu_s": methods["rxp"]["encoder_s"],
        "skipped_cpu_s": methods["rxp"]["encoder_s"] if mixed else 0,
    }
    for label in ("zstd9", "ppmd8"):
        cost = methods[label]
        row[label] = cost["bytes"]
        use = growth and cost["bytes"] < source
        row["fallback_" + label] = cost["bytes"] if use else row["post_check"]
        row[label + "_extra_encode_cpu_s"] = cost["encoder_s"] if growth else 0
        row[label + "_selected_decode_cpu_s"] = cost["decoder_s"] if use else 0
    full = methods.get("delivery", {}).get("bytes")
    row["delivery"] = full
    row["delivery_checked"] = bounded(source, full) if full else None
    row["delivery_checked_1024"] = bounded(source, full, 1024) if full else None
    return row


def compare(rows, policy, control):
    values = [(r[policy], r[control], r["key"]) for r in rows if r[policy] is not None]
    if not values:
        return None
    size = sum(x for x, _, _ in values)
    prior = sum(y for _, y, _ in values)
    largest, worst = max((x / y, key) for x, y, key in values)
    return {
        "assigned": len(values),
        "bytes": size,
        "control": prior,
        "saving": 1 - size / prior,
        "wins": sum(x < y for x, y, _ in values),
        "ties": sum(x == y for x, y, _ in values),
        "worst_ratio": largest,
        "worst_case": worst,
    }


def panel(rows):
    amounts = (
        "flagged",
        "nonshrinking",
        "miss",
        "lost_opportunity",
        "lost_tenth",
        "prefix_bytes",
        "prefix_cpu_ns",
        "prefix_wall_ns",
        "encode_cpu_s",
        "skipped_cpu_s",
        "zstd9_extra_encode_cpu_s",
        "zstd9_selected_decode_cpu_s",
        "ppmd8_extra_encode_cpu_s",
        "ppmd8_selected_decode_cpu_s",
    )
    report = {"assigned": len(rows)} | {k: sum(x[k] for x in rows) for k in amounts}
    policies = (
        "rxp",
        "pre_skip",
        "post_check",
        "post_1024",
        "both",
        "fallback_zstd9",
        "fallback_ppmd8",
        "delivery",
        "delivery_checked",
        "delivery_checked_1024",
    )
    report["policies"] = {
        name: {
            ref: compare(rows, name, ref)
            for ref in (
                ("original", "observation_min")
                if name.startswith("delivery")
                else ("original", "observation_min", "zstd9", "ppmd8")
            )
        }
        for name in policies
    }
    return report


def decide(rows):
    n = sum(r["nonshrinking"] for r in rows)
    hit = n - sum(r["miss"] for r in rows)
    harm = sum(r["lost_tenth"] for r in rows)
    require(
        all(
            r[k] is None or r[k] <= r["original"]
            for r in rows
            for k in (
                "post_check",
                "post_1024",
                "delivery_checked",
                "delivery_checked_1024",
            )
        ),
        "Bound violation",
    )
    return {
        "verdict": (
            "INCONCLUSIVE"
            if n < 3
            else "PROMISING"
            if hit * 10 >= n * 9 and harm == 0
            else "STOP"
        ),
        "nonshrinking": n,
        "caught": hit,
        "recall": hit / n if n else None,
        "misses": [r["key"] for r in rows if r["miss"]],
        "lost": [r["key"] for r in rows if r["lost_opportunity"]],
        "lost_tenth": [r["key"] for r in rows if r["lost_tenth"]],
        "bounds_checked": len(rows) + sum(r["delivery"] is not None for r in rows),
    }


def main(args):
    info = json.loads((OUT / "environment.json").read_bytes())
    require(
        info["pins"] == PINS
        and len(info["affinity"]) == 1
        and info["elapsed_s"] <= 1200,
        "Frozen receipts",
    )
    if args.check_source:
        require(info["tools"] == identities(), "Study sources")
    records = (OUT / "prefixes.jsonl").read_bytes()
    probes = [json.loads(v) for v in records.splitlines()]
    assignments = cases(args.rivals)
    rows = [detail(x, y) for x, y in zip(assignments, probes, strict=True)]
    summary = decide(rows)
    summary.update(
        prefixes_sha256=digest(records),
        environment_sha256=digest((OUT / "environment.json").read_bytes()),
        classifications=dict(Counter(r["classification"] for r in rows)),
        distinct=len({r["source_sha256"] for r in probes}),
    )
    groups = {
        name: [r for r in rows if r["subset"] == name]
        for name in sorted({r["subset"] for r in rows})
    }
    groups["all"] = rows
    groups["deep-dates"] = [r for r in groups["dates"] if r["deep"]]
    require(len(groups["deep-dates"]) == 24, "Deep panel")
    summary["panels"] = {k: panel(v) for k, v in groups.items()}
    text = StringIO()
    writer = csv.DictWriter(text, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    for name, value in (
        ("summary.json", json.dumps(summary, indent=2, sort_keys=True) + "\n"),
        ("by_case.csv", text.getvalue()),
    ):
        dest = OUT / name
        if args.check:
            require(dest.read_bytes() == value.encode(), name)
        else:
            with dest.open("xb") as file:
                file.write(value.encode())
    print(
        summary["verdict"],
        summary["nonshrinking"],
        summary["caught"],
        len(summary["lost_tenth"]),
        "verified bounds",
        summary["bounds_checked"],
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rivals", type=Path, default=ROOT / "studies/rivals")
    p.add_argument("--check", action="store_true")
    p.add_argument("--check-source", action="store_true")
    main(p.parse_args())

"""Read the locked file-level records and compute the preregistered checks."""

import argparse
import csv
import json
import math
import random
import statistics as stat
from collections import Counter, defaultdict
from pathlib import Path

from fetch import OUT, ROOT, load_list, write

PRIMARY = "BKG-daily"
EXTERNAL = "NSGI-daily"
GENERIC = ("gzip9", "xz6", "zstd9", "zstd19", "brotli9")
DIRECT = ("srnx", "scan")
STACKED = tuple("scan_" + k for k in GENERIC[1:])
ABLATIONS = ("no_common", "no_linear", "no_layout", "basic")
N_BOOT = 10000
SEED = 20261220


def insist(cond, reason):
    if not cond:
        raise ValueError(reason)


def pct(data, q):
    a = sorted(data)
    j = q * (len(a) - 1)
    lo = int(j)
    return a[lo] + (a[math.ceil(j)] - a[lo]) * (j - lo)


def boot(rows, field="gain", use_days=False):
    """Fixed-seed resampling of whole sites, optionally with an outer day resample."""
    rng = random.Random(SEED)
    byday = defaultdict(list)
    for r in rows:
        byday[r["group"] if use_days else "all"].append(r[field])
    groups = list(byday.values())
    med = []
    for _ in range(N_BOOT):
        sample = []
        chosen = rng.choices(groups, k=len(groups)) if use_days else groups
        for a in chosen:
            sample.extend(rng.choices(a, k=len(a)))
        med.append(stat.median(sample))
    return [pct(med, 0.025), pct(med, 0.975)]


def ratio(n, d):
    return (d - n) / d if d else None


def summarize(rows, with_ci=False):
    p = [q for q in rows if q["paired"]]
    summary = {
        "selected_with_data": len(rows),
        "paired": len(p),
        "excluded": [q["site"] for q in rows if not q["paired"]],
        "recipes": dict(Counter(q["recipe"] for q in rows)),
        "delivery_verified": sum(q["verified_delivery"] for q in rows),
        "gross_published": sum(q["published_bytes"] for q in rows),
        "gross_archived": sum(q["delivery_bytes"] for q in rows),
        "gross_crx": sum(q["crx_bytes"] for q in rows),
        "gross_payload_archived": sum(q["rxp_bytes"] for q in rows),
    }
    summary["delivery_aggregate_gain"] = ratio(
        summary["gross_archived"], summary["gross_published"]
    )
    if not p:
        return summary
    gains = [q["gain"] for q in p]
    summary.update(
        wins=sum(x > 0 for x in gains),
        median_gain=stat.median(gains),
        mean_gain=stat.mean(gains),
        q10_gain=pct(gains, 0.1),
        q90_gain=pct(gains, 0.9),
        worst=min(gains),
        worst_site=min(p, key=lambda q: q["gain"])["site"],
        best=max(gains),
        best_site=max(p, key=lambda q: q["gain"])["site"],
        oracle_choices=dict(Counter(q["best_method"] for q in p)),
    )
    for k in (
        "direct_gain",
        "generic_gain",
        "payload_v_published",
        "encode_MBps",
        "decode_MBps",
        "delivery_encode_MBps",
        "delivery_decode_MBps",
        "rxp_cpu",
        "scan_cpu",
        "cpu_ratio",
        "scan_decode_cpu",
        "rxp_decode_cpu",
        "srnx_cpu",
        "delivery_encode_cpu",
        "delivery_decode_cpu",
    ):
        summary["median_" + k] = stat.median(q[k] for q in p)
    summary["delivery_median_gain"] = stat.median(q["delivery_gain"] for q in rows)
    fields = [
        "rxp_bytes",
        "direct_bytes",
        "generic_bytes",
        "best_bytes",
        "delivery_bytes",
        "published_bytes",
        "crx_bytes",
        *ABLATIONS,
    ]
    sums = {k: sum(q[k] for q in p) for k in fields}
    summary["paired_sums"] = sums
    summary["aggregate_gain"] = ratio(sums["rxp_bytes"], sums["best_bytes"])
    summary["direct_aggregate_gain"] = ratio(sums["rxp_bytes"], sums["direct_bytes"])
    summary["generic_aggregate_gain"] = ratio(sums["rxp_bytes"], sums["generic_bytes"])
    summary["ablation_bytes_added"] = {
        k: sums[k] - sums["rxp_bytes"] for k in ABLATIONS
    }
    summary["ablation_helped_count"] = {
        k: sum(q[k] > q["rxp_bytes"] for q in p) for k in ABLATIONS
    }
    summary["aggregate_rxp_cpu"] = sum(q["rxp_cpu"] for q in p)
    summary["aggregate_scan_cpu"] = sum(q["scan_cpu"] for q in p)
    summary["warnings_in_reference"] = sum(q["reference_warnings"] > 0 for q in p)
    if with_ci:
        summary["site_median_ci95"] = boot(p)
        summary["day_site_median_ci95"] = boot(p, use_days=True)
        summary["direct_site_median_ci95"] = boot(p, field="direct_gain")
    return summary


def groups(rows, key):
    return {
        k: summarize([r for r in rows if r[key] == k])
        for k in sorted({r[key] for r in rows})
    }


def make_row(inp, entry):
    insist(
        inp["id"] == entry["id"]
        and inp["site"] == entry["site"]
        and entry["input_sha256"] == inp["source_sha256"],
        "Mismatched station",
    )
    m = entry["methods"]
    must_verify = ["rxp", "delivery", *GENERIC, *ABLATIONS]
    insist(all(m[k]["verified"] for k in must_verify), "Missing lossless check")
    ok = all(m[k]["verified"] for k in DIRECT)
    insist(entry["paired"] == ok, "Reference check mismatch")
    if ok:
        insist(all(m[k]["verified"] for k in STACKED), "Missing stacked comparator")
    sizes = {k: v["size"] for k, v in m.items() if v["verified"]}
    insist(
        all(type(v) is int and v > 0 for v in sizes.values()),
        "Invalid measurement size",
    )
    for k in sizes:
        for phase in ("encode", "decode"):
            stamp = m[k][phase]
            insist(
                all(
                    math.isfinite(stamp[f]) and stamp[f] >= 0
                    for f in ("cpu_s", "wall_s")
                )
                and stamp["wall_s"] > 0,
                "Invalid timing",
            )
    insist(
        all(0 < inp[k] for k in ("published_bytes", "crx_bytes")), "Invalid input size"
    )
    sizes["published"] = inp["published_bytes"]
    generic = min((*GENERIC, "published"), key=lambda k: sizes[k])
    direct = min(DIRECT, key=lambda k: sizes[k]) if ok else None
    best = min((generic, direct, *STACKED), key=lambda k: sizes[k]) if ok else None
    size = sizes["rxp"]
    r = {
        k: inp[k]
        for k in (
            "id",
            "cohort",
            "group",
            "site",
            "station",
            "receiver",
            "rinex",
            "published_bytes",
            "crx_bytes",
        )
    }
    r.update(
        family=inp["receiver"].split(" ")[0],
        paired=ok,
        verified_delivery=m["delivery"]["verified"],
        rxp_bytes=size,
        delivery_bytes=sizes["delivery"],
        recipe=m["delivery"]["recipe"],
        delivery_gain=ratio(sizes["delivery"], sizes["published"]),
        payload_v_published=ratio(size, sizes["published"]),
        best_method=best,
        best_bytes=sizes[best] if ok else None,
        gain=ratio(size, sizes[best]) if ok else None,
        direct_method=direct,
        direct_bytes=sizes[direct] if ok else None,
        direct_gain=ratio(size, sizes[direct]) if ok else None,
        generic_method=generic,
        generic_bytes=sizes[generic],
        generic_gain=ratio(size, sizes[generic]),
        reference_warnings=sum(
            m[k].get(stage, {}).get("warnings", 0)
            for k in DIRECT
            for stage in ("encoder", "decoder", "compare", "compare_restored")
        ),
        rxp_cpu=m["rxp"]["encode"]["cpu_s"],
        scan_cpu=m["scan"]["encode"]["cpu_s"],
        srnx_cpu=m["srnx"]["encode"]["cpu_s"],
        rxp_decode_cpu=m["rxp"]["decode"]["cpu_s"],
        scan_decode_cpu=m["scan"].get("decode", {}).get("cpu_s"),
        delivery_encode_cpu=m["delivery"]["encode"]["cpu_s"],
        delivery_decode_cpu=m["delivery"]["decode"]["cpu_s"],
        cpu_ratio=m["rxp"]["encode"]["cpu_s"]
        / max(1.0e-9, m["scan"]["encode"]["cpu_s"])
        if ok
        else None,
        elapsed_s=entry["total_wall_s"],
    )
    for k, prefix in [("rxp", ""), ("delivery", "delivery_")]:
        for op in ("encode", "decode"):
            r[prefix + op + "_MBps"] = r["crx_bytes"] * 1.0e-6 / m[k][op]["wall_s"]
    r.update({k: sizes[k] for k in ABLATIONS})
    return r


def report(rows, host, entries):
    cohorts = groups(rows, "cohort")
    for key in cohorts:
        part = [v for v in rows if v["cohort"] == key]
        cohorts[key] = summarize(part, True)
        cohorts[key]["families"] = groups(part, "family")
        cohorts[key]["by_date_or_hour"] = groups(part, "group")
    p = cohorts.get(PRIMARY, {"paired": 0})
    e = cohorts.get(EXTERNAL, {"paired": 0})
    days = p.get("by_date_or_hour", {})
    positive = sum(r.get("median_gain", 0) > 0 for r in days.values())
    coverage = (
        p["paired"] >= 88
        and e["paired"] >= 20
        and sum(r["paired"] > 0 for r in days.values()) == 12
    )
    checks = {}
    if coverage:
        checks = {
            "median_gain": p["median_gain"] >= 0.05,
            "wins": p["wins"] >= 0.80 * p["paired"],
            "day_site_ci": p["day_site_median_ci95"][0] > 0,
            "positive_days": positive >= 9,
            "direct_median": p["median_direct_gain"] >= 0.10,
            "median_encode": p["median_encode_MBps"] >= 5,
            "median_decode": p["median_decode_MBps"] >= 5,
            "encoder_cpu_median": p["median_rxp_cpu"] <= p["median_scan_cpu"],
            "source_savings_including_fallback": p["delivery_aggregate_gain"] >= 0.30,
            "byte_identity": all(r["verified_delivery"] for r in rows),
            "external_direct_median": e["median_direct_gain"] > 0,
            "external_generic_median": e["median_generic_gain"] >= 0.20,
        }
    totals = {}
    for q in entries:
        for name, method in q["methods"].items():
            if not method["verified"]:
                continue
            u = totals.setdefault(
                name, {"records": 0, "bytes": 0, "encode_s": 0, "decode_s": 0}
            )
            u["records"] += 1
            u["bytes"] += method["size"]
            u["encode_s"] += method["encode"]["cpu_s"]
            u["decode_s"] += method["decode"]["cpu_s"]
    prim = [r for r in rows if r["cohort"] == PRIMARY]
    largest = Counter(q["family"] for q in prim).most_common(1)[0][0] if prim else None
    robust = {
        "largest_family": largest,
        "without_it": summarize([q for q in prim if q["family"] != largest]),
        "without_warnings": summarize([q for q in prim if not q["reference_warnings"]]),
        "by_rinex_version": groups(prim, "rinex"),
        "year": {
            year: summarize([q for q in prim if q["group"][:4] == year])
            for year in ("2025", "2026")
        },
    }
    return {
        "records": len(rows),
        "unique_sites": len({r["site"] for r in rows}),
        "draws": N_BOOT,
        "seed": SEED,
        "positive_days": positive,
        "sufficient_pairs": coverage,
        "acceptance": checks,
        "all_gates_met": bool(coverage and all(checks.values())),
        "cohorts": cohorts,
        "descriptive_sensitivity": robust,
        "methods": totals,
        "host": host,
    }


def load_results(source):
    inputs = json.loads((OUT / "inputs.json").read_bytes())
    selection = load_list()
    insist(len(selection) == len(inputs), "Missing selection")
    for a, b in zip(selection, inputs, strict=True):
        insist(all(b[k] == v for k, v in a.items()), "Selection differs")
    valid = [r for r in inputs if "problem" not in r]
    insist(len({v["site"] for v in valid}) == len(valid), "Repeated site")
    insist(len({v["crx_sha256"] for v in valid}) == len(valid), "Duplicate payload")
    if (source / "measurements.jsonl").exists():
        entries = [
            json.loads(line)
            for line in (source / "measurements.jsonl").read_text().splitlines()
        ]
    else:
        entries = [
            json.loads((source / f"{r['id']:03d}.json").read_bytes()) for r in valid
        ]
    host = json.loads((source / "host.json").read_bytes())
    insist(all(q["fingerprint"] == host["fingerprint"] for q in entries), "Mixed runs")
    rows = [make_row(r, e) for r, e in zip(valid, entries, strict=True)]
    return rows, host, entries


def main(a):
    rows, host, entries = load_results(a.source)
    result = report(rows, host, entries)
    if a.check:
        expected = json.loads((OUT / "summary.json").read_bytes())
        insist(result == expected, "Published summary differs")
        print("Recomputed every gate and group exactly.")
        return
    a.out.mkdir(exist_ok=True, parents=True)
    write(a.out / "summary.json", result)
    write(a.out / "host.json", host)
    with (a.out / "measurements.jsonl").open("w", encoding="utf-8", newline="\n") as f:
        for record in entries:
            f.write(json.dumps(record, separators=(",", ":"), allow_nan=False) + "\n")
    with (a.out / "by_site.csv").open("w", encoding="utf-8", newline="") as f:
        out = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        out.writeheader()
        out.writerows(rows)
    print(result["acceptance"])
    for key, r in result["cohorts"].items():
        print(
            key,
            r["paired"],
            r.get("wins", 0),
            round(r["median_gain"] * 100, 3) if r["paired"] else None,
            r.get("day_site_median_ci95"),
            r["recipes"],
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, default=ROOT / "cache" / "scores-transfer")
    p.add_argument("--out", type=Path, default=ROOT / "build" / "analysis")
    p.add_argument("--check", action="store_true", help="verify committed summary")
    main(p.parse_args())

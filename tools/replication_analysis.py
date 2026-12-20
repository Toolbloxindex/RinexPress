"""Independent station/date replication. Deterministic analysis with no native dependencies."""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

from fetch import ROOT, sha
from replication_fetch import OUT, study

GENERIC = ("gzip9", "xz6", "zstd9", "zstd19", "brotli9")
DIRECT = ("srnx", "scan")
STACKED = tuple(a + "_" + b for a in DIRECT for b in GENERIC[1:])
SEED = 20261221
DRAWS = 10000


def demand(condition, msg):
    if not condition:
        raise ValueError(msg)


def gain(size, baseline):
    return (baseline - size) / baseline


def aggregate(rows, key, ref):
    return gain(sum(r[key] for r in rows), sum(r[ref] for r in rows))


def flatten(inp, entry):
    checks = [
        inp["id"] == entry["id"],
        inp["site"] == entry["site"],
        inp["source_sha256"] == entry["input_sha256"],
        inp["published_bytes"] > 0,
        inp["crx_bytes"] > 0,
        entry["attempt"] >= 1,
    ]
    demand(all(checks), "Input identity or receipt mismatch")
    m = entry["methods"]
    pair = all(m[k]["verified"] for k in DIRECT)
    demand(pair == entry["paired"], "Pairing mismatch")
    required = ("rxp", "delivery", *GENERIC)
    if pair:
        required += DIRECT + STACKED
    for key in required:
        method = m[key]
        demand(method["verified"] is True, "Unverified method")
        demand(type(method["size"]) is int and method["size"] > 0, "Invalid size")
        if key in DIRECT:
            for stage in ("encoder", "decoder", "compare", "compare_restored"):
                demand(method[stage]["status"] == 0, "Reference verification failed")
        for stage in ("encode", "decode"):
            stamp = method[stage]
            demand(
                all(
                    math.isfinite(stamp[f]) and stamp[f] >= 0
                    for f in ("cpu_s", "wall_s")
                )
                and stamp["wall_s"] > 0,
                "Invalid timing",
            )
    converted = entry["reference_input"] == "converted"
    if converted:
        demand(
            "direct_attempt" in entry
            and not all(entry["direct_attempt"][k]["verified"] for k in DIRECT),
            "Missing raw failure",
        )
        demand(entry["conversion"]["satellite_lines"] > 0, "Missing conversion counts")
    sizes = {k: m[k]["size"] for k in required}
    sizes["published"] = inp["published_bytes"]
    common = min((*GENERIC, "published"), key=sizes.get)
    direct = min(DIRECT, key=sizes.get) if pair else None
    best = min((common, direct, *STACKED), key=sizes.get) if pair else None
    rxp, delivery = sizes["rxp"], sizes["delivery"]
    c = {
        k: inp[k]
        for k in (
            "id",
            "cohort",
            "group",
            "site",
            "station",
            "receiver",
            "rinex",
            "crx_bytes",
            "published_bytes",
        )
    }
    c.update(
        family=inp["receiver"].split(" ")[0] or "UNKNOWN",
        year=inp["group"][:4],
        country=inp["station"][-3:],
        source_type=inp["url"].rsplit("/", 1)[1][10],
        paired=pair,
        direct_input=pair and not converted,
        converted=converted,
        spaces_repaired=entry.get("conversion", {}).get("normalized"),
        warnings=sum(
            m[k].get(stage, {}).get("warnings", 0)
            for k in DIRECT
            for stage in ("encoder", "decoder", "compare", "compare_restored")
        ),
        attempt=entry["attempt"],
        recipe=m["delivery"]["recipe"],
        rxp_bytes=rxp,
        delivery_bytes=delivery,
        delivery_gain=gain(delivery, sizes["published"]),
        generic_method=common,
        generic_bytes=sizes[common],
        generic_gain=gain(rxp, sizes[common]),
        direct_method=direct,
        direct_bytes=sizes[direct] if pair else None,
        direct_gain=gain(rxp, sizes[direct]) if pair else None,
        best_method=best,
        best_bytes=sizes[best] if pair else None,
        gain=gain(rxp, sizes[best]) if pair else None,
        exact_vs_best=gain(delivery, sizes[best]) if pair else None,
        cpu_ratio=m["delivery"]["encode"]["cpu_s"]
        / max(1e-9, m["scan"]["encode"]["cpu_s"])
        if pair
        else None,
        total_cpu_s=entry["total_cpu_s"],
        total_wall_s=entry["total_wall_s"],
    )
    for k in ("rxp", "delivery", "srnx", "scan"):
        for stage in ("encode", "decode"):
            c[k + "_" + stage + "_cpu_s"] = m[k].get(stage, {}).get("cpu_s")
    for k in ("rxp", "delivery"):
        for stage in ("encode", "decode"):
            c[k + "_" + stage + "_MBps"] = (
                inp["crx_bytes"] * 1e-6 / m[k][stage]["wall_s"]
            )
    return c


def bounds(samples):
    values = sorted(samples)

    def percentile(q):
        pos = q * (len(values) - 1)
        lo = int(pos)
        return values[lo] + (pos - lo) * (values[math.ceil(pos)] - values[lo])

    return [percentile(0.025), percentile(0.975)]


def intervals(rows, field, nested=True, draws=DRAWS):
    rng = random.Random(SEED)
    by_day = defaultdict(list)
    for r in rows:
        day = r["group"] if nested else "all"
        by_day[day].append(
            (r["delivery_bytes"], r["published_bytes"])
            if field == "volume"
            else r[field]
        )
    groups = list(by_day.values())
    samples = []
    for _ in range(draws):
        sample = []
        for g in rng.choices(groups, k=len(groups)) if nested else groups:
            sample.extend(rng.choices(g, k=len(g)))
        if field == "volume":
            x, y = zip(*sample, strict=True)
            samples.append(gain(sum(x), sum(y)))
        else:
            samples.append(median(sample))
    return bounds(samples)


def group_summary(rows):
    if not rows:
        return {"sites": 0, "paired": 0, "matched": 0}
    p = [r for r in rows if r["paired"]]
    result = {
        "sites": len(rows),
        "paired": len(p),
        "raw_pairs": sum(r["direct_input"] for r in rows),
        "matched": sum(r["recipe"] != "stored" for r in rows),
        "recipes": dict(Counter(r["recipe"] for r in rows)),
        "published": sum(r["published_bytes"] for r in rows),
        "delivery": sum(r["delivery_bytes"] for r in rows),
        "crx": sum(r["crx_bytes"] for r in rows),
        "payload": sum(r["rxp_bytes"] for r in rows),
        "aggregate_delivery_gain": aggregate(rows, "delivery_bytes", "published_bytes"),
        "median_delivery_gain": median(r["delivery_gain"] for r in rows),
        "generic_all": median(r["generic_gain"] for r in rows),
        "cpu_s": sum(r["total_cpu_s"] for r in rows),
        "worker_s": sum(r["total_wall_s"] for r in rows),
    }
    if not p:
        return result
    for k in (
        "exact_vs_best",
        "gain",
        "direct_gain",
        "generic_gain",
        "cpu_ratio",
        "rxp_encode_MBps",
        "rxp_decode_MBps",
        "delivery_encode_MBps",
        "delivery_decode_MBps",
        *[
            k + "_" + s + "_cpu_s"
            for k in ("rxp", "delivery", "srnx", "scan")
            for s in ("encode", "decode")
        ],
    ):
        result["median_" + k] = median(r[k] for r in p)
    result.update(
        exact_wins=sum(r["exact_vs_best"] > 0 for r in p),
        payload_wins=sum(r["gain"] > 0 for r in p),
        aggregate_exact_vs_best=aggregate(p, "delivery_bytes", "best_bytes"),
        aggregate_payload_vs_best=aggregate(p, "rxp_bytes", "best_bytes"),
        paired_sums={
            k: sum(r[k] for r in p)
            for k in (
                "published_bytes",
                "delivery_bytes",
                "rxp_bytes",
                "generic_bytes",
                "direct_bytes",
                "best_bytes",
            )
        },
        worst=min(p, key=lambda r: r["exact_vs_best"])["site"],
        worst_exact_gain=min(r["exact_vs_best"] for r in p),
        worst_payload_gain=min(r["gain"] for r in p),
        best_choices=dict(Counter(r["best_method"] for r in p)),
    )
    return result


def detail(rows, draws=DRAWS):
    result = group_summary(rows)
    p = [r for r in rows if r["paired"]]
    result["unpaired"] = [r["site"] for r in rows if not r["paired"]]
    result["converted"] = [r["site"] for r in rows if r["converted"]]
    for field in ("group", "family", "year", "source_type", "rinex"):
        result["by_" + field] = {
            k: group_summary([r for r in rows if r[field] == k])
            for k in sorted({r[field] for r in rows})
        }
    result["sensitivity_original_input"] = group_summary(
        [r for r in p if r["direct_input"]]
    )
    result["sensitivity_first_attempt"] = group_summary(
        [r for r in rows if r["attempt"] == 1]
    )
    if not p:
        return result
    result["ci95_aggregate_delivery"] = intervals(rows, "volume", draws=draws)
    result["ci95_median_exact"] = intervals(p, "exact_vs_best", draws=draws)
    result["ci95_median_payload"] = intervals(p, "gain", draws=draws)
    result["ci95_sites_exact"] = intervals(p, "exact_vs_best", False, draws=draws)
    result["positive_dates"] = sum(
        d.get("median_exact_vs_best", 0) > 0 for d in result["by_group"].values()
    )
    return result


def report(rows, draws=DRAWS):
    demand(len(rows) == len({r["site"] for r in rows}), "Duplicate site")
    groups = {
        k: detail([r for r in rows if r["cohort"] == k], draws) for k in ("BKG", "GA")
    }
    b, e = groups["BKG"], groups["GA"]
    coverage = (
        b["sites"] >= 140
        and e["sites"] >= 44
        and b["paired"] >= 132
        and e["paired"] >= 40
        and b["raw_pairs"] >= 120
        and sum(v["paired"] > 0 for v in b["by_group"].values()) == 18
        and sum(v["paired"] > 0 for v in e["by_group"].values()) == 6
    )
    gates = {}
    if coverage:
        gates = {
            "archive_reduction": b["aggregate_delivery_gain"] >= 0.45,
            "archive_lower_bound": b["ci95_aggregate_delivery"][0] > 0.35,
            "archive_recipe": b["matched"] >= 0.85 * b["sites"],
            "archive_vs_best": b["median_exact_vs_best"] >= 0.05,
            "archive_vs_best_lower_bound": b["ci95_median_exact"][0] > 0,
            "archive_vs_best_volume": b["aggregate_exact_vs_best"] > 0,
            "archive_wins_over_all_acquired": b["exact_wins"] >= 0.8 * b["sites"],
            "positive_dates": b["positive_dates"] >= 13,
            "payload_vs_direct": b["median_direct_gain"] >= 0.10,
            "payload_encode": b["median_rxp_encode_MBps"] >= 5,
            "payload_decode": b["median_rxp_decode_MBps"] >= 5,
            "archive_cpu_vs_scan": b["median_cpu_ratio"] <= 1,
            "external_payload_vs_best": e["median_gain"] > 0,
            "external_payload_vs_direct": e["median_direct_gain"] > 0,
            "external_payload_vs_generic": e["median_generic_gain"] >= 0.20,
        }
    return {
        "sites": len(rows),
        "sufficient_coverage": coverage,
        "acceptance": gates,
        "all_gates_met": coverage and all(gates.values()),
        "groups": groups,
        "seed": SEED,
        "draws": draws,
    }


def render(rows, host, entries, result):
    import io

    records = "".join(
        json.dumps(r, separators=(",", ":"), allow_nan=False) + "\n" for r in entries
    )
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)

    def dump(data):
        return json.dumps(data, indent=2, allow_nan=False, ensure_ascii=True) + "\n"

    return {
        "by_site.csv": out.getvalue(),
        "measurements.jsonl": records,
        "host.json": dump(host),
        "summary.json": dump(result),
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
        and host["mode"] == "replication",
        "Unrecognized host record",
    )
    demand(all(r["fingerprint"] == fp for r in entries), "Mixed configurations")
    rows = [flatten(x, y) for x, y in zip(valid, entries, strict=True)]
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
    p.add_argument("--source", type=Path, default=ROOT / "cache/scores-replication")
    p.add_argument("--out", type=Path, default=OUT)
    p.add_argument("--check", action="store_true")
    main(p.parse_args())

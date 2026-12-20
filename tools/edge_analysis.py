"""Recompute the rare-format and control gates using only saved measurements."""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import random
from collections import Counter, defaultdict
from statistics import median

from edge_fetch import study
from edge_select import OUT, ROOT
from fetch import sha


def demand(cond, label):
    if not cond:
        raise ValueError(label)


def gain(ref, new):
    return (ref - new) / ref


def interval(rows, field):
    grouped = defaultdict(list)
    for r in rows:
        grouped[r["group"]].append(r[field])
    rng = random.Random(4231)
    groups = list(grouped.values())
    boot = []
    for _ in range(10000):
        sample = []
        for g in rng.choices(groups, k=len(groups)):
            sample.extend(rng.choices(g, k=len(g)))
        boot.append(median(sample))
    boot.sort()
    return [boot[249], boot[9749]]


def summarize(rows, a, b):
    if not rows:
        return {"n": 0, "dates": 0}
    x, y = "bytes" + str(a), "bytes" + str(b)
    field = f"gain{b}_vs_{a}"
    cpu = lambda mode: sum(
        r[t + "_cpu_" + str(mode)] for t in ("encode", "decode") for r in rows
    )
    first, second = sum(r[x] for r in rows), sum(r[y] for r in rows)
    best = max(rows, key=lambda r: r[field])
    worst = min(rows, key=lambda r: r[field])
    return {
        "n": len(rows),
        "dates": len({r["group"] for r in rows}),
        "old_mode": a,
        "new_mode": b,
        "before": first,
        "after": second,
        "aggregate": gain(first, second),
        "median": median(r[field] for r in rows),
        "ci95": interval(rows, field),
        "wins": sum(r[y] < r[x] for r in rows),
        "ties": sum(r[y] == r[x] for r in rows),
        "old_cpu": cpu(a),
        "new_cpu": cpu(b),
        "cpu_ratio": cpu(b) / cpu(a) if cpu(a) else None,
        "best": [best["site"], best[field]],
        "worst": [worst["site"], worst[field]],
        "families": dict(Counter(r["receiver"].split()[0] for r in rows)),
        "sources": dict(Counter(r["cohort"] for r in rows)),
    }


def assess(klass, selected, rows):
    a, b = {
        "padded": (128, 129),
        "zeros": (127, 128),
        "ordinary": (127, 129),
        "both": (127, 129),
    }[klass]
    d = summarize(rows, a, b)
    d["selected"] = selected
    if klass == "both":
        d["decision"] = "DESCRIPTIVE"
        return d
    control = klass == "ordinary"
    if (
        d["n"] < (32 if control else 6)
        or d["n"] < 0.9 * selected
        or (not control and d["dates"] < 2)
    ):
        d["decision"] = "INCONCLUSIVE"
    else:
        if control:
            ok = (
                d["aggregate"] >= -0.0005
                and d["worst"][1] >= -0.005
                and d["cpu_ratio"] <= 1.6
            )
        else:
            ok = d["median"] >= 0.1 and d["ci95"][0] > 0 and d["wins"] >= 0.8 * d["n"]
        d["decision"] = "PASS" if ok else "STOP"
    return d


def checks():
    rows = [
        {
            "site": str(i),
            "group": str(i % 2),
            "receiver": "TEST",
            "cohort": "SYN",
            "bytes128": 10000,
            "bytes127": 10000,
            "bytes129": 8000,
            "gain129_vs_128": 0.2,
            "gain129_vs_127": 0.2,
            "encode_cpu_129": 1,
            "decode_cpu_129": 1,
            "encode_cpu_128": 1,
            "decode_cpu_128": 1,
            "encode_cpu_127": 1,
            "decode_cpu_127": 1,
        }
        for i in range(32)
    ]
    demand(assess("padded", 32, rows)["decision"] == "PASS", "gate positive")
    demand(assess("padded", 32, rows[:5])["decision"] == "INCONCLUSIVE", "coverage")
    demand(assess("padded", 32, rows[:20])["decision"] == "INCONCLUSIVE", "missing")
    rows[0].update(bytes129=10100, gain129_vs_127=-0.01)
    demand(assess("ordinary", 32, rows)["decision"] == "STOP", "control tail")


def verify_rows(raw, measurements, secondary=False):
    items = [r for r in raw if "problem" not in r]
    demand(
        len(items)
        == len({r["site"] for r in items})
        == len({r["source_sha256"] for r in items}),
        "duplicates",
    )
    rows = []
    modes = [127, 129] if secondary else [127, 128, 129]
    for r, m in zip(items, measurements, strict=True):
        demand(
            r["source_sha256"] == m["source_sha256"] and r["id"] == m["id"],
            "misaligned station",
        )
        demand(
            m["exact"] == len(modes)
            and m["codec"]
            == "e431f01f0907c7396f47ffc93bfe21bb5722eec9dbf2899d1ce37bef0c34288d",
            "unexpected build or count",
        )
        for a in map(str, modes):
            demand(type(m["bytes" + a]) is int and m["bytes" + a] > 88, "size")
            demand(len(m["archive_sha256_" + a]) == 64, "archive digest")
            for stage in ["encode", "decode"]:
                cpu = m[stage + "_cpu_" + a]
                demand(math.isfinite(cpu) and cpu >= 0, "CPU time")
        row = {
            k: r[k]
            for k in ("id", "site", "group", "cohort", "receiver", "rinex", "crx_bytes")
        }
        row["category"] = r.get("category", "secondary")
        row.update(m)
        for i, b in enumerate(modes):
            for a in modes[:i]:
                row[f"gain{b}_vs_{a}"] = gain(
                    row["bytes" + str(a)], row["bytes" + str(b)]
                )
        rows.append(row)
    return rows


def compute(raw, measured, secondary):
    rows = verify_rows(raw, measured, secondary)
    if secondary:
        decision = {}
        for cohort in ["BKG", "GA"]:
            sub = [r for r in rows if r["cohort"] == cohort]
            d = summarize(sub, 127, 129)
            d["decision"] = "PASS" if d["aggregate"] >= -0.001 else "STOP"
            decision[cohort] = d
        return rows, {"secondary": decision}
    prefixes = json.loads((OUT / "prefixes.json").read_bytes())
    summary = {
        "screened": len(prefixes),
        "screen_counts": dict(Counter(r["category"] for r in prefixes)),
        "prefix_bytes": sum(r["read_bytes"] for r in prefixes),
        "selected": len(raw),
        "acquired": len(rows),
        "source_bytes": sum(r.get("published_bytes", 0) for r in raw),
        "payload_bytes": sum(r["crx_bytes"] for r in rows),
        "verified": len(rows) * 3,
    }
    details = {}
    for cat in ("padded", "zeros", "ordinary", "both"):
        details[cat] = assess(
            cat,
            sum(r["category"] == cat for r in raw),
            [r for r in rows if r["category"] == cat],
        )
    summary["strata"] = details
    statuses = {r["decision"] for r in details.values()}
    summary["decision"] = (
        "STOP"
        if "STOP" in statuses
        else "INCONCLUSIVE"
        if "INCONCLUSIVE" in statuses
        else "PASS"
    )
    return rows, summary


def main(args):
    checks()
    if args.selftest:
        print("Positive, sparse, missing and ordinary-tail controls passed")
        return
    sub = "replication" if args.secondary else "edges"
    tag = "secondary_" if args.secondary else ""
    if not args.secondary:
        study()
    raw = json.loads((ROOT / "studies" / sub / "inputs.json").read_bytes())

    def file(name):
        return OUT / (tag + name)

    if args.check:
        measured = [
            json.loads(line)
            for line in file("measurements.jsonl").read_bytes().splitlines()
        ]
    else:
        folder = ROOT / "cache" / ("scores-edges-" + sub)
        measured = [
            json.loads((folder / f"{r['id']:03d}.json").read_bytes())
            for r in raw
            if "problem" not in r
        ]
    rows, d = compute(raw, measured, args.secondary)
    csvbuf = io.StringIO(newline="")
    writer = csv.DictWriter(csvbuf, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    out = {
        "by_site.csv": csvbuf.getvalue(),
        "summary.json": json.dumps(d, indent=2, allow_nan=False) + "\n",
        "measurements.jsonl": "".join(
            json.dumps(r, separators=(",", ":"), allow_nan=False) + "\n"
            for r in measured
        ),
    }
    for name, value in out.items():
        dest = file(name)
        if args.check:
            demand(dest.read_bytes() == value.encode(), name + " differs")
        else:
            dest.write_bytes(value.encode())
    print(
        d.get("decision", "SECONDARY"),
        len(rows),
        "sites",
        sha(file("summary.json").read_bytes()),
    )
    for k, v in d.get("strata", d.get("secondary", {})).items():
        print(
            k,
            {
                j: v.get(j)
                for j in (
                    "n",
                    "decision",
                    "median",
                    "ci95",
                    "aggregate",
                    "wins",
                    "worst",
                    "cpu_ratio",
                )
            },
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    p.add_argument("--secondary", action="store_true")
    p.add_argument("--selftest", action="store_true")
    main(p.parse_args())

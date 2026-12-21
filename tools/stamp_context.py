"""Post hoc context only. Parse a colon-form UTC label without replacing the gate."""

import argparse
import json
import re
from collections import defaultdict
from datetime import UTC, datetime

from stamp_analysis import elapsed, interval, spread
from stamp_clock import candidates, close_epoch, require
from stamp_compare import OUT, digest

EXTRA = re.compile(r"[0-9]{8} [0-9]{2}:[0-9]{2}:[0-9]{2}UTC")
ROUTES = (
    "none",
    "canonical",
    "colon_or_canonical",
    "compact_as_utc",
    "gzip",
    "aligned_if_utc",
    "s3",
)


def additional(x, close):
    if not x or x.get("count") != 1 or x.get("state") != "unparsed":
        return None
    if not EXTRA.fullmatch(x["label"]):
        return None
    try:
        instant = datetime.strptime(x["label"], "%Y%m%d %H:%M:%SUTC").replace(
            tzinfo=UTC
        )
    except ValueError:
        return None
    return int(instant.timestamp()) - close


def labels(entry):
    end = close_epoch(entry["date"], entry["slot"])
    times = candidates(entry, end)
    extra = additional(entry["rnx"], end)
    clocks = {
        "canonical": times.get("generation"),
        "colon_or_canonical": times.get("generation")
        or ((extra, 1) if extra is not None else None),
        "compact_as_utc": times.get("conversion_as_utc"),
        "gzip": times.get("mtime"),
        "s3": times.get("modified"),
    }
    t, u = clocks["compact_as_utc"], clocks["gzip"]
    gap = u[0] - t[0] if u and t else None
    within = gap is not None and 0 <= gap < t[1]
    clocks["aligned_if_utc"] = u if within else None
    return clocks, extra, gap, within


def times(entries):
    clocks = [labels(x) for x in entries]
    known = [
        m["colon_or_canonical"] for m, e, g, w in clocks if m["colon_or_canonical"]
    ]
    report = {
        "admitted": len(entries),
        "known_programs": len(known),
        "extra_labels": sum(z is not None for t, z, g, w in clocks),
        "program_s": spread([a[0] for a in known]),
        "program_lower_300": sum(a[0] - 2 >= 300 for a in known),
        "gzip_minus_compact_as_utc_s": spread([g for t, z, g, w in clocks]),
        "gzip_inside_compact_bin": sum(w for t, z, g, w in clocks),
    }
    for stage in ("compact_as_utc", "gzip", "s3"):
        pairs = [
            (t["colon_or_canonical"], t[stage])
            for t, z, g, w in clocks
            if t["colon_or_canonical"] and t[stage]
        ]
        report["program_to_" + stage] = {
            "elapsed_s": spread([b[0] - a[0] for a, b in pairs]),
            "earlier": sum(b[0] + b[1] + 4 < a[0] for a, b in pairs),
            "over_1h": sum(b[0] - a[0] - a[1] - 4 > 3600 for a, b in pairs),
        }
    return report


def transfer(entries):
    """Report only known markers per route. Preserve missingness separately."""
    values = {name: [] for name in ROUTES}
    for x in entries:
        t, _extra, _gap, _same = labels(x)
        ref = x["earlier"]
        age = 900 - ref["last_ticks"] / 1e7
        original = age + 15 + x["published_bytes"] * 8 / 16500
        packed = elapsed(ref)
        require(packed <= 300, "Earlier primary decision")
        for mode, item in {"none": (0, 0), **t}.items():
            if item is None:
                continue
            values[mode].append((age, original, packed, item))
    result = {}
    for mode, cases in values.items():
        tab = {"known": len(cases), "unknown": len(entries) - len(cases)}
        for widen in (0, 60):
            for side, index in (("lower", 0), ("upper", 1)):
                trials = [
                    (
                        age,
                        direct,
                        pack,
                        interval(marker, widen)[index] if mode != "none" else 0,
                    )
                    for age, direct, pack, marker in cases
                ]
                tab[f"{side}_{widen}"] = {
                    "zero_cost_ceiling": sum(a + w <= 300 for a, d, p, w in trials),
                    "direct": sum(d + w <= 300 for a, d, p, w in trials),
                    "delivery": sum(p + w <= 300 for a, d, p, w in trials),
                }
        result[mode] = tab
    return result


def selftest():
    item = {
        "rnx": {"count": 1, "state": "unparsed", "label": "20261221 10:37:05UTC"},
        "date": "2026355",
        "slot": "1000",
        "gzip_mtime": None,
        "crx": {"state": "missing"},
    }
    check = labels(item)
    require(
        check[1] == 1325 and check[0]["colon_or_canonical"] == (1325, 1), "Colon label"
    )
    for value in (
        "20261221 10:37:05LCL",
        "20261221 10:37:05 UTC",
        "20260231 10:37:05UTC",
    ):
        require(
            additional(item["rnx"] | {"label": value}, 0) is None, "Invalid feedback"
        )
    item.update(
        gzip_mtime=100, crx={"state": "unzoned", "nominal": 41, "resolution": 60}
    )
    require(labels(item)[3], "Last included second")
    item["gzip_mtime"] = 101
    require(not labels(item)[3], "Exclusive end")


def analyze(check):
    data = (OUT / "labels.jsonl").read_bytes()
    old = json.loads((OUT / "summary.json").read_bytes())
    require(
        old["labels_sha256"] == digest(data) and old["verdict"] == "INCONCLUSIVE",
        "Primary decision",
    )
    observations = [json.loads(line) for line in data.splitlines()]
    cohort, program = defaultdict(list), defaultdict(list)
    for x in observations:
        if x["issue"] is not None:
            continue
        require(not x.get("header_error"), "Header absence")
        cohort[x["cohort"]].append(x)
        program[x["cohort"] + "/" + x["rnx"]["program"]].append(x)
    main = cohort["quarter-fresh"]
    by_site = defaultdict(list)
    for x in main:
        by_site[x["site"]].append(x)
    output = {
        "primary_decision": old["verdict"],
        "labels_sha256": digest(data),
        "by_cohort": {k: times(v) for k, v in cohort.items()},
        "by_program": {k: times(v) for k, v in program.items()},
        "current_french": transfer(main),
        "current_french_by_site": {
            k: {"markers": times(v), "conditional": transfer(v)}
            for k, v in by_site.items()
        },
    }
    content = (json.dumps(output, indent=2, sort_keys=True) + "\n").encode()
    file = OUT / "posthoc.json"
    if check:
        require(file.read_bytes() == content, "Supplement changed")
    else:
        with file.open("xb") as writer:
            writer.write(content)
    for k, item in output["current_french"].items():
        print(k, item["known"], item["lower_0"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    p.add_argument("--self-test", action="store_true")
    args = p.parse_args()
    selftest()
    if not args.self_test:
        analyze(args.check)

"""Join the original producer timings to prior label evidence, without any downloads."""

import argparse
import csv
import json
import re
from collections import Counter
from datetime import UTC, datetime
from io import StringIO
from pathlib import Path

from early_analysis import validate
from early_compare import OUT, digest, prior, require
from early_model import CLOSE, LIMIT, NS, RESERVE, baseline, schedule, wire

STAMPS = "eeacaa9e0f40c78ad01a58a5600a9a967ce7bf4bfa3d8b02e636cf36d1cbf61d"
RATE = 16_500
LABELS = OUT / "finalization-labels.csv"
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".upper().split()
PRODUCTS = ("direct", "delivery", "held_120", "held_900", "body_120", "body_900")
SCENARIOS = (
    "ready",
    "wait30",
    "wait60",
    "wait120",
    "program",
    "conversion",
    "gzip",
    "gzip_minus60",
)


def form(rows):
    buf = StringIO()
    file = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
    file.writeheader()
    file.writerows(rows)
    return buf.getvalue().encode()


def save(path, data, check):
    if check or path.exists():
        require(path.read_bytes() == data, "Evidence differs " + path.name)
    else:
        with path.open("xb") as file:
            file.write(data)


def selected(source):
    data = source.read_bytes()
    require(digest(data) == STAMPS, "Recorded labels changed")
    labels = [json.loads(v) for v in data.splitlines()]
    result = []
    for v in labels:
        if v["cohort"] != "quarter-fresh":
            continue
        require(
            v["rnx"]["count"] == v["crx"]["count"] == 1
            and v["gzip_mtime"]
            and v["crx"]["state"] == "unzoned"
            and v["crx"]["resolution"] == 60,
            "Label state",
        )
        result.append(
            {
                "id": v["id"],
                "site": v["site"],
                "date": v["date"],
                "slot": v["slot"],
                "source_sha256": v["gzip_sha256"],
                "crx_sha256": v["text_sha256"],
                "program": v["rnx"]["label"],
                "compact": v["crx"]["label"],
                "mtime": v["gzip_mtime"],
            }
        )
    require(len(result) == 528, "Projection")
    return form(result)


def date(text, pattern):
    return int(datetime.strptime(text, pattern).replace(tzinfo=UTC).timestamp())


def wait_cases(v):
    close = date(v["date"] + v["slot"], "%Y%j%H%M") + 900
    p = v["program"]
    instant = date(p, "%Y%m%d %H:%M:%SUTC" if ":" in p else "%Y%m%d %H%M%S UTC")
    parts = re.fullmatch(r"(\d+)-([A-Za-z]{3})-(\d{2}) +(\d+):(\d{2})", v["compact"])
    require(parts, "Unexpected compact label")
    day, month, y, h, m = parts.groups()
    conversion = int(
        datetime(
            2000 + int(y),
            MONTHS.index(month.upper()) + 1,
            int(day),
            int(h),
            int(m),
            tzinfo=UTC,
        ).timestamp()
    )
    saved = int(v["mtime"])
    require(0 <= saved - conversion < 60, "Clock alignment")
    return {
        "ready": 0,
        "wait30": 30,
        "wait60": 60,
        "wait120": 120,
        "program": max(0, instant - close - 2),
        "conversion": max(0, conversion - close - 2),
        "gzip": max(0, saved - close - 2),
        "gzip_minus60": max(0, saved - close - 62),
    }


def material(path, check, pairs):
    if path:
        save(LABELS, selected(path), check)
    labels = list(csv.DictReader(StringIO(LABELS.read_text())))
    for v, (entry, _) in zip(labels, pairs, strict=True):
        require(
            int(v["id"]) == entry["id"]
            and v["date"] == entry["group"]
            and all(
                v[k] == entry[k]
                for k in ("site", "slot", "source_sha256", "crx_sha256")
            ),
            "Stamp assignment",
        )
        require(tuple(wait_cases(v)) == SCENARIOS, "Scenario order")
    return labels


def remaining(route):
    # The longest path from a postponed release to final recovery. The first
    # closing job starts the delayed producer chain, whose durations are positive.
    jobs = route["jobs"]
    start = next(i for i, j in enumerate(jobs) if j["close"])
    require(all(j["close"] for j in jobs[start:]), "Close order")
    cpu = link = 0
    for job in jobs[start:]:
        cpu += 5 * job["sender_ns"]
        link = max(link, cpu) + wire(job["wire_bytes"], RATE)
    return link + route["receiver_ns"] + RESERVE


def cap(route, lead, deadline):
    if not route or route.get("failure"):
        return None
    earliest = schedule(route, RATE, 0).finish(lead * NS)
    if earliest > deadline:
        return None
    value = deadline - CLOSE - remaining(route)
    require(value >= 0, "Delayed critical path")
    return value


def margin(whole, deadline):
    return deadline - whole if whole <= deadline else None


def build(assignment, measurement, label):
    r, p = assignment
    validate(r, p, measurement)
    end = p["clock"]["last_ticks"] * 100 + LIMIT
    caps = {name: margin(t, end) for name, t in baseline(p, RATE).items()}
    for mode in ("held", "body"):
        for lead in (120, 900):
            route = measurement["routes"].get(mode)
            caps[f"{mode}_{lead}"] = cap(route, lead, end)
    require(tuple(caps) == PRODUCTS, "Candidate order")
    row = dict(
        id=r["id"],
        site=r["site"],
        date=r["group"],
        slot=r["slot"],
        instant_ns=end - CLOSE,
        **{k + "_ns": v for k, v in caps.items()},
        **{k + "_s": v for k, v in wait_cases(label).items()},
    )
    return row


def reached(r, kind, delay):
    value = r[kind + "_ns"]
    return value is not None and value >= r[delay + "_s"] * NS


def panel(rows):
    summaries = []
    for delay in SCENARIOS:
        for route in ("instant",) + PRODUCTS:
            by_site = Counter(row["site"] for row in rows if reached(row, route, delay))
            summaries.append(
                {
                    "wait": delay,
                    "product": route,
                    "on_time": sum(by_site.values()),
                    "sites_44": sum(x >= 44 for x in by_site.values()),
                    "by_site": {
                        s: by_site[s] for s in sorted({v["site"] for v in rows})
                    },
                }
            )
    return summaries


def main(args):
    groups = prior()
    labels = material(args.stamps, args.check, groups)
    if args.pin:
        print("Matched", len(labels), "header and payload identities")
        return
    original = (OUT / "measurements.jsonl").read_bytes()
    records = [json.loads(line) for line in original.splitlines()]
    summary = json.loads((OUT / "summary.json").read_bytes())
    require(summary["measurements_sha256"] == digest(original), "Original measurements")
    rows = [build(a, b, c) for a, b, c in zip(groups, records, labels, strict=True)]
    totals = panel(rows)
    report = {
        "aligned_labels": len(labels),
        "labels_sha256": digest(LABELS.read_bytes()),
        "original_sha256": digest(original),
        "prior_sha256": STAMPS,
        "comparisons": totals,
    }
    save(OUT / "finalization.csv", form(rows), args.check)
    save(
        OUT / "finalization.json",
        (json.dumps(report, indent=2) + "\n").encode(),
        args.check,
    )
    print("wait, instant, direct, archived, held-120, held-900, body-120, body-900")
    for s in SCENARIOS:
        print(s, *[r["on_time"] for r in totals if r["wait"] == s])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stamps", type=Path)
    parser.add_argument("--pin", action="store_true")
    parser.add_argument("--check", action="store_true")
    main(parser.parse_args())

"""Bundle the historical arrival model, provisioned and cold trials offline."""

import csv
import json
from pathlib import Path

BASE = Path(__file__).resolve().parents[1] / "studies"
METHODS = ("delivery", "text", "xz6", "zstd19", "srnx_zstd19")


def load(trial, file="summary"):
    return json.loads((BASE / trial / (file + ".json")).read_bytes())


def check(ok, label):
    if not ok:
        raise ValueError(label)


def add_readiness(fresh):
    """Match by original digest, then check every file identifier independently."""
    from datetime import datetime, timezone

    clocks = {}
    for line in (BASE / "stamps/labels.jsonl").read_bytes().splitlines():
        p = json.loads(line)
        if p["cohort"] != "quarter-fresh":
            continue
        key = p["gzip_sha256"]
        check(key not in clocks, "duplicate package marker")
        clocks[key] = p
    check(len(clocks) == len(fresh) == 528, "clock sample")
    extra = 0
    for row in fresh:
        p = clocks.pop(row["sha"])
        check(
            p["id"] == row["id"]
            and p["site"] == row["station"][:4]
            and p["date"] == row["date"]
            and p["slot"] == row["slot"]
            and p["published_bytes"] == row["source"],
            "clock panel identity",
        )

        def utc(text, fmt):
            return int(
                datetime.strptime(text, fmt).replace(tzinfo=timezone.utc).timestamp()
            )

        close = utc(row["date"] + row["slot"], "%Y%j%H%M") + 900
        raw = p["rnx"]
        alternate = raw["state"] == "unparsed"
        if alternate:
            t = utc(raw["label"], "%Y%m%d %H:%M:%SUTC")
            extra += 1
        else:
            check(raw["state"] == "utc", "unknown program label")
            t = raw["nominal"]
        check(p["crx"]["state"] == "unzoned", "unexpected conversion clock")
        row["lag"] = {
            "program": t - close,
            "compact": p["crx"]["nominal"] - close,
            "gzip": p["gzip_mtime"] - close,
            "alternate": alternate,
        }
        check(3 <= row["lag"]["gzip"] - row["lag"]["compact"] <= 53, "minute")
    check(extra == 144 and not clocks, "alternate spelling count")


def add_quarters():
    """Never pool the fresh and previously seen station groups."""
    src = {r["id"]: r for r in load("quarter", "inputs")}
    panels = {"fresh": [], "repeat": []}
    with (BASE / "quarter" / "by_quarter.csv").open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    check(len(src) == len(rows) == 656, "quarter count")
    for row in rows:
        number = int(row["id"])
        r = src[number]
        ok = row["acquired"] == "True"
        check(
            all(
                row[k] == r[k] for k in ("site", "exposure", "source", "group", "slot")
            ),
            "assignment",
        )
        if ok:
            check(int(row["published_bytes"]) == r["published_bytes"], "byte length")
            check(row["receiver"] == r["receiver"], "receiver")
        else:
            check(r["problem"] == row["issue"] == "HTTP 404", "unresolved source")
        ctx = {
            "id": number,
            "station": r["station"],
            "date": r["group"],
            "slot": r["slot"],
            "model": row["receiver"],
            "age": float(row["age_s"]) if row["age_s"] else None,
            "source": r.get("published_bytes"),
            "sha": r.get("source_sha256"),
            "cases": {},
            "recipe": row["delivery_recipe"],
            "legacy": row["legacy_recipe"],
            "acquired": ok,
            "issue": row["issue"],
            "origin": r["source"],
            "gunzip": [],
        }
        if ok:
            for m in ("delivery", "legacy", "text"):
                rec = [int(row[m + "_bytes"])]
                rec.extend(
                    float(row[f"{m}_{stage}_{timer}_s"])
                    for timer in ("cpu", "wall")
                    for stage in ("encode", "verify", "decode")
                )
                check(rec[0] > 0 and min(rec[1:]) >= 0, "quarter timings")
                ctx["cases"][m] = rec
            ctx["gunzip"] = [
                float(row[f"gunzip_{timer}_s"]) for timer in ("cpu", "wall")
            ]
        panels[r["exposure"]].append(ctx)
    for k, n, missing in [("fresh", 528, 0), ("repeat", 128, 1)]:
        check(len(panels[k]) == n, "assignment count")
        check(
            len({r["sha"] for r in panels[k] if r["acquired"]}) == n - missing,
            "unique hashes",
        )
    fixed = load("quarter")["assumptions"]
    check(
        (fixed["reserve_s"], fixed["deadline_s"], fixed["framing_bytes"])
        == (15, 300, 1024),
        "assumptions",
    )
    add_readiness(panels["fresh"])
    return panels


def build():
    source = {r["id"]: r for r in load("relay", "inputs") if r["role"] == "main"}
    arrivals = {r["id"]: r for r in load("window", "arrivals")}
    with (BASE / "relay" / "by_site.csv").open(encoding="utf8", newline="") as f:
        rows = list(csv.DictReader(f))
    out = []
    for r in rows:
        number = int(r["id"])
        src = source[number]
        a = arrivals[number]
        check(
            all(src[k] == r[k] == a[k] for k in ("site", "group", "slot")),
            "arrival identity",
        )
        check(all(src[k] == r[k] for k in ("receiver", "station")), "station identity")
        check(src["published_bytes"] == int(r["published_bytes"]), "source size")
        cases = {}
        for m in METHODS:
            if m == "srnx_zstd19" and r["paired"] == "False":
                cases[m] = None
                continue
            d = [int(r[m + "_bytes"])]
            d += [
                float(r[f"{m}_{stage}_{timer}_s"])
                for timer in ("cpu", "wall")
                for stage in ("encode", "verify", "decode")
            ]
            check(d[0] > 0 and min(d[1:]) >= 0, "stage totals")
            cases[m] = d
        out.append(
            {
                "id": number,
                "station": src["station"],
                "date": src["group"],
                "slot": src["slot"],
                "model": src["receiver"],
                "source": src["published_bytes"],
                "recipe": r["recipe"],
                "age": a["age_s"],
                "sha": src["source_sha256"],
                "cases": cases,
            }
        )
    window = load("window")
    check(
        len(out) == len(source) == len(arrivals) == len({r["id"] for r in out}) == 512,
        "count",
    )
    check(len({r["sha"] for r in out}) == 512, "duplicate")
    check(
        (window["reserve_s"], window["deadline_s"], window["framing_bytes"])
        == (15, 300, 1024),
        "deadline",
    )
    return {
        "files": out,
        "panels": add_quarters(),
        "demand": load("demand"),
        "node": load("link"),
        "native": load("native-link"),
        "subset": load("receiver"),
        "model": {
            k: window[k]
            for k in (
                "setup_cpu_s",
                "software_bytes",
                "reserve_s",
                "deadline_s",
                "framing_bytes",
                "intervals",
                "primary",
                "assumptions",
            )
        },
    }

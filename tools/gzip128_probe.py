"""Known RGP inputs only. Never change historical delivery receipts."""

import argparse
import gzip
import json
import platform
import sys
import time
import zlib
from pathlib import Path

from fetch import ROOT, sha, write
from gzip128 import compose

EARLIER = ROOT / "studies/relay"
OUT = ROOT / "studies/gzip128"
PIN = {
    "inputs.json": "6819d519702a0b039394786ef9cea5d19be3893adc02837bd5c4beb0b4f342ad",
    "measurements.jsonl": "dc0b92a197d861574730a11125ac7ee16fe332e7be9bce5ea1c496c06d5a9230",
}
WRITERS = ("aligned", "sync")
TARGETS = ("win32", "linux")


def require(ok, where):
    if not ok:
        raise ValueError(where)


def earlier():
    for name, pin in PIN.items():
        require(
            sha((EARLIER / name).read_bytes()) == pin, "Historical evidence changed"
        )
    old = [
        json.loads(line)
        for line in (EARLIER / "measurements.jsonl").read_bytes().splitlines()
    ]
    selected = [
        r
        for r in json.loads((EARLIER / "inputs.json").read_bytes())
        if r["role"] == "main"
    ]
    for row, prior in zip(selected, old, strict=True):
        require(
            all(
                row[k] == prior[k]
                for k in (
                    "id",
                    "site",
                    "published_bytes",
                    "crx_bytes",
                    "source_sha256",
                    "crx_sha256",
                )
            ),
            "Historical identity",
        )
        x = prior["methods"]
        row.update(
            legacy=x["delivery"]["recipe"],
            historical_bytes=x["delivery"]["size"],
            text_bytes=x["text"]["size"],
        )
    require(len(selected) == 512 and len({r["id"] for r in selected}) == 512, "Panel")
    return selected


def details(row):
    return {
        k: row[k]
        for k in (
            "id",
            "site",
            "group",
            "slot",
            "legacy",
            "source_sha256",
            "crx_sha256",
        )
    }


def check_source(blob, row):
    require(sha(blob) == row["source_sha256"], "Source mismatch")
    raw = gzip.decompress(blob)
    require(sha(raw) == row["crx_sha256"], "Inflated text mismatch")
    return raw


def trial(blob, row):
    data = check_source(blob, row)
    result = details(row) | {"nonzero_time": blob[4:8] != bytes(4)}
    for name in WRITERS if row["id"] % 2 == 0 else WRITERS[::-1]:
        start, clock = time.monotonic(), time.process_time()
        out = compose(blob[:10], data, aligned=name == "aligned")
        elapsed, cpu = time.monotonic() - start, time.process_time() - clock
        require(gzip.decompress(out) == data, "Invalid trial stream")
        result[name] = {
            "size": len(out),
            "sha256": sha(out),
            "exact": out == blob,
            "valid": True,
            "wall_s": elapsed,
            "cpu_s": cpu,
        }
    return result


def code():
    return {
        f.name: sha(f.read_bytes())
        for f in (Path(__file__), ROOT / "tools/gzip128.py", OUT / "plan.json")
    }


def run(folder):
    require(sys.platform in TARGETS, "Platform")
    target = OUT / (sys.platform + ".json")
    require(not target.exists(), "Use a clean checkout")
    rows = earlier()
    started = time.time()
    t, c = time.monotonic(), time.process_time()
    results = []
    for row in rows:
        result = trial((folder / row["url"].rsplit("/", 1)[1]).read_bytes(), row)
        results.append(result)
        if len(results) % 64 == 0:
            print(len(results), "checked", flush=True)
        require(time.monotonic() - t < 2700, "Budget")
    packet = {
        "start": started,
        "finish": time.time(),
        "cpu_s": time.process_time() - c,
        "wall_s": time.monotonic() - t,
        "previous": PIN,
        "code": code(),
        "platform": sys.platform,
        "python": platform.python_version(),
        "zlib": zlib.ZLIB_RUNTIME_VERSION,
        "rows": results,
    }
    write(target, packet)
    print(sys.platform, "CPU", packet["cpu_s"], "wall", packet["wall_s"])


def panel(rows):
    n = len(rows)
    require(n > 0, "Empty group")
    result = {
        "files": n,
        "nonzero_time": sum(r["nonzero_time"] for r in rows),
        "published": sum(r["published_bytes"] for r in rows),
        "old": sum(r["historical_bytes"] for r in rows),
    }
    for name in WRITERS:
        result[name] = {
            "exact": sum(r[name]["exact"] for r in rows),
            "estimated_total": sum(
                min(r["historical_bytes"], r["text_bytes"] + 10)
                if r["legacy"] == "stored" and r[name]["exact"]
                else r["historical_bytes"]
                for r in rows
            ),
        }
    return result


def combine():
    inputs = earlier()
    runs = {}
    costs = {}
    for system in TARGETS:
        record = json.loads((OUT / (system + ".json")).read_bytes())
        require(
            record["platform"] == system
            and record["previous"] == PIN
            and record["code"] == code(),
            "Changed provenance",
        )
        require(record["cpu_s"] > 0 and record["wall_s"] > 0, "Host timing")
        rows = record["rows"]
        for src, entry in zip(inputs, rows, strict=True):
            require(all(entry[k] == v for k, v in details(src).items()), "Wrong record")
            for name in WRITERS:
                q = entry[name]
                require(
                    q["size"] > 0
                    and q["valid"]
                    and q["wall_s"] > 0
                    and q["cpu_s"] >= 0
                    and len(q["sha256"]) == 64,
                    "Incomplete method",
                )
                require(
                    q["exact"] == (q["sha256"] == src["source_sha256"]),
                    "Inconsistent match",
                )
                if q["exact"]:
                    require(q["size"] == src["published_bytes"], "Wrong exact size")
        runs[system] = record
        costs[system] = {
            name: {t: sum(r[name][t] for r in rows) for t in ("cpu_s", "wall_s")}
            for name in WRITERS
        }
    first = min(v["start"] for v in runs.values())
    elapsed = max(v["finish"] for v in runs.values()) - first
    require(0 < elapsed < 2700, "Elapsed time ceiling")
    joined = []
    discrepancies = []
    for src, w, l in zip(
        inputs, runs["win32"]["rows"], runs["linux"]["rows"], strict=True
    ):
        require(w["nonzero_time"] == l["nonzero_time"], "Header mismatch")
        if any(w[k]["sha256"] != l[k]["sha256"] for k in WRITERS):
            discrepancies.append(src["id"])
        joined.append(src | w)
    literals = [r for r in joined if r["legacy"] == "stored"]
    ordinary = [r for r in joined if r["legacy"] == "gzip-classic-32k"]
    last = [r for r in joined if r["group"] == "2026351"]
    other = [r for r in literals if r["group"] != "2026351"]
    require(
        (len(literals), len(ordinary), len(last), len(other)) == (68, 444, 64, 4),
        "Changed strata",
    )
    sections = {
        "all": joined,
        "last": last,
        "earlier_literal": other,
        "literal": literals,
        "classic": ordinary,
    }
    results = {k: panel(v) for k, v in sections.items()}
    for key in ("literal", "last", "earlier_literal"):
        results[key]["misses"] = [
            r["id"] for r in sections[key] if not r["aligned"]["exact"]
        ]
    conditions = {
        "platform": not discrepancies,
        "latest": results["last"]["aligned"]["exact"] >= 60,
        "all_literal": 10 * results["literal"]["aligned"]["exact"] >= 9 * len(literals),
    }
    return {
        "decision": "PROMISING" if all(conditions.values()) else "STOP",
        "conditions": conditions,
        "differences": discrepancies,
        "elapsed_s": elapsed,
        "costs": costs,
        "panels": results,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("step", choices=("run", "summarize", "check"))
    p.add_argument("--cache", type=Path, default=ROOT / "cache/relay")
    a = p.parse_args()
    if a.step == "run":
        run(a.cache)
    else:
        path = OUT / "summary.json"
        report = combine()
        if a.step == "check":
            require(json.loads(path.read_bytes()) == report, "Evidence differs")
        else:
            require(not path.exists(), "Use a new folder")
            write(path, report)
        print(report["decision"], report["conditions"])
        print(report["panels"]["literal"])

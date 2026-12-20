"""Produce a local, receipt-checked, read-only view of completed field trials."""

import argparse
import csv
import hashlib
import json
from pathlib import Path

import web_relay

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build/web/study.json"
TRIALS = {
    "transfer": (
        "0.2",
        "Initial transfer",
        "Includes hourly and 1 Hz stress tests. Only the BKG daily group determined the combined decision.",
    ),
    "replication": (
        "0.3",
        "New dates and stations",
        "All sites and dates were new. The Australian check concerned the text. Its whole-file result was exploratory.",
    ),
    "west": (
        "0.4",
        "European providers",
        "New European stations and dates. The registered comparison pooled the specialist test and also checked each service.",
    ),
    "history": (
        "0.5",
        "Eight years and two external networks",
        "Dates were new. Of 160 global sites, 124 had appeared in full and 35 in screening. Australian and Brazilian sites were entirely new.",
    ),
}
FAMILIES = [
    "BKG",
    "GA",
    "RBMC",
    "ERGNSS",
    "NSGI",
    "IGN",
    "BKG-daily",
    "BKG-1Hz",
    "NSGI-daily",
    "IGN-hourly",
]


def require(ok, where):
    if not ok:
        raise ValueError(where)


def load(name):
    version, label, note = TRIALS[name]
    folder = ROOT / "studies" / name

    def read(file):
        return (folder / file).read_bytes()

    def data(file):
        return json.loads(read(file))

    def digest(file):
        return hashlib.sha256(read(file)).hexdigest()

    stats = data("summary.json")
    audit = data("audit.json")
    require(
        digest("measurements.jsonl") == audit["receipts"]
        and digest("plan.json") == audit["plan"],
        name,
    )
    valid = {r["id"]: r for r in data("inputs.json") if "problem" not in r}
    table = list(csv.DictReader(read("by_site.csv").decode().splitlines()))
    receipts = [json.loads(line) for line in read("measurements.jsonl").splitlines()]
    require(len(valid) == len(table) == len(receipts), "record length")
    groups = stats.get("groups", stats.get("cohorts"))
    allpass = stats.get("all_gates_met", stats.get("decision") == "PASS")
    coverage = stats.get("sufficient_coverage", stats.get("sufficient_pairs", True))
    decision = "Inconclusive" if not coverage else "Go" if allpass else "Stop"
    trials = {
        "id": name,
        "version": version,
        "label": label,
        "note": note,
        "decision": decision,
        "plan": audit["plan"],
        "measurements": audit["receipts"],
        "groups": {},
    }
    rows = []
    for r, e in zip(table, receipts, strict=True):
        id = e["id"]
        inp = valid[id]
        require(
            int(r["id"]) == id
            and e["input_sha256"] == inp["source_sha256"]
            and r["site"] == e["site"] == inp["site"],
            "identity",
        )
        m = e["methods"]
        cohort = r["cohort"]
        group = "IGN" if name == "west" and cohort.startswith("IGN-") else cohort
        year = int(r["group"][:4])
        require(group in FAMILIES, "unknown data service")
        f = {
            "trial": name,
            "version": version,
            "id": id,
            "group": group,
            "cohort": cohort,
            "station": inp["station"],
            "site": inp["site"],
            "date": r["group"],
            "year": year,
            "family": r["family"],
            "model": inp["receiver"],
            "format": r["rinex"],
            "paired": e["paired"],
            "published": inp["published_bytes"],
            "text": inp["crx_bytes"],
            "recipe": r["recipe"],
            "corrected": e.get("corrected_reference", False),
            "converted": e.get("reference_input") == "converted",
            "exposure": inp.get("prior"),
            "source": inp["url"],
            "sourceHash": inp["source_sha256"],
            "textHash": inp["crx_sha256"],
        }
        for k in ["delivery", "rxp", "best", "generic", "direct"]:
            raw = r[k + "_bytes"]
            size = int(raw) if raw else None
            method = k if k in ["delivery", "rxp"] else r[k + "_method"]
            f[k] = size
            if size is not None:
                if method == "published":
                    require(size == inp["published_bytes"], "download")
                else:
                    require(m[method]["verified"] and size == m[method]["size"], "size")
            if k in ["delivery", "rxp"]:
                f[k + "Hash"] = m[method]["rxp_sha256"]
                for stage in ("encode", "decode"):
                    f[k + "_" + stage] = round(m[method][stage]["cpu_s"], 6)
            else:
                f[k + "Method"] = method
        require(
            f["paired"] == (f["best"] is not None)
            and f["recipe"] == m["delivery"]["recipe"],
            "comparison status",
        )
        rows.append(f)
    for k in (["all", *FAMILIES] if name == "west" else FAMILIES):
        if k != "all" and not any(r["group"] == k for r in rows):
            continue
        g = groups[k]
        checks = stats["acceptance"][k] if name == "history" else {}
        trials["groups"][k] = {
            "delivery": checks.get("delivery_pass"),
            "text": checks.get("payload_pass"),
            "deliveryCI": g.get("ci95_median_exact"),
            "rxpCI": g.get("ci95_median_payload", g.get("day_site_median_ci95")),
            "grossCI": g.get("ci95_aggregate_delivery"),
        }
    return trials, rows


def build(studies):
    info, rows = [], []
    for name in studies:
        t, records = load(name)
        info.append(t)
        rows += records
    require(len({x["textHash"] for x in rows}) == len(rows), "payload duplicate")
    return {"trials": info, "rows": rows, "relay": web_relay.build()}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--trials", nargs="+", choices=list(TRIALS), default=list(TRIALS))
    p.add_argument("--out", type=Path, default=OUT)
    a = p.parse_args()
    payload = build(a.trials)
    a.out.parent.mkdir(exist_ok=True, parents=True)
    a.out.write_bytes(
        json.dumps(
            payload, ensure_ascii=True, separators=(",", ":"), allow_nan=False
        ).encode()
    )
    print(len(payload["rows"]), "records", a.out.stat().st_size, "bytes")

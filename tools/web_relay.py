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

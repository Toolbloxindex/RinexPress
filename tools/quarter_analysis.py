"""Replay all quarter-hour gates, compatibility checks and physical exchanges."""

import argparse
import csv
import io
import json
import math
import re
from pathlib import Path

from fetch import ROOT, sha
from quarter_exchange import DEST, ROUTES, SCORES, choices, development, proof
from quarter_fetch import OUT, audit, require
from quarter_model import DRAWS, SEED, assess, decision, summarize
from window_analysis import identify
from window_model import EXTRA, LIMIT, RESERVE

EXCHANGES = ("generate", "restore", "web")
TIMINGS = ("cpu_s", "wall_s")
GZIP = {
    "gzip-go-1.26.12",
    "gzip-zlib",
    "gzip-go-1.27.5",
    "gzip-classic-32k",
    "gzip-parallel-1m",
    "gzip-kp-1.20.4",
}
ENGINE = "53bda1fa75c7ce39483f689f756d7df6256e721be7997c05864ccb8fb454f9f9"


def load(path):
    return json.loads(path.read_bytes())


def environment(host):
    data = {k: v for k, v in host.items() if k != "fingerprint"}
    require(
        host["mode"] == "quarter"
        and sha(json.dumps(data, sort_keys=True).encode()) == host["fingerprint"],
        "Host identity",
    )
    require(
        host["legacy"] == load(ROOT / "studies/relay/host.json")["receiver"],
        "Historical ZIP",
    )
    require(host["receiver"] == load(OUT / "receiver.json"), "Opt-in ZIP")
    require(
        host["study"]
        == {
            name: sha((OUT / name).read_bytes())
            for name in (
                "plan.json",
                "plan.lock.json",
                "selection.json",
                "acquisition.json",
                "inputs.json",
            )
        },
        "Changed study protocol",
    )
    protocol = load(OUT / "plan.lock.json")
    require(protocol["snapshot"] == load(OUT / "plan.json"), "Changed plan")


def duration(item):
    require(
        all(math.isfinite(item[k]) and item[k] > 0 for k in TIMINGS),
        "Invalid duration",
    )


def detail(row, entry, fingerprint):
    out = {k: row[k] for k in ("id", "site", "group", "slot", "exposure", "source")}
    out.update(
        acquired="problem" not in row,
        receiver=row.get("receiver", "unavailable"),
        published_bytes=row.get("published_bytes"),
        crx_bytes=row.get("crx_bytes"),
        issue=row.get("problem"),
        age_s=None,
        complete_grid=False,
        observations=None,
    )
    if entry is not None:
        require(
            out["acquired"]
            and all(
                entry[k] == row[k]
                for k in (
                    "id",
                    "site",
                    "group",
                    "slot",
                    "exposure",
                    "source_sha256",
                    "crx_sha256",
                    "published_bytes",
                    "crx_bytes",
                )
            ),
            "Source mismatch",
        )
        require(
            entry["fingerprint"] == fingerprint
            and entry["attempt"] >= 1
            and entry["legacy_compatible"] is True,
            "Implementation mismatch",
        )
        duration({k: entry["total_" + k] for k in TIMINGS})
        duration(entry["gunzip"])
        duration(entry["default_check"])
        duration(entry["clock_check"])
        i = row["id"] % 3
        require(entry["order"] == list(ROUTES[i:] + ROUTES[:i]), "Route order")
        for clock in TIMINGS:
            out["gunzip_" + clock] = entry["gunzip"][clock]
        stamp = entry["clock"]
        out.update(
            issue=stamp.get("issue"),
            age_s=identify(row, stamp),
            complete_grid=stamp.get("complete_grid", False),
            observations=stamp.get("count"),
        )
        methods = entry["methods"]
        require(set(methods) == set(ROUTES), "Route set")
        for key, route in methods.items():
            require(
                route["verified"] is True
                and route["payload_verified"] is True
                and re.fullmatch(r"[a-f0-9]{64}", route["sha256"]),
                "Missing byte verification",
            )
            recipe = route["recipe"]
            options = {"compact-rinex"} if key == "text" else GZIP
            if key == "delivery":
                options = options | {"gzip-128k"}
            require(recipe in options | {"stored"}, "Invalid recipe")
            size = route["size"]
            original = row["crx_bytes" if key == "text" else "published_bytes"]
            require(
                88 <= size <= original + 88
                and ((size == original + 88) == (recipe == "stored")),
                "Incorrect size or literal",
            )
            out[key + "_bytes"] = size
            out[key + "_recipe"] = recipe
            for stage in ("encode", "verify", "decode", "extract"):
                duration(route[stage])
                for clock in TIMINGS:
                    out[key + "_" + stage + "_" + clock] = route[stage][clock]
        if out["delivery_recipe"] == "gzip-128k":
            require(
                out["legacy_recipe"] == "stored"
                and entry["older_receiver_rejects"] is True,
                "Invalid opt-in fallback",
            )
        else:
            require(
                all(
                    methods["delivery"][k] == methods["legacy"][k]
                    for k in ("recipe", "size", "sha256")
                ),
                "Legacy bytes changed",
            )
        out["active_unchanged"] = out["legacy_recipe"] != "stored"
    else:
        require(not out["acquired"], "Acquired record without score")
    for route in ("direct", *ROUTES):
        clock = assess(out, route)
        out[route + "_on_time"] = clock.in_time
        out[route + "_seconds"] = clock.seconds
        out[route + "_remaining_s"] = (
            None if clock.seconds is None else LIMIT - clock.seconds
        )
        out[route + "_required_kbps"] = clock.required_kbps
    return out


def cross(folder, cases, controls=False):
    first = None
    times = {}
    for name in EXCHANGES:
        receipt = load(folder / (name + ".json"))
        require(receipt["controls"] == controls, "Exchange purpose")
        if name == "web":
            require(
                receipt["engine"] == ENGINE and receipt["negative"] == controls,
                "Web verification",
            )
        else:
            require(
                receipt["restored"] == (name == "restore")
                and receipt["platform"] == ("linux" if name == "restore" else "win32"),
                "Native host",
            )
        records = receipt["records"]
        if first is None:
            first = records
        require(records == first, "Cross-platform mismatch")
        for rec, (row, targets) in zip(records, cases, strict=True):
            if controls:
                expected = {k: v.copy() for k, v in targets.items()}
                decision = expected["delivery"]["recipe"]
                if decision == "gzip-128k":
                    require(
                        rec["delivery"]["recipe"] == decision
                        and rec["delivery"]["size"] < rec["legacy"]["size"]
                        and re.fullmatch(r"[a-f0-9]{64}", rec["delivery"]["sha256"]),
                        "Control repair",
                    )
                    expected["delivery"] = rec["delivery"]
                else:
                    require(decision == expected["legacy"]["recipe"], "Control recipe")
                    expected["delivery"] = expected["legacy"]
            else:
                expected = targets
            require(rec == proof(row, expected), "Exchange disagrees with score")
        require(receipt["seconds"] > 0 and receipt["cpu_s"] > 0, "Exchange timing")
        times[name] = {k: receipt[k] for k in ("seconds", "cpu_s")}
    return {"triples": len(cases), "ids": [r["id"] for r, _ in cases], "timings": times}


def check_controls():
    return cross(OUT / "controls", development(), True)


def formatted(obj):
    return (json.dumps(obj, indent=2, allow_nan=False) + "\n").encode()


def analyze(args):
    signed = OUT if args.check else SCORES
    folder = OUT / "cross" if args.check else DEST
    rows = load(OUT / "inputs.json")
    total = audit(rows, load(OUT / "acquisition.json"))
    host = load(signed / "host.json")
    environment(host)
    budget = load(signed / "budget.json")
    ids = [r["id"] for r in rows if "problem" not in r]
    if args.check:
        records = [
            json.loads(line)
            for line in (signed / "measurements.jsonl").read_bytes().splitlines()
        ]
    else:
        require(not list(signed.glob("*.failure.json")), "Unresolved candidate failure")
        records = [load(signed / f"{i:04d}.json") for i in ids]
    require([r["id"] for r in records] == ids, "Missing or duplicate score")
    entries = {r["id"]: r for r in records}
    require(
        budget["jobs"] in (1, 2)
        and budget["hours"] == 3
        and len({r["cpu"] for r in records}) <= budget["jobs"]
        and all(
            r["started"] >= budget["start"]
            and r["started"] + r["total_wall_s"] <= budget["start"] + 10800
            for r in records
        ),
        "Scoring budget",
    )
    table = [
        detail(item, entries.get(item["id"]), host["fingerprint"]) for item in rows
    ]
    checks = check_controls()
    physical = cross(folder, choices(rows, records))
    fresh, repeat = [
        summarize([r for r in table if r["exposure"] == label], label)
        for label in ("fresh", "repeat")
    ]
    result = {
        "decision": decision(fresh["service"]["decision"], fresh["writer"]["decision"]),
        "assumptions": {
            "kbps": 16.5,
            "sender_multiplier": 5,
            "reserve_s": RESERVE,
            "framing_bytes": EXTRA,
            "deadline_s": LIMIT,
            "installed": True,
            "draws": DRAWS,
            "seed": SEED,
        },
        "fresh": fresh,
        "repeat": repeat,
        "controls": checks,
        "physical": physical,
        "compatibility": sum(r["legacy_compatible"] for r in records),
        "older_receivers_reject": sum(
            bool(r.get("older_receiver_rejects")) for r in records
        ),
        "charged_bytes": total,
        "attempts": sum(r["attempt"] for r in records),
        "record_cpu_s": sum(r["total_cpu_s"] for r in records),
        "record_wall_s": sum(r["total_wall_s"] for r in records),
    }
    text = io.StringIO(newline="")
    writer = csv.DictWriter(
        text, list(dict.fromkeys(k for row in table for k in row)), lineterminator="\n"
    )
    writer.writeheader()
    writer.writerows(table)
    files = {
        "host.json": formatted(host),
        "budget.json": formatted(budget),
        "measurements.jsonl": b"".join(
            (json.dumps(r, separators=(",", ":"), allow_nan=False) + "\n").encode()
            for r in records
        ),
        "by_quarter.csv": text.getvalue().encode(),
        "summary.json": formatted(result),
    }
    for name in EXCHANGES:
        files["cross/" + name + ".json"] = (folder / (name + ".json")).read_bytes()
    target = OUT if args.check else args.out
    for name, content in files.items():
        dest = target / name
        if args.check or dest.exists():
            require(dest.read_bytes() == content, "Result changed " + name)
        else:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(content)
    print(
        "Verified" if args.check else "Archived",
        len(records),
        "measurements and",
        physical["triples"],
        "physical triples,",
        result["decision"],
    )
    for panel in (fresh, repeat):
        print(panel["exposure"], panel["service"], panel["primary"])
        print(
            panel["writer"]["decision"],
            panel["writer"]["literal_files"],
            "literals,",
            panel["writer"]["recaptured"],
            "converted",
        )
        print(
            "Delivery saving",
            panel["cost"]["delivery"]["saving"],
            "interval",
            panel["interval"],
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    p.add_argument("--out", type=Path, default=OUT)
    analyze(p.parse_args())

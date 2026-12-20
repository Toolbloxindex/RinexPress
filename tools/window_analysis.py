"""Audit which high-rate files reach a hypothetical preinstalled gateway in time."""

import argparse
import json
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from fetch import ROOT, sha, write
from relay_analysis import detail, receiver_info
from relay_fetch import audit
from relay_select import OUT as TRIAL
from relay_select import require
from window_epochs import OUT, TICKS
from window_model import (
    DRAWS,
    EXTRA,
    LIMIT,
    RATES,
    RESERVE,
    SEED,
    SOFTWARE,
    Scenario,
    bootstrap,
    gate,
    paired,
)


def identify(row, stamp):
    require(
        all(row[k] == stamp[k] for k in ("id", "source_sha256", "crx_sha256")),
        "Epoch identity changed",
    )
    if stamp.get("issue"):
        require("last_ticks" not in stamp, "Issue classified as observation")
        return None
    require(
        0 <= stamp["first_ticks"] <= stamp["last_ticks"] < 900 * TICKS
        and 0 < stamp["count"] <= stamp["expansion"]["epochs"]
        and (
            not stamp["complete_grid"]
            or stamp["count"] == 900
            and stamp["first_ticks"] == 0
            and stamp["last_ticks"] == 899 * TICKS
        ),
        "Invalid temporal coverage",
    )
    return (900 * TICKS - stamp["last_ticks"]) / TICKS


def records(inputs, timings, epochs):
    rows = []
    for r, entry, stamp in zip(inputs, timings, epochs, strict=True):
        row = detail(r, entry)
        row["age_s"] = identify(r, stamp)
        row["source"] = r["url"].rsplit("/", 1)[-1][10]
        rows.append(row)
    require(len(rows) == 512, "Incomplete measurements")
    return rows


def by(rows, key):
    return {
        label: paired([r for r in rows if r[key] == label])
        for label in sorted({r[key] for r in rows})
    }


def assess(rows, setup, draws=DRAWS):
    main = paired(rows)
    intervals = bootstrap(rows, draws)
    status, conditions = gate(main, intervals)
    methods = ("text", "xz6", "zstd19", "srnx_zstd19")
    failures = {}
    for name in ("direct", "delivery"):
        failures[name] = [
            r["id"] for r in rows if not Scenario().assess(r, name).in_time
        ]
    station = by(rows, "site")
    hours = {}
    for site in station:
        sample = [r for r in rows if r["site"] == site]
        for slot in sorted({r["slot"][:2] for r in sample}):
            block = [r for r in sample if r["slot"][:2] == slot]
            require(len(block) == 4, "Incomplete hour")
            hours[site + "_" + slot] = paired(block)
    return {
        "status": status,
        "gates": conditions,
        "primary": main,
        "assumptions": asdict(Scenario()),
        "reserve_s": RESERVE,
        "deadline_s": LIMIT,
        "framing_bytes": EXTRA,
        "software_bytes": SOFTWARE,
        "setup_cpu_s": setup,
        "draws": draws,
        "seed": SEED,
        "intervals": intervals,
        "missed_ids": failures,
        "all_quarters_within_hour": {
            name: sum(h[name] == 4 for h in hours.values())
            for name in ("direct", "proposed")
        },
        "all_eight_per_station": {
            name: sum(s[name] == 8 for s in station.values())
            for name in ("direct", "proposed")
        },
        "by_site": station,
        "by_day": by(rows, "group"),
        "by_receiver": by(rows, "receiver"),
        "by_source": by(rows, "source"),
        "by_recipe": by(rows, "recipe"),
        "other_products": {name: paired(rows, method=name) for name in methods},
        "other_unpaired": [r["id"] for r in rows if not r["paired"]],
        "speed_kbps": {str(v): paired(rows, Scenario(kbps=v)) for v in RATES},
        "sender_factor": {
            str(k): paired(rows, Scenario(sender_cost=k)) for k in (1, 5, 20, 100)
        },
        "extra_downtime_s": {
            str(t): paired(rows, Scenario(outage=t)) for t in (60, 120)
        },
        "cold": paired(rows, Scenario(cold_setup=setup)),
        "wall": paired(rows, Scenario(timer="wall_s")),
    }


def manifest(rows):
    results = []
    for row in rows:
        basic = {k: row[k] for k in ("id", "site", "group", "slot", "age_s")}
        for name in ("direct", "delivery"):
            record = Scenario().assess(row, name)
            basic[name] = asdict(record) | {"in_time": record.in_time}
        results.append(basic)
    return results


def main(args):
    inputs = json.loads((TRIAL / "inputs.json").read_bytes())
    audit(inputs)
    selected = [r for r in inputs if r["role"] == "main"]
    host = json.loads((TRIAL / "host.json").read_bytes())
    setup = json.loads((TRIAL / "setup.json").read_bytes())
    receiver = receiver_info(host, setup)["cpu"]
    require(
        receiver.size + (ROOT / "tools/native_copy.py").stat().st_size == SOFTWARE,
        "Software size changed",
    )
    raw = (TRIAL / "measurements.jsonl").read_bytes()
    timings = [json.loads(v) for v in raw.splitlines()]
    stamps = args.epochs.read_bytes()
    meta = json.loads(stamps)
    fp = host["fingerprint"]
    require(
        meta["ticks_per_second"] == TICKS
        and meta["converter_sha256"] == host["artifacts"]["crx2rnx"]
        and meta["host_fingerprint"] == fp
        and all(r["fingerprint"] == fp for r in timings),
        "Host evidence changed",
    )
    epochs = meta["observations"]
    rows = records(selected, timings, epochs)
    result = assess(rows, receiver.setup)
    result.update(
        sample_sha256=sha((TRIAL / "inputs.json").read_bytes()),
        receipts_sha256=sha(raw),
        epochs_sha256=sha(stamps),
        complete_grid=sum(v.get("complete_grid", False) for v in epochs),
        issues=dict(Counter(v["issue"] for v in epochs if "issue" in v)),
        ending_before_899=sum(r["age_s"] is not None and r["age_s"] > 1 for r in rows),
    )
    for name, value in (("arrivals.json", manifest(rows)), ("summary.json", result)):
        path = args.out / name
        if args.check:
            require(json.loads(path.read_bytes()) == value, "Receipt changed " + name)
        else:
            args.out.mkdir(exist_ok=True, parents=True)
            write(path, value)
    print(result["status"], result["gates"])
    print(result["primary"])
    print(result["intervals"], result["issues"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    p.add_argument("--epochs", type=Path, default=OUT / "epochs.json")
    p.add_argument("--out", type=Path, default=OUT)
    main(p.parse_args())

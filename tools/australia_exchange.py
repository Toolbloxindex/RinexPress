"""Windows generation and Linux restoration for the Australian comparison."""

import argparse
import json
import sys
import time

from australia_select import CACHE, OUT, require
from fetch import ROOT, write
from fixed_downloads import resource
from quarter_exchange import compare

SCORES = ROOT / "cache/scores-australia"
DEST = ROOT / "build/exchange-australia"


def choices(rows, entries):
    expected = [r["id"] for r in rows if "problem" not in r]
    require([r["id"] for r in entries] == expected, "Observation coverage")
    lookup = {r["id"]: r["methods"] for r in entries}
    sites, kinds = {}, {}
    for obs in rows:
        if "problem" in obs:
            continue
        target = lookup[obs["id"]]
        values = obs, target
        sites.setdefault(obs["site"], values)
        kinds.setdefault(target["delivery"]["recipe"], values)
    chosen = list(sites.values())
    used = {r["id"] for r, _ in chosen}
    chosen.extend(case for case in kinds.values() if case[0]["id"] not in used)
    return chosen


def run(restore):
    sys.path.insert(0, str(ROOT / "src"))
    require(sys.platform == ("linux" if restore else "win32"), "Host")
    rows = json.loads((OUT / "inputs.json").read_bytes())
    entries = [
        json.loads((SCORES / f"{r['id']:04d}.json").read_bytes())
        for r in rows
        if "problem" not in r
    ]
    cases = choices(rows, entries)
    DEST.mkdir(exist_ok=True, parents=True)
    t, c = time.monotonic(), time.process_time()
    records = []
    for obs, target in cases:
        blob = resource(CACHE, obs).read_bytes()
        records.append(compare(obs, target, blob, DEST, restore))
        print("Verified", obs["id"], obs["site"], flush=True)
    if restore:
        require(
            json.loads((DEST / "generate.json").read_bytes())["records"] == records,
            "Mismatch",
        )
    data = {
        "platform": sys.platform,
        "restored": restore,
        "records": records,
        "controls": False,
        "seconds": time.monotonic() - t,
        "cpu_s": time.process_time() - c,
    }
    write(DEST / ("restore.json" if restore else "generate.json"), data)
    print(
        len(records),
        "triples",
        data["seconds"],
        "wall s",
        data["cpu_s"],
        "parent CPU s",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--restore", action="store_true")
    run(p.parse_args().restore)

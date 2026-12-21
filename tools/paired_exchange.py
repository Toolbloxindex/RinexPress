"""Windows creation and Linux restoration, including the original navigation."""

import argparse
import json
import sys
import time

from fetch import ROOT, write
from fixed_downloads import resource
from paired_fetch import CACHE, OUT, pairs, require, verify
from quarter_exchange import compare

SCORES = ROOT / "cache/scores-paired"
DEST = ROOT / "build/exchange-paired"


def choices(rows, entries):
    expected = [
        r["id"] for r in rows if r["product"] == "observations" and "problem" not in r
    ]
    require([r["id"] for r in entries] == expected, "Observation coverage")
    lookup = {r["id"]: r["methods"] for r in entries}
    sites, kinds = {}, {}
    for obs, nav in pairs(rows):
        if "problem" in obs or "problem" in nav:
            continue
        target = lookup[obs["id"]]
        values = obs, nav, target
        sites.setdefault(obs["site"], values)
        kinds.setdefault(target["delivery"]["recipe"], values)
    chosen = list(sites.values())
    used = {r["id"] for r, _, _ in chosen}
    chosen.extend(case for case in kinds.values() if case[0]["id"] not in used)
    return chosen


def run(restore):
    sys.path.insert(0, str(ROOT / "src"))
    require(sys.platform == ("linux" if restore else "win32"), "Host")
    rows = json.loads((OUT / "inputs.json").read_bytes())
    entries = [
        json.loads((SCORES / f"{r['id']:04d}.json").read_bytes())
        for r in rows
        if r["product"] == "observations" and "problem" not in r
    ]
    cases = choices(rows, entries)
    DEST.mkdir(exist_ok=True, parents=True)
    t, c = time.monotonic(), time.process_time()
    records = []
    for obs, nav, target in cases:
        blob = resource(CACHE, obs).read_bytes()
        proof = compare(obs, target, blob, DEST, restore)
        data = resource(CACHE, nav).read_bytes()
        verify(nav, data)
        exchanged = DEST / f"{nav['id']:04d}-navigation.gz"
        if not restore:
            exchanged.write_bytes(data)
        require(exchanged.read_bytes() == data, "Navigation mismatch")
        proof.update(
            nav_id=nav["id"],
            nav_source_sha256=nav["source_sha256"],
            nav_bytes=len(data),
        )
        records.append(proof)
        print("Verified", obs["pair"], obs["site"], flush=True)
    if restore:
        require(
            json.loads((DEST / "generate.json").read_bytes())["records"] == records,
            "Mismatch",
        )
    data = {
        "platform": sys.platform,
        "restored": restore,
        "records": records,
        "seconds": time.monotonic() - t,
        "cpu_s": time.process_time() - c,
    }
    write(DEST / ("restore.json" if restore else "generate.json"), data)
    print(
        len(records),
        "triples and navigation",
        data["seconds"],
        "wall s",
        data["cpu_s"],
        "parent CPU s",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--restore", action="store_true")
    run(p.parse_args().restore)

"""Fetch only the 512 registered records and separate 16-file loopback set."""

import json
from collections import Counter

import fetch
from edge_select import manifest
from relay_select import FRANCE, OUT, ROOT, choose, require

SELECTION_SHA = "a93498936e70990227b46778b97973cd43e8812f8b25539bc94682c56cc68071"


def study():
    fetch.OUT = OUT
    fetch.CACHE = ROOT / "cache/relay"
    fetch.COUNT = 528
    fetch.SELECTION_SHA = SELECTION_SHA
    fetch.HOSTS = (FRANCE,)
    fetch.BLOCK = 3_500_000
    fetch.LIMIT = 2_200_000_000
    return fetch


def audit(rows):
    selected = study().load_list()
    require(
        choose(json.loads((OUT / "inventory.json").read_bytes())) == selected,
        "Selection mismatch",
    )
    require(
        [{k: r[k] for k in selected[0]} for r in rows] == selected,
        "Changed station-hour panel",
    )
    previous = [
        r
        for label in (
            "development",
            "transfer",
            "replication",
            "edges",
            "west",
            "history",
            "tracks",
        )
        for r in json.loads((ROOT / "studies" / label / "inputs.json").read_bytes())
    ]
    for k in ("source_sha256", "crx_sha256"):
        old = {r[k] for r in previous if k in r}
        now = [r[k] for r in rows if "problem" not in r]
        require(len(now) == len(set(now)) and not old.intersection(now), "Reused input")
        print(k, len(now), "new and distinct vs", len(old), "previous")
    groups = Counter(r["role"] for r in rows)
    require(groups == {"main": 512, "loopback": 16}, "Unexpected roles")
    loop = [r for r in rows if r["role"] == "loopback"]
    sites = {r["site"] for r in loop}
    require(
        len(sites) == 4
        and all(r["site"] not in sites for r in rows if r["role"] == "main"),
        "Loopback overlap",
    )
    print("Selected", dict(groups))
    return loop


if __name__ == "__main__":
    study().cli(__doc__)
    rows = json.loads((OUT / "inputs.json").read_bytes())
    loop = audit(rows)
    manifest(OUT / "loopback.json", loop)
    print(
        "Main downloads",
        sum(r.get("published_bytes", 0) for r in rows if r["role"] == "main"),
    )
    print("Loopback downloads", sum(r.get("published_bytes", 0) for r in loop))

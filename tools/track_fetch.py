"""Fetch only the 49 files predetermined by the natural-order prefix screen."""

import json
from collections import Counter

import fetch
from track_select import LIMIT, OUT, ROOT, SOURCES, classify, require, selection

SELECTION_SHA = "6925f99ad63832ac11e82ab7f335e9d6d8ba6d4bc23c52a399bdc7af294657e8"


def study():
    fetch.OUT = OUT
    fetch.CACHE = ROOT / "cache/tracks"
    fetch.COUNT = 49
    fetch.SELECTION_SHA = SELECTION_SHA
    fetch.HOSTS = tuple(SOURCES.values())
    fetch.BLOCK = 16_000_000
    fetch.LIMIT = 1_400_000_000
    return fetch


def audit(rows, *, check_files=False):
    screen = json.loads((OUT / "prefixes.json").read_bytes())
    original = study().load_list()
    require(selection(screen) == original, "Selection differs from screen")
    require(
        original == [{k: r[k] for k in original[0]} for r in rows], "Input list changed"
    )
    old = [
        r
        for label in (
            "development",
            "transfer",
            "replication",
            "edges",
            "west",
            "history",
        )
        for r in json.loads((ROOT / "studies" / label / "inputs.json").read_bytes())
    ]
    for k in ("source_sha256", "crx_sha256"):
        previous = {r[k] for r in old if k in r}
        now = [r[k] for r in rows if "problem" not in r]
        require(
            len(now) == len(set(now)) and not previous.intersection(now), "Reused data"
        )
        print(k, len(now), "new and distinct vs", len(previous), "previous")
    fresh = [r for r in rows if r["exposure"] == "fresh"]
    require(
        len(fresh) == len({r["site"] for r in fresh}) == 38, "Unexpected site count"
    )
    if check_files:
        for r in rows:
            if "problem" in r:
                continue
            prefix = screen[r["index"]]
            with fetch.path(r).open("rb") as f:
                block = f.read(LIMIT)
            require(
                fetch.sha(block) == prefix["prefix_sha256"], "First 32768 bytes changed"
            )
            require(
                all(prefix[k] == v for k, v in classify(block).items()),
                "Order metadata changed",
            )
    print(Counter((r["exposure"], r["category"]) for r in rows))
    print(
        "Successful verification against the screened prefixes"
        if check_files
        else "Checked frozen inputs"
    )
    print("CRX bytes", sum(r.get("crx_bytes", 0) for r in rows))


if __name__ == "__main__":
    study().cli(__doc__)
    audit(json.loads((OUT / "inputs.json").read_bytes()), check_files=True)

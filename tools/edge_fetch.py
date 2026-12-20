"""Acquire only files that passed the input-only stratified selection."""

import json

import fetch
from edge_select import FEEDS, OUT, ROOT, pick, selection
from fetch import sha

SCREEN = "741e58530082b57ae48dc2cddb75170f6d3c92aa4048bd56cf58ef794f0815ba"


def study():
    sample = (OUT / "screening.json").read_bytes()
    if sha(sample) != SCREEN:
        raise ValueError("Unexpected screening list")
    prior = json.loads(sample)
    prefixes = json.loads((OUT / "prefixes.json").read_bytes())
    if pick(json.loads((OUT / "inventory.json").read_bytes())) != prior:
        raise ValueError("Screening differs from inventory")
    for p, r in zip(prefixes, prior, strict=True):
        if not all(p[k] == v for k, v in r.items()):
            raise ValueError("Misaligned input")
    entries = selection(prefixes)
    inputs = (OUT / "selection.json").read_bytes()
    if not entries or json.loads(inputs) != entries:
        raise ValueError("Unexpected final selection")
    fetch.OUT = OUT
    fetch.CACHE = ROOT / "cache/edges"
    fetch.COUNT = len(entries)
    fetch.SELECTION_SHA = sha(inputs)
    fetch.HOSTS = tuple(r[0] for r in FEEDS.values())
    fetch.BLOCK = 12_500_000
    fetch.LIMIT = 2_000_000_000 - sum(p["read_bytes"] for p in prefixes)
    return fetch


if __name__ == "__main__":
    study().cli(__doc__)

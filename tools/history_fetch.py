"""Acquire only time-shifted BKG and disjoint external observations after preregistration."""

import fetch
from history_select import COUNT, HOSTS, OUT, ROOT

SELECTION_SHA = "81f0a96ac6053701a9f782de63a9c863bfffcab0685ce47c2cf58afb619d51ef"


def study():
    fetch.OUT = OUT
    fetch.CACHE = ROOT / "cache/history"
    fetch.COUNT = COUNT
    fetch.SELECTION_SHA = SELECTION_SHA
    fetch.HOSTS = HOSTS
    fetch.BLOCK = 16_000_000
    fetch.LIMIT = 4_800_000_000
    return fetch


if __name__ == "__main__":
    study().cli(__doc__)

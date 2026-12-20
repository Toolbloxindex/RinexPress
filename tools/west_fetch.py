"""Fetch only the 144 preregistered European inputs. No archive data in version control."""

import fetch
from west_select import COUNT, OUT, ROOT, SOURCES

SELECTION_SHA = "c58fce10141a7a0f8bc42004e3512adca97d77bc8279121698f846fde5e01e96"


def study():
    fetch.OUT = OUT
    fetch.CACHE = ROOT / "cache/west"
    fetch.COUNT = COUNT
    fetch.SELECTION_SHA = SELECTION_SHA
    fetch.HOSTS = SOURCES
    fetch.BLOCK = 12_500_000
    fetch.LIMIT = 2_000_000_000
    return fetch


if __name__ == "__main__":
    study().cli(__doc__)

"""Download the fixed replication list. Verify previous hashes on replay."""

import fetch
from replication_select import BKG, COUNT, GA, OUT, ROOT

SELECTION_SHA = "e29d48a7b367e45cbc27f6717c1301bf688bd0eda391bfc3f2b1a5f0d35ab3c3"


def study():
    fetch.OUT = OUT
    fetch.CACHE = ROOT / "cache/replication"
    fetch.COUNT = COUNT
    fetch.SELECTION_SHA = SELECTION_SHA
    fetch.HOSTS = (BKG, GA + "public/daily/")
    fetch.BLOCK = 12_500_000
    fetch.LIMIT = 2_500_000_000
    return fetch


if __name__ == "__main__":
    study().cli(__doc__)

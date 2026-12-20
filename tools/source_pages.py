"""Post hoc directory metadata only. Never fetch any station object."""

import argparse
import json
import time
from urllib.parse import urlencode

from fetch import ROOT, sha, write
from fixed_downloads import fetch_once, now, require
from paired_fetch import fixed
from replication_select import GA

CACHE = ROOT / "cache/source-pages"
OUT = ROOT / "studies/source-pages"
LIMIT = 32_000_000
CHARGE = 513_792_285
DAY = "2026350"


def urls():
    cases = fixed()
    dirs = list(dict.fromkeys(r["url"].rsplit("/", 1)[0] + "/" for r in cases))
    require(
        len(dirs) == 84 and DAY not in {r["group"] for r in cases},
        "Directory selection",
    )
    query = {
        "list-type": "2",
        "max-keys": "1000",
        "prefix": "public/highrate/2026/350/",
    }
    return [("IBGE", url, 500_001) for url in dirs] + [
        ("BKG", "https://igs.bkg.bund.de/root_ftp/IGS/highrate/2026/350/a/", 1_000_001),
        ("NL", "https://gnss-data.kadaster.nl/data/highrate/2026/350/", 2_000_001),
        ("GA", GA + "?" + urlencode(query), 1_000_001),
    ]


def collect(dest, links, limit, offline):
    """Serial, one attempt per assignment. Keep interrupted reservations charged."""
    dest.mkdir(exist_ok=True, parents=True)
    total = 0
    data = []
    for idx, (label, url, cap) in enumerate(links):
        log = dest / f"{idx:03d}.json"
        page = dest / f"{idx:03d}.body"
        if log.exists():
            row = json.loads(log.read_bytes())
            require(
                (row["source"], row["url"], row["cap"]) == (label, url, cap),
                "Changed URL",
            )
        else:
            require(not offline and not page.exists(), "Missing existing receipt")
            row = {
                "source": label,
                "url": url,
                "utc": now(),
                "cap": cap,
                "charged_bytes": 0,
                "observed_bytes": 0,
                "problem": "Budget",
            }
            if total + cap <= limit:
                row.update(charged_bytes=cap, problem="Interrupted")
                write(log, row)
                body, result = fetch_once(url, cap, lambda _: None)
                row.update(result, sha256=sha(body))
                page.write_bytes(body)
                time.sleep(0.20)
            write(log, row)
        total += row["charged_bytes"]
        require(
            0 <= row["observed_bytes"] <= row["charged_bytes"] <= cap
            and total <= limit,
            "Metadata charge",
        )
        if "sha256" in row:
            content = page.read_bytes()
            require(
                sha(content) == row["sha256"] and len(content) == row["observed_bytes"],
                "Metadata digest",
            )
        data.append(row)
        if idx % 10 == 9 or idx + 1 == len(links):
            print(idx + 1, "of", len(links), "charged", total, flush=True)
    return data, total


def main(offline):
    pages, charged = collect(CACHE, urls(), LIMIT, offline)
    require(CHARGE + charged <= 1_500_000_000, "Body budget")
    receipts = {
        "limit": LIMIT,
        "prior": CHARGE,
        "charged": charged,
        "cumulative": CHARGE + charged,
        "pages": pages,
    }
    OUT.mkdir(exist_ok=True, parents=True)
    record = OUT / "receipts.json"
    if record.exists():
        require(json.loads(record.read_bytes()) == receipts, "Metadata changed")
    else:
        require(not offline, "Missing receipt")
        write(record, receipts)
    print("Cumulative", CHARGE + charged, "bytes, directory bodies only")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--offline", action="store_true")
    main(p.parse_args().offline)

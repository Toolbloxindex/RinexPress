"""Station- and date-disjoint evaluation. Lists only public directory metadata."""

import argparse
import hashlib
import json
import re
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urlencode

from public_https import open_public as urlopen
from selection import EXCLUDE, ROOT, write
from selection import OUT as PRIOR

OUT = ROOT / "studies/replication"
SALT = "RinexPress writer transfer 20261220 r3"
BKG = "https://igs.bkg.bund.de/root_ftp/IGS/obs/"
GA = "https://ga-gnss-data-rinex-v1.s3.ap-southeast-2.amazonaws.com/"
DAYS = [
    "2023038",
    "2023121",
    "2023213",
    "2023289",
    "2024010",
    "2024092",
    "2024188",
    "2024315",
    "2025044",
    "2025133",
    "2025218",
    "2025353",
    "2026024",
    "2026098",
    "2026192",
    "2026273",
    "2026325",
    "2026344",
]
AUSTRALIA = ["2024112", "2024271", "2025099", "2025230", "2026075", "2026295"]
PER_DATE = 8
COUNT = (len(DAYS) + len(AUSTRALIA)) * PER_DATE


def get(url):
    for attempt in range(3):
        try:
            with urlopen(url, timeout=60) as response:
                return response.read(2**22)
        except OSError:
            if attempt == 2:
                raise
            time.sleep(2**attempt)


def australian_listing(prefix):
    query = {"list-type": "2", "prefix": prefix}
    result = []
    for _ in range(32):
        root = ET.fromstring(get(GA + "?" + urlencode(query)))
        for elem in root.iterfind(".//{*}Key"):
            if not elem.text.startswith(prefix):
                raise ValueError("Unexpected object prefix")
            result.append(elem.text.removeprefix(prefix))
        if root.findtext("{*}IsTruncated") == "false":
            return result
        query["continuation-token"] = root.find("{*}NextContinuationToken").text
    raise ValueError("Incomplete listing")


def frame():
    for day in DAYS:
        yield "BKG", day, BKG, day[:4] + "/" + day[4:] + "/", "R"
    for day in AUSTRALIA:
        yield "GA", day, GA, "public/daily/" + day[:4] + "/" + day[4:] + "/", "[RS]"


def build(where):
    result = {}
    folder = ROOT / "cache/listings"
    folder.mkdir(exist_ok=True, parents=True)
    for service, day, base, prefix, flag in frame():
        key = service + day
        cache = folder / (key + ".json")
        if cache.exists():
            result[key] = json.loads(cache.read_bytes())
            continue
        if service == "BKG":
            html = (
                (where / ("bkg" + day + ".txt")).read_bytes()
                if where
                else get(base + prefix)
            )
            names = re.findall(
                r'href="([A-Z0-9_.a-z]+)"', html.decode("utf-8", "ignore")
            )
        else:
            names = australian_listing(prefix)
        pat = r"[A-Z0-9]{9}_" + flag + "_" + day + r"0000_01D_30S_MO\.crx\.gz"
        eligible = sorted({n for n in names if re.fullmatch(pat, n)})
        result[key] = {"url": base + prefix, "filenames": eligible}
        write(cache, result[key])
        print(key, len(eligible), flush=True)
    return result


def choose(index):
    prior = json.loads((PRIOR / "selection.json").read_bytes())
    used = EXCLUDE | {r["site"] for r in prior}
    used_days = {"2025100"} | {r["group"][:7] for r in prior}
    assert not used_days.intersection(DAYS + AUSTRALIA)
    assert len(used) == 162
    result = []
    for service, day, base, prefix, flag in frame():
        listing = index[service + day]
        assert listing["url"] == base + prefix
        candidates = sorted(
            listing["filenames"],
            key=lambda n: hashlib.sha256(
                (SALT + "|" + service + "|" + n).encode("ascii")
            ).digest(),
        )
        remaining = PER_DATE
        for n in candidates:
            if n[:4] in used:
                continue
            assert re.fullmatch(
                r"[A-Z0-9]{9}_" + flag + "_" + day + r"0000_01D_30S_MO\.crx\.gz", n
            )
            used.add(n[:4])
            result.append(
                {
                    "id": len(result),
                    "cohort": service,
                    "group": day,
                    "site": n[:4],
                    "station": n[:9],
                    "url": base + prefix + n,
                }
            )
            remaining -= 1
            if remaining == 0:
                break
        if remaining:
            raise ValueError((service, day, remaining))
    assert len(result) == len({r["site"] for r in result}) == COUNT
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bkg-listings", type=Path)
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True, parents=True)
    file = OUT / "inventory.json"
    index = json.loads(file.read_bytes()) if file.exists() else build(args.bkg_listings)
    selection = choose(index)
    write(file, index)
    write(OUT / "selection.json", selection)
    for c in ("BKG", "GA"):
        rows = [r for r in selection if r["cohort"] == c]
        print(
            c,
            len(rows),
            len({r["group"] for r in rows}),
            "days",
            len({r["station"][-3:] for r in rows}),
            "country codes",
        )


if __name__ == "__main__":
    main()

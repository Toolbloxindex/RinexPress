"""Build a three-provider European sample from filenames, never file contents."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import time
from collections import Counter

from edge_select import manifest
from fetch import ROOT, sha, write
from public_https import open_public
from selection import EXCLUDE

OUT = ROOT / "studies/west"
CACHE = ROOT / "cache/west-lists"
SALT = "RinexPress 20261220 European data v4"
SPAIN = "https://datos-geodesia.ign.es/ERGNSS/diario_30s/"
FRANCE = "https://rgpdata.ign.fr/pub/data_v3/"
DUTCH = "https://gnss-data.kadaster.nl/data/daily/"
SOURCES = (SPAIN, FRANCE, DUTCH)
SAMPLING = (
    ("NSGI", 4, ["2024116", "2024326", "2025110", "2025282", "2026109", "2026291"]),
    ("IGN-1Hz", 3, ["2026244", "2026276", "2026305", "2026335"]),
    ("IGN-hourly", 3, ["2026225", "2026256", "2026288", "2026321"]),
    (
        "IGN-daily",
        4,
        ["2026182", "2026205", "2026233", "2026263", "2026296", "2026340"],
    ),
    (
        "ERGNSS",
        6,
        [
            "2023304",
            "2024048",
            "2024164",
            "2024288",
            "2025013",
            "2025126",
            "2025226",
            "2025340",
            "2026053",
            "2026163",
            "2026250",
            "2026338",
        ],
    ),
)
COUNT = sum(k * len(days) for _, k, days in SAMPLING)


def dates():
    for source, k, days in SAMPLING:
        for i, d in enumerate(days):
            pattern = r"[A-Z0-9]{9}_[RS]_" + d
            suf = "0000_01D_30S_MO"
            url = d[:4] + "/" + d[4:] + "/"
            if source == "ERGNSS":
                url = (
                    SPAIN
                    + d[:4]
                    + "/"
                    + dt.datetime.strptime(d, "%Y%j").strftime("%Y%m%d")
                    + "/"
                )
            elif source == "NSGI":
                url = DUTCH + url
            elif source == "IGN-1Hz":
                url = FRANCE + url + "data_1/"
                suf = ["0015", "0645", "1200", "1830"][i] + "_15M_01S_MO"
            else:
                url = FRANCE + url + "data_30/"
                if source == "IGN-hourly":
                    suf = ["0100", "0700", "1300", "1900"][i] + "_01H_30S_MO"
            yield source, d, k, url, pattern + suf + r"\.crx\.gz"


def collect():
    records = {}
    CACHE.mkdir(exist_ok=True, parents=True)
    for service, day, k, url, pattern in dates():
        path = CACHE / (day + ".json")
        if not path.exists():
            for it in range(3):
                try:
                    with open_public(url, timeout=60) as f:
                        if f.url != url:
                            raise ValueError("Unexpected redirect")
                        txt = f.read(64000001)
                        if len(txt) > 64000000:
                            raise ValueError("Listing size")
                    break
                except OSError:
                    if it == 2:
                        raise
                    time.sleep(2**it)
            listing = re.findall(r'(?i)href="([^"/]+)"', txt.decode("utf-8", "replace"))
            names = sorted({n for n in listing if re.fullmatch(pattern, n)})
            write(path, {"url": url, "filenames": names})
            time.sleep(0.15)
        entry = json.loads(path.read_bytes())
        if entry["url"] != url or not all(
            re.fullmatch(pattern, n) for n in entry["filenames"]
        ):
            raise ValueError(day + " cached directory mismatch")
        if day in records:
            raise ValueError("Duplicate day")
        print(service, day, len(entry["filenames"]), flush=True)
        records[day] = entry
    return records


def choose(records):
    used = set(EXCLUDE)
    seen = {"2025100"}
    for sub in ("transfer/selection", "replication/selection", "edges/screening"):
        prior = json.loads((ROOT / ("studies/" + sub + ".json")).read_bytes())
        used.update(r["site"] for r in prior)
        seen.update(r["group"][:7] for r in prior)
    if len(used) != 1178:
        raise ValueError("Check prior site lists")
    fixed = []
    for service, d, k, url, pattern in dates():
        if d in seen or records[d]["url"] != url:
            raise ValueError("Prior date or URL")
        seen.add(d)
        names = sorted(
            records[d]["filenames"],
            key=lambda n: sha((SALT + "|" + service + "|" + n).encode("ascii")),
        )
        left = k
        for n in names:
            if not re.fullmatch(pattern, n):
                raise ValueError("Invalid name")
            if n[:4] in used:
                continue
            fixed.append(
                {
                    "id": len(fixed),
                    "cohort": service,
                    "group": d,
                    "site": n[:4],
                    "station": n[:9],
                    "url": url + n,
                }
            )
            used.add(n[:4])
            left -= 1
            if left == 0:
                break
        if left:
            raise ValueError((service, d, "unfilled", left))
    if len(fixed) != len({r["site"] for r in fixed}) or len(fixed) != COUNT:
        raise ValueError("Unexpected sample")
    return fixed


def main(args):
    OUT.mkdir(exist_ok=True, parents=True)
    src = OUT / "inventory.json"
    records = json.loads(src.read_bytes()) if src.exists() else collect()
    if args.inventory:
        return
    plan = choose(records)
    manifest(src, records)
    dest = OUT / "selection.json"
    manifest(dest, plan)
    print(Counter(r["cohort"] for r in plan), len(plan), "files", len(records), "dates")
    print("Station selection sha256", sha(dest.read_bytes()))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--inventory", action="store_true")
    main(p.parse_args())

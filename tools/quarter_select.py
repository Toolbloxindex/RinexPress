"""Freeze 656 RGP names from older, already archived metadata only."""

import argparse
import json
from collections import Counter

from fetch import ROOT, sha, write
from history_select import previous
from relay_select import OUT as RELAY
from relay_select import prior, require, url
from track_select import DAYS, TEMPORAL

OUT = ROOT / "studies/quarter"
DATES = {"2026352": 4, "2026353": 13}
FRESH = {
    "ALU2",
    "ARDN",
    "BRM2",
    "CHE2",
    "CRAU",
    "DEQU",
    "FEUR",
    "FILF",
    "HOLA",
    "MELS",
    "MICH",
}
REPEATED = {"BAR2", "NGER", "TRBL", "BEUG", "BLAY", "CBLA", "EBN2", "ALPE"}
OLD_INPUTS = "6819d519702a0b039394786ef9cea5d19be3893adc02837bd5c4beb0b4f342ad"


def previous_codes():
    data = (RELAY / "inputs.json").read_bytes()
    require(sha(data) == OLD_INPUTS, "Prior relay manifest changed")
    old = json.loads(data)
    sites = prior()
    sites.update(r["site"] for r in old)
    _, _, dates = previous()
    for part in ("history/selection", "tracks/screening", "relay/inputs"):
        items = json.loads((ROOT / "studies" / (part + ".json")).read_bytes())
        dates.update(r["group"] for r in items)
    dates.update(d for days in DAYS.values() for d in days)
    dates.update(TEMPORAL)
    require(
        len(sites) == 1639 and len(dates) == 188 and set(DATES).isdisjoint(dates),
        "Reused or missing dates",
    )
    return old, sites


def panels():
    rows, seen = previous_codes()
    calendar = json.loads((RELAY / "inventory.json").read_bytes())["2026351"][
        "calendar"
    ]
    fresh = [name for name in sorted(calendar) if name[:4] not in seen]
    repeated = sorted(
        {
            r["url"].rsplit("/", 1)[1][:11]
            for r in rows
            if r["group"] == "2026351" and r["role"] == "main"
        }
    )
    for names, required in ((fresh, FRESH), (repeated, REPEATED)):
        require(
            {n[:4] for n in names} == required and len(names) == len(required),
            "Station list",
        )
    return {"fresh": fresh, "repeat": repeated}


def selection():
    names = panels()
    records = []
    for group, first in DATES.items():
        for exposure, stations in names.items():
            hours = range(first, first + 6) if exposure == "fresh" else (10, 22)
            for station in stations:
                for hour in hours:
                    for m in (0, 15, 30, 45):
                        slot = f"{hour:02}{m:02}"
                        filename = f"{station}_{group}{slot}_15M_01S_MO.crx.gz"
                        records.append(
                            {
                                "id": len(records),
                                "site": station[:4],
                                "station": station[:9],
                                "cohort": "IGN-1Hz",
                                "exposure": exposure,
                                "source": station[10],
                                "group": group,
                                "slot": slot,
                                "url": url(group) + filename,
                            }
                        )
    require(
        Counter(r["exposure"] for r in records) == {"fresh": 528, "repeat": 128},
        "Schedule",
    )
    require(len({r["url"] for r in records}) == 656, "Repeated URL")
    return records


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    args = p.parse_args()
    rows = selection()
    path = OUT / "selection.json"
    if args.check:
        require(json.loads(path.read_bytes()) == rows, "Changed schedule")
    else:
        require(not path.exists(), "Already fixed")
        write(path, rows)
    print("Selected", len(rows), "without any new listings.", sha(path.read_bytes()))

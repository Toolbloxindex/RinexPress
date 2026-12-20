"""Choose Australian observation station-hours using names only."""

import argparse
import json
import re
from collections import Counter, defaultdict

from fetch import ROOT, sha, write
from paired_select import ELIGIBLE, assignments, excluded, require
from replication_select import GA

OUT = ROOT / "studies/australia"
CACHE = ROOT / "cache/australia"
SALT = "RinexPress Australian observation clocks 20261226 v1"
HOURS = ("00", "13", "06", "19", "03", "16", "09", "22")
MINUTES = ("00", "15", "30", "45")
FILE = re.compile(
    r"([A-Z0-9]{4}\d{2}AUS_[RS])_(\d{7})(\d{2})(00|15|30|45)_15M_01S_MO\.crx\.gz"
)


def rank(value):
    return sha((SALT + "|" + value).encode("ascii"))


def prior():
    codes, days = excluded()
    codes.update(ELIGIBLE)
    days.update(r["group"] for r in assignments())
    days.add("2026350")
    require(len(codes) == 1664 and len(days) == 205, "Previous exposures changed")
    return sorted(codes), sorted(days)


def schedule():
    _, seen = prior()
    choices = []
    for i, hh in enumerate(HOURS):
        options = {f"2026{d:03d}" for d in range(12 + 42 * i, 54 + 42 * i)} - set(seen)
        day = min(options, key=rank)
        choices.append(
            {"day": day, "hour": hh, "prefix": f"public/highrate/2026/{day[4:]}/{hh}/"}
        )
    return choices


def stations(item, files, excluded):
    require(files == sorted(set(files)), "Duplicate or unsorted inventory")
    candidates = defaultdict(set)
    for name in files:
        hit = FILE.fullmatch(name)
        require(
            hit and hit[2] == item["day"] and hit[3] == item["hour"],
            "Unexpected inventory key",
        )
        if hit[1][:4] not in excluded:
            candidates[hit[1]].add(hit[4])
    result = {}
    for prefix in sorted(candidates, key=rank):
        if candidates[prefix] == set(MINUTES):
            result.setdefault(prefix[:4], prefix)
    return result


def selection(inventory):
    codes, _ = prior()
    plans = schedule()
    require(sorted(inventory) == [q["day"] for q in plans], "Date coverage")
    eligible = {q["day"]: stations(q, inventory[q["day"]], codes) for q in plans}
    # Match the most constrained dates first. A station can fill only one slot.
    order = sorted(inventory, key=lambda d: (len(eligible[d]), d))
    priority = {
        day: sorted(eligible[day], key=lambda s: rank(day + "|" + s)) for day in order
    }
    held = {}

    def assign(day, k, visited):
        for code in priority[day]:
            if code in visited:
                continue
            visited.add(code)
            if code not in held or assign(*held[code], visited):
                held[code] = (day, k)
                return True
        return False

    for day in order:
        for index in range(8):
            require(assign(day, index, set()), "No disjoint 64-station assignment")
    require(len(held) == 64, "Site coverage")
    by_slot = {v: k for k, v in held.items()}
    out = []
    for item in plans:
        date, hour = item["day"], item["hour"]
        for index in range(8):
            site = by_slot[(date, index)]
            prefix = eligible[date][site]
            for minute in MINUTES:
                slot = hour + minute
                name = f"{prefix}_{date}{slot}_15M_01S_MO.crx.gz"
                require(name in inventory[date], "Selected path absent")
                out.append(
                    {
                        "id": len(out),
                        "site": site,
                        "station": prefix[:9],
                        "source": prefix[-1],
                        "cohort": "GA-1Hz",
                        "exposure": "fresh",
                        "group": date,
                        "slot": slot,
                        "url": GA + item["prefix"] + name,
                    }
                )
    require(
        len(out) == 256 and Counter(r["site"] for r in out) == {s: 4 for s in held},
        "Quarter count",
    )
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    args = p.parse_args()
    inventory = json.loads((OUT / "inventory.json").read_bytes())
    codes, days = prior()
    inputs = {
        "excluded.json": {"codes": codes, "days": days},
        "schedule.json": schedule(),
        "selection.json": selection(inventory),
    }
    for name, expected in inputs.items():
        dest = OUT / name
        if args.check:
            require(json.loads(dest.read_bytes()) == expected, "Assignment changed")
        else:
            require(not dest.exists(), "Already assigned")
            write(dest, expected)
    print(
        "Fixed 64 stations, eight dates and 256 quarters",
        sha((OUT / "selection.json").read_bytes()),
    )

"""Inventory high-rate RGP 15-minute observations from directory metadata only."""

import argparse
import json
import re
import time
from collections import Counter, defaultdict

from edge_select import manifest
from fetch import ROOT, sha, write
from history_select import previous
from public_https import open_public
from track_select import DAYS, TEMPORAL, require
from west_select import FRANCE

OUT = ROOT / "studies/relay"
CACHE = ROOT / "cache/relay-lists"
SALT = "RinexPress 20261220 1Hz backfill v1"
# First scheduled UTC hour. The main panel also takes the hour 12 hours later.
SCHEDULE = {
    "2026293": 0,
    "2026300": 3,
    "2026313": 6,
    "2026323": 9,
    "2026330": 1,
    "2026339": 4,
    "2026346": 7,
    "2026351": 10,
}
RECORD = re.compile(
    r'href="([A-Z0-9]{9}_[RS]_[0-9]{11}_15M_01S_MO\.crx\.gz)"'
    r"[^\n]*?</a></td><td[^>]*>[^<]*</td><td[^>]*>\s*([0-9.]+[KMG]?)\s*</td>"
)
NAME = re.compile(r'href="([A-Z0-9]{9}_[RS]_[0-9]{11}_15M_01S_MO\.crx\.gz)"')


def prior():
    _, sites, seen = previous()
    for path in ("history/selection", "tracks/screening"):
        rows = json.loads((ROOT / "studies" / (path + ".json")).read_bytes())
        sites.update(r["site"] for r in rows)
        seen.update(r["group"] for r in rows)
    seen.update(d for days in DAYS.values() for d in days)
    seen.update(TEMPORAL)
    require(len(sites) == 1571, "Prior site list changed")
    require(set(SCHEDULE).isdisjoint(seen), "Previous date")
    return sites


def url(day):
    return FRANCE + day[:4] + "/" + day[4:] + "/data_1/"


def estimate(labels):
    """Treat rounded labels conservatively, allowing one final digit either way."""
    totals = [0, 0, 0]
    for label, count in labels.items():
        match = re.fullmatch(r"([0-9]+)(?:\.([0-9]))?([KMG]?)", label)
        require(match is not None, "Size label")
        whole, frac, unit = match.groups()
        factor = {"": 1, "K": 1024, "M": 1024**2, "G": 1024**3}[unit]
        digits = int(whole) * 10 + int(frac or 0)
        error = 0 if unit == "" else (1 if frac else 10)
        values = (
            max(0, digits - error) * factor // 10,
            (digits * factor + 5) // 10,
            ((digits + error) * factor + 9) // 10,
        )
        for i, v in enumerate(values):
            totals[i] += v * count
    return dict(zip(("lower", "nominal", "upper"), totals))


def slot(i):
    return f"{i // 4:02d}{(i % 4) * 15:02d}"


def expand(day, masks):
    out = []
    for station, value in masks.items():
        require(
            re.fullmatch(r"[A-Z0-9]{9}_[RS]", station)
            and re.fullmatch(r"[0-9a-f]{24}", value),
            "Station calendar",
        )
        for idx in range(96):
            if int(value, 16) & (1 << idx):
                out.append(f"{station}_{day}{slot(idx)}_15M_01S_MO.crx.gz")
    return sorted(out)


def name_hash(names):
    return sha("\n".join(sorted(names)).encode("ascii"))


def parse(day, data):
    text = data.decode("utf-8", "replace")
    pairs = RECORD.findall(text)
    names = NAME.findall(text)
    require(
        len(pairs) > 0
        and [n for n, _ in pairs] == names
        and len(names) == len(set(names)),
        "Incomplete size metadata",
    )
    calendar = defaultdict(int)
    off_grid = []
    labels = Counter()
    for n, size in pairs:
        require(n[12:19] == day, "Wrong date")
        k = int(n[19:21]) * 4 + int(n[21:23]) // 15
        if 0 <= k < 96 and n[19:23] == slot(k):
            calendar[n[:11]] |= 1 << k
        else:
            off_grid.append(n)
        labels[size] += 1
    masks = {key: f"{value:024x}" for key, value in sorted(calendar.items())}
    require(sorted(names) == sorted(expand(day, masks) + off_grid), "Calendar mismatch")
    return {
        "url": url(day),
        "listing_bytes": len(data),
        "listing_sha256": sha(data),
        "names_sha256": name_hash(names),
        "files": len(names),
        "sites": len({n[:4] for n in names}),
        "calendar": masks,
        "off_grid": sorted(off_grid),
        "size_counts": dict(sorted(labels.items())),
        "volume": estimate(labels),
    }


def inventory():
    CACHE.mkdir(exist_ok=True, parents=True)
    records = {}
    for day in SCHEDULE:
        path = CACHE / (day + ".json")
        if not path.exists():
            for attempt in range(3):
                try:
                    with open_public(url(day), 90) as f:
                        require(f.url == url(day), "Redirect")
                        body = f.read(40_000_001)
                        require(len(body) <= 40_000_000, "Listing cap")
                    break
                except OSError:
                    if attempt == 2:
                        raise
                    time.sleep(2**attempt)
            write(path, parse(day, body))
            time.sleep(0.5)
        entry = json.loads(path.read_bytes())
        records[day] = entry
        print(day, entry["files"], "files", entry["sites"], "stations", flush=True)
    return records


def choose(records):
    used = prior()
    rows = []
    for index, (day, hour) in enumerate(SCHEDULE.items()):
        r = records[day]
        names = expand(day, r["calendar"]) + r["off_grid"]
        require(len(names) == len(set(names)), "Duplicate quarter")
        require(
            r["url"] == url(day)
            and len(names) == r["files"] == sum(r["size_counts"].values())
            and r["names_sha256"] == name_hash(names)
            and estimate(r["size_counts"]) == r["volume"],
            "Calendar check",
        )
        require(r["sites"] == len({n[:4] for n in names}), "Unique sites")
        starts = [4 * hour, 4 * (hour + 12)]
        mask = sum(15 << s for s in starts)
        ranked = sorted(
            (
                k
                for k, v in r["calendar"].items()
                if int(v, 16) & mask == mask and k[:4] not in used
            ),
            key=lambda key: sha((SALT + "|" + day + "|" + key).encode("ascii")),
        )
        sites = []
        for k in ranked:
            if k[:4] not in used:
                sites.append(k)
                used.add(k[:4])
                if len(sites) == 8 + (index % 2 == 0):
                    break
        require(
            len(sites) == 8 + (index % 2 == 0),
            "Insufficient fresh complete station-hours " + day,
        )
        for j, k in enumerate(sites):
            role = "main" if j < 8 else "loopback"
            for start in starts if role == "main" else starts[:1]:
                for q in range(start, start + 4):
                    filename = f"{k}_{day}{slot(q)}_15M_01S_MO.crx.gz"
                    rows.append(
                        {
                            "id": len(rows),
                            "site": k[:4],
                            "station": k[:9],
                            "cohort": "IGN-1Hz",
                            "group": day,
                            "role": role,
                            "slot": slot(q),
                            "url": url(day) + filename,
                        }
                    )
    require(
        len({r["url"] for r in rows}) == len(rows) == 528
        and len({r["site"] for r in rows}) == 68,
        "Panel coverage",
    )
    return rows


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    args = p.parse_args()
    prior()
    OUT.mkdir(exist_ok=True, parents=True)
    source = OUT / "inventory.json"
    dest = OUT / "selection.json"
    if args.check:
        require(source.exists() and dest.exists(), "Missing inventories")
    inv = json.loads(source.read_bytes()) if source.exists() else inventory()
    manifest(source, inv)
    panel = choose(inv)
    manifest(dest, panel)
    print(
        Counter(r["role"] for r in panel),
        "from",
        len({r["site"] for r in panel}),
        "disjoint station codes",
    )
    print("Selection digest", sha(dest.read_bytes()))

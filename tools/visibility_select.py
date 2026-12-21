"""An immutable set of previously unprobed public Australian station names."""

import argparse
import hashlib
import json
import re
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "studies/visibility"
CACHE = ROOT / "cache/visibility"
PREVIOUS = ROOT / "studies/australia"
BASE = "https://ga-gnss-data-rinex-v1.s3.ap-southeast-2.amazonaws.com"
SALT = "RinexPress public visibility 20261221 v1|"
FIRST = int(datetime(2026, 12, 21, 1, 15, tzinfo=UTC).timestamp())
END = int(datetime(2026, 12, 21, 2, 12, tzinfo=UTC).timestamp())
DELAYS = (60, 150, 300, 600)
MAX_ATTEMPTS = 130
PINS = {
    "inventory": "4bc4c34f2b577d1f94b24329c571c037abbe896a0cbb9340fa3d626833c22c9a",
    "excluded": "78c53451ac2c92acd16391369bafe2accf445353b2a3c71aca96bfbc2897e4c9",
    "selection": "d8bcec6c913c8c0aa4391aed8db3d5f75ee8350fbd2cbe25c75beed699a339b5",
    "inputs": "fd3e20fcdd0773e27e583d8330f2337f1b3f1a1439c1d3725d5b383c1b01adc3",
}
PROTOCOL = "dbbbc8c7848fbd1f28dbd7280cab9e8191c8bc221c4b9523c5a7c341f7730ea5"


def require(ok, why):
    if not ok:
        raise ValueError(why)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path, digest=None):
    data = path.read_bytes()
    if digest:
        require(digest == sha(data), "Different input " + path.name)
    return json.loads(data)


def previous(name):
    return read(PREVIOUS / (name + ".json"), PINS[name])


def serialize(obj):
    return (json.dumps(obj, indent=2, allow_nan=False) + "\n").encode()


def save(path, data, check=False):
    if check or path.exists():
        require(path.read_bytes() == data, "Evidence changed " + path.name)
    else:
        with path.open("xb") as f:
            f.write(data)


def selection():
    lock = read(OUT / "plan.lock.json")
    require(
        lock["snapshot"] == read(OUT / "plan.json", PROTOCOL)
        and lock["sha256"] == PROTOCOL,
        "Protocol",
    )
    old = set(previous("excluded")["codes"]) | {
        r["site"] for r in previous("selection")
    }
    require(len(old) == 1728, "Exclusion count")
    days = previous("inventory")
    require(len(days) == 8, "Prior hours")
    exposure = Counter()
    for names in days.values():
        roster = Counter(n[:11] for n in names if n[10] == "S" and n[:4] not in old)
        exposure.update(prefix for prefix, n in roster.items() if n == 4)
    remaining = [key for key, days in exposure.items() if days == 8]
    require(len(remaining) == len({s[:4] for s in remaining}) == 37, "Roster count")
    stations = sorted(remaining, key=lambda name: sha((SALT + name).encode("ascii")))[
        :8
    ]
    rows = []
    for i, slot in enumerate(["0100", "0115", "0130", "0145"]):
        for prefix in stations:
            require(re.fullmatch(r"[A-Z0-9]{4}\d{2}AUS_S", prefix), "Station prefix")
            filename = f"{prefix}_2026355{slot}_15M_01S_MO.crx.gz"
            rows.append(
                {
                    "id": len(rows),
                    "station": prefix[:4],
                    "slot": slot,
                    "close_utc": FIRST + 900 * i,
                    "url": BASE + "/public/highrate/2026/355/01/" + filename,
                }
            )
    record = previous("inputs")[224]
    known = {
        k: record[k]
        for k in ("id", "station", "slot", "published_bytes", "source_sha256", "url")
    }
    require(
        known["source_sha256"]
        == "417f39c7bfab61e96dbdabf8de30f07f65eb660c212f431cf643b498aee6ba22"
        and known["published_bytes"] == 1070364,
        "Control",
    )
    return {"protocol": PROTOCOL, "prior": PINS, "control": known, "assignments": rows}


def schedule(data):
    yield {
        "purpose": "first_control",
        "id": 224,
        "target": None,
        "delay": None,
        "url": data["control"]["url"],
    }
    for q in range(4):
        for index, delay in enumerate(DELAYS):
            for rank in range(8):
                row = data["assignments"][8 * q + (rank + q + index) % 8]
                yield {
                    "purpose": "target",
                    "id": row["id"],
                    "target": row["close_utc"] + delay,
                    "delay": delay,
                    "url": row["url"],
                }
    yield {
        "purpose": "last_control",
        "id": 224,
        "target": None,
        "delay": None,
        "url": data["control"]["url"],
    }


def fixed():
    value = selection()
    require(value == read(OUT / "selection.json"), "Changed schedule")
    return value


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    args = p.parse_args()
    save(OUT / "selection.json", serialize(selection()), args.check)
    data = fixed()
    require(len(list(schedule(data))) == MAX_ATTEMPTS, "Request budget")
    print([x["station"] for x in data["assignments"][:8]], sha(serialize(data)))

"""Supplemental first-epoch order counts. Never read trial sizes or timings."""

import argparse
import json
import re
import zlib
from collections import Counter, defaultdict

from fetch import sha, write
from track_fetch import study
from track_select import LIMIT, OUT, classify, require


def read_labels(raw):
    labels = {}
    counts = {}
    system = None
    for line in raw.splitlines():
        if not line[60:].startswith(b"SYS / # / OBS TYPES"):
            continue
        if line[:1].strip():
            system = line[:1]
            require(system not in counts, "Repeated observation schema")
            counts[system] = int(line[3:6])
            labels[system] = []
        require(system in labels, "Missing first header record")
        labels[system].extend(line[7:60].split())
    for key, names in labels.items():
        require(len(names) == counts[key], "Unexpected observation count")
        require(
            all(re.fullmatch(rb"[A-Z][0-9][A-Z0-9]", name) for name in names),
            "Unexpected observation label",
        )
    return labels


def explain(prefix, screen):
    registered = classify(prefix)
    require(all(screen[k] == v for k, v in registered.items()), "Screen changed")
    raw = zlib.decompressobj(wbits=31).decompress(prefix, 262144)
    stop = re.search(rb"(?m)^.{60}END OF HEADER[^\n]*\n", raw)
    require(stop is not None, "Missing header")
    schema = read_labels(raw[: stop.end()])
    lines = raw[stop.end() :].splitlines()
    channels = defaultdict(Counter)
    totals = Counter()
    for i in range(registered["satellites"]):
        sat = lines[0][41 + 3 * i : 44 + 3 * i]
        for name, token in zip(schema[sat[:1]], lines[2 + i].split(b" ")):
            m = re.fullmatch(rb"([0-9])&-?[0-9]+", token)
            if m:
                order = m[1].decode("ascii")
                channels[name[:1].decode("ascii")][order] += 1
                totals[order] += 1
    require(dict(totals) == registered["orders"], "Changed reset total")
    return {k: dict(sorted(v.items())) for k, v in sorted(channels.items())}


def build():
    rows = json.loads((OUT / "inputs.json").read_bytes())
    screen = json.loads((OUT / "prefixes.json").read_bytes())
    source = study()
    require(
        source.load_list()
        == [
            {
                k: r[k]
                for k in (
                    "id",
                    "index",
                    "cohort",
                    "group",
                    "site",
                    "station",
                    "url",
                    "exposure",
                    "category",
                )
            }
            for r in rows
        ],
        "Selection changed",
    )
    result = []
    for row in rows:
        rec = screen[row["index"]]
        with source.path(row).open("rb") as file:
            prefix = file.read(LIMIT)
        require(
            sha(prefix) == rec["prefix_sha256"] and row["site"] == rec["site"],
            "Wrong source",
        )
        result.append(
            {
                "id": row["id"],
                "site": row["site"],
                "exposure": row["exposure"],
                "group": row["group"],
                "category": row["category"],
                "receiver": row["receiver"],
                "orders": rec["orders"],
                "by_observable": explain(prefix, rec),
            }
        )
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    args = p.parse_args()
    path = OUT / "channels.json"
    values = build()
    if args.check:
        require(json.loads(path.read_bytes()) == values, "Changed channel mapping")
    else:
        require(not path.exists(), "Use a fresh destination")
        write(path, values)
    for (exposure, category), n in Counter(
        (r["exposure"], r["category"]) for r in values
    ).items():
        panel = [
            r for r in values if (r["exposure"], r["category"]) == (exposure, category)
        ]
        mix = [r["orders"].get("1", 0) / sum(r["orders"].values()) for r in panel]
        print(exposure, category, n, "order one range", min(mix), max(mix))

"""Diagnose differences between assigned paths and later public listings."""

import argparse
import json
import re
from collections import Counter, defaultdict
from urllib.parse import unquote
from xml.etree import ElementTree

from fetch import ROOT, sha, write
from paired_select import ELIGIBLE, TABLE, excluded
from source_pages import CACHE, CHARGE, OUT, require, urls

PRODUCTS = ("MO.crx.gz", "MN.rnx.gz")
IBGE = re.compile(
    r'href="([^"/]+\.gz)"[^>]*>[^<]+</a></td><td[^>]*>\s*([^<]+?)\s*</td><td[^>]*>\s*([^<]+?)\s*</td>'
)
NAME = re.compile(
    r"([A-Z0-9]{4})([A-Z0-9]{5}_[RS])_(\d{7})(\d{4})_15M_(?:01S_)?(M[NO]\.(?:rnx|crx)\.gz)"
)


def load(path):
    return json.loads(path.read_bytes())


def extract(page, file):
    raw = file.read_bytes()
    require(sha(raw) == page["sha256"], "Page identity")
    text = raw.decode("utf8", "replace")
    names = {}
    if page["source"] == "IBGE":
        listed = re.findall(r'href="([^"/]+\.gz)"', text)
        for name, stamp, size in IBGE.findall(text):
            names[name] = (stamp, size)
        require(set(listed) == set(names), "Missed published name")
    elif page["source"] == "GA":
        require(b"<!DOCTYPE" not in raw and b"<!ENTITY" not in raw, "XML declaration")
        root = ElementTree.fromstring(raw)
        for obj in root.iterfind(".//{*}Contents"):
            key = obj.findtext("{*}Key").split("/")[-1]
            names[key] = (obj.findtext("{*}LastModified"), obj.findtext("{*}Size"))
    else:
        for path in re.findall(r'href=["\x27]([^"\x27]+)["\x27]', text):
            key = unquote(path).split("/")[-1]
            if key.endswith(".gz"):
                names[key] = (None, None)
    return names


def roster(names):
    codes = defaultdict(set)
    products = Counter()
    for name in names:
        hit = NAME.fullmatch(name)
        if hit:
            code, _, day, slot, product = hit.groups()
            products[product] += 1
            codes[code].add((day, slot, product))
    combined = {
        site: sum(
            (day, slot, PRODUCTS[1]) in values
            for day, slot, tag in values
            if tag == PRODUCTS[0]
        )
        for site, values in codes.items()
    }
    return {
        "size": len(names),
        "index_sha256": sha("\n".join(sorted(names)).encode()),
        "products": dict(products),
        "paired": dict(sorted(combined.items())),
    }


def diagnose(row, names):
    key = row["url"].split("/")[-1]
    related = [n for n in names if n.startswith(row["site"])]
    candidates = [n for n in related if row["group"] + row["slot"] in n]
    result = {"id": row["id"], "observed": row.get("problem", "accepted")}
    if key in names:
        stamp, size = names[key]
        return result | {"state": "listed", "timestamp": stamp, "size_label": size}
    if not related:
        return result | {"state": "code_absent"}
    if not candidates:
        return result | {"state": "slot_absent"}
    tag = key[-9:]
    same = [n for n in candidates if n.endswith(tag)]
    if not same:
        return result | {"state": "product_absent"}
    return result | {"state": "alternative_name", "names": same}


def digest(raw=False):
    pages = load(OUT / "receipts.json")
    inputs = load(ROOT / "studies/paired/inputs.json")
    require(
        CHARGE == pages["prior"]
        and CHARGE + pages["charged"] == pages["cumulative"] <= 1_500_000_000
        and pages["charged"] == sum(p["charged_bytes"] for p in pages["pages"]),
        "Body budget",
    )
    directory_rows = []
    cases = []
    for i, (page, (provider, url, cap)) in enumerate(
        zip(pages["pages"], urls(), strict=True)
    ):
        require(
            (page["source"], page["url"], page["cap"]) == (provider, url, cap),
            "Coverage",
        )
        if raw:
            names = (
                extract(page, CACHE / f"{i:03d}.body") if not page["problem"] else {}
            )
            directory_rows.append(roster(names))
            if provider == "IBGE":
                for case in inputs[8 * i : 8 * i + 8]:
                    require(case["url"].rsplit("/", 1)[0] + "/" == url, "Wrong hour")
                    outcome = diagnose(case, names)
                    if page["problem"]:
                        outcome["state"] = "unavailable_page"
                    cases.append(outcome)
    if not raw:
        directory_rows = load(OUT / "roster.json")
        cases = load(OUT / "paths.json")
    require(
        len(directory_rows) == 87 and len(cases) == 672,
        "Expected 87 pages and 672 paths",
    )
    exposure = excluded()[0] | ELIGIBLE
    brazil = set().union(*(set(d["paired"]) for d in directory_rows[:84]))
    cross = Counter()
    bysite = defaultdict(Counter)
    stamps = Counter()
    for row, status in zip(inputs, cases, strict=True):
        require(
            row["id"] == status["id"]
            and row.get("problem", "accepted") == status["observed"],
            "Changed admission",
        )
        key = status["observed"] + " / " + status["state"]
        cross[key] += 1
        bysite[row["site"]][key] += 1
        if status["state"] == "listed":
            stamp = status.get("timestamp", "")[:10]
            stamps[stamp] += 1
    extra = {}
    for i in range(84, 87):
        row = directory_rows[i]
        counts = row["paired"]
        extra[pages["pages"][i]["source"]] = {
            "objects": row["size"],
            "products": row["products"],
            "stations": len(counts),
            "unprobed": sorted(set(counts) - exposure),
            "pairs": sum(counts.values()),
            "fresh_paired_sites": sorted(
                s for s, n in counts.items() if s not in exposure and n
            ),
        }
    summary = {
        "body_bytes": pages["charged"],
        "cumulative": pages["cumulative"],
        "usability": dict(sorted(cross.items())),
        "by_site": dict(sorted(bysite.items())),
        "ibge": {
            "codes": len(brazil),
            "unlisted": sorted(brazil - set(TABLE)),
            "table_only": sorted(set(TABLE) - brazil),
            "unprobed": sorted(brazil - exposure),
            "posted_dates": dict(sorted(stamps.items())),
        },
        "other_sources": extra,
    }
    for file, value in (
        ("summary", summary),
        ("paths", cases),
        ("roster", directory_rows),
    ):
        path = OUT / (file + ".json")
        if path.exists() or not raw:
            require(load(path) == value, "Changed results")
        else:
            write(path, value)
    print("Cumulative", summary["cumulative"], "diagnostic", summary["body_bytes"])
    print("Original outcomes by listing status", summary["usability"])
    print("IBGE future candidates", summary["ibge"]["unprobed"])
    for key, r in extra.items():
        print(
            key,
            r["products"],
            r["stations"],
            len(r["unprobed"]),
            r["pairs"],
            len(r["fresh_paired_sites"]),
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    digest(not p.parse_args().check)

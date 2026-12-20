"""Freeze a natural mixed-order screen using headers and first arc declarations."""

import argparse
import concurrent.futures
import datetime as dt
import json
import re
import time
import zlib
from collections import Counter
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from edge_select import manifest
from fetch import ROOT, sha, write
from history_select import previous
from public_https import context, open_public
from west_select import SPAIN

OUT = ROOT / "studies/tracks"
CACHE = ROOT / "cache/track-screen"
ORIGINALS = ("SPAB", "TALV", "SMDV")
SALT = "RinexPress 20261220 order declarations v1"
LIMIT = 32768
SOURCES = {
    "RGAPA": "https://rgapa.cartografia.asturias.es/descargas/daily/30sec/",
    "ERGNSS": SPAIN,
    "ITACyL": "https://ftp.itacyl.es/RINEX/diario_30s/",
    "ISPRA": "https://gnss.isprambiente.it/post2024/rinex/",
    "GRAFCAN": "https://gnss.grafcan.es/RNX3/Diario30s/",
}
DAYS = {
    "RGAPA": ["2024019", "2024254", "2025084", "2025273", "2026060", "2026306"],
    "ERGNSS": ["2024015", "2024250", "2025080", "2025269", "2026056", "2026301"],
    "ITACyL": ["2024017", "2024252", "2025082", "2025271", "2026058", "2026304"],
    "ISPRA": ["2024021", "2024256", "2025086", "2025275", "2026062", "2026308"],
    "GRAFCAN": ["2026271"],
}
TEMPORAL = ["2024065", "2024320", "2025146", "2026280"]


def require(ok, label):
    if not ok:
        raise ValueError(label)


def seeded(key, text):
    return sha((SALT + "|" + key + "|" + text).encode("ascii"))


def exclusions():
    _, sites, seen = previous()
    more = json.loads((ROOT / "studies/history/selection.json").read_bytes())
    sites.update(r["site"] for r in more)
    seen.update(r["group"] for r in more)
    require(len(sites) == 1455 and len(seen) == 151, "Prior inventory changed")
    dates = [d for days in DAYS.values() for d in days] + TEMPORAL
    require(
        len(set(dates)) == len(dates) and set(dates).isdisjoint(seen), "Reused date"
    )
    return sites


def url_for(label, day, site=None):
    base = SOURCES[label]
    date = dt.datetime.strptime(day, "%Y%j")
    if label == "ERGNSS":
        return base + date.strftime("%Y/%Y%m%d/")
    if label == "GRAFCAN":
        require(re.fullmatch(r"[A-Z0-9]{4}", site or ""), "Bad folder")
        return base + site + "/" + date.strftime("%Y/%m/%d/")
    return base + date.strftime("%Y/%j/")


def name_pattern(day):
    return r"[A-Z0-9]{9}_[RS]_" + day + r"0000_01D_30S_MO\.crx\.gz"


def links(url):
    path = CACHE / (sha(url.encode()) + ".json")
    if path.exists():
        r = json.loads(path.read_bytes())
        require(r["url"] == url, "Different listing")
        return r
    for attempt in range(3):
        try:
            with open_public(url, 35) as f:
                require(f.url == url, "Unexpected redirect")
                data = f.read(4_000_001)
                require(len(data) <= 4_000_000, "Listing too large")
            names = re.findall(r'(?i)href="([^"]+)"', data.decode("utf-8", "replace"))
            r = {"url": url, "links": names}
            break
        except (OSError, ValueError) as e:
            r = {
                "url": url,
                "links": [],
                "error": type(e).__name__ + str(getattr(e, "code", "")),
            }
            if isinstance(e, HTTPError) and e.code == 404:
                break
            time.sleep(2**attempt)
    time.sleep(0.25)
    write(path, r)
    return r


def inventory():
    used = exclusions()
    records = {}
    CACHE.mkdir(exist_ok=True, parents=True)
    for service, days in DAYS.items():
        days = days + (TEMPORAL if service == "ERGNSS" else [])
        sites = [None]
        if service == "GRAFCAN":
            listing = links(SOURCES[service])
            sites = sorted(
                {
                    link.split("/")[-2]
                    for link in listing["links"]
                    if re.fullmatch(r"/RNX3/Diario30s/[A-Z0-9]{4}/", link)
                }
            )
            records["GRAFCAN"] = {"sites": sites, "error": listing.get("error")}
        for day in days:
            files, errors = [], {}
            for site in sites:
                if site in used:
                    continue
                page = links(url_for(service, day, site))
                if "error" in page:
                    errors[page["url"]] = page["error"]
                for link in page["links"]:
                    file = link.rsplit("/", 1)[-1]
                    if re.fullmatch(name_pattern(day), file) and (
                        site is None or file[:4] == site
                    ):
                        files.append(file)
            records[day] = {
                "service": service,
                "files": sorted(set(files)),
                "errors": errors,
            }
            print(
                service,
                day,
                len(files),
                "files",
                len(errors),
                "listing failures",
                flush=True,
            )
    return records


def choose(records):
    used = exclusions()
    rows = []

    def add(service, day, name, cohort):
        site = name[:4]
        rows.append(
            {
                "index": len(rows),
                "cohort": service,
                "group": day,
                "site": site,
                "station": name[:9],
                "url": url_for(service, day, site) + name,
                "exposure": cohort,
            }
        )

    for service, days in DAYS.items():
        choices = {}
        for day in days:
            r = records[day]
            require(r["service"] == service, "Service changed")
            for name in r["files"]:
                require(re.fullmatch(name_pattern(day), name), "Filename")
                if name[:4] not in used:
                    choices.setdefault(name[:4], []).append((day, name))
        for site in sorted(choices, key=lambda x: seeded("site", x))[:64]:
            day, name = min(choices[site], key=lambda t: seeded("file", t[1]))
            add(service, day, name, "fresh")
            used.add(site)
    for day in TEMPORAL:
        for site in ORIGINALS:
            names = [name for name in records[day]["files"] if name[:4] == site]
            if names:
                name = min(names, key=lambda t: seeded("file", t))
                require(re.fullmatch(name_pattern(day), name), "Temporal filename")
                add("ERGNSS", day, name, "temporal")
    return rows


def classify(block):
    """Read declared orders only from the first ordinary epoch's satellite rows."""
    raw = zlib.decompressobj(wbits=31).decompress(block, 262144)
    if b"CRINEX" not in raw[:160]:
        return {"category": "unreadable"}
    end = re.search(rb"(?m)^.{60}END OF HEADER[^\n]*\n", raw)
    if not end:
        return {"category": "short"}
    schema = {}
    for line in raw[: end.end()].splitlines():
        if (
            line[60:].startswith(b"SYS / # / OBS TYPES")
            and line[:1] != b" "
            and line[3:6].strip().isdigit()
        ):
            schema[line[:1]] = int(line[3:6])
    lines = raw[end.end() :].splitlines()
    if (
        len(lines) < 3
        or not lines[0].startswith(b">")
        or lines[0][31:32] not in (b"0", b"1")
        or not lines[0][32:35].strip().isdigit()
    ):
        return {"category": "no_epoch"}
    n = int(lines[0][32:35])
    if not 1 <= n <= 256 or len(lines) < n + 3:
        return {"category": "short"}
    orders = Counter()
    for i, line in enumerate(lines[2 : n + 2]):
        sat = lines[0][41 + 3 * i : 44 + 3 * i]
        count = schema.get(sat[:1])
        if not count or count > 128 or not re.fullmatch(rb"[A-Z][0-9 ][0-9]", sat):
            return {"category": "unrecognized"}
        for token in line.split(b" ")[:count]:
            match = re.fullmatch(rb"([0-9])&-?[0-9]+", token)
            if match:
                orders[str(int(match[1]))] += 1
    lower = sum(orders[str(i)] for i in range(3))
    total = sum(orders.values())
    if total >= 24 and orders["3"] >= 8 and lower >= 8:
        klass = "mixed"
    elif total >= 24 and orders["3"] == total:
        klass = "ordinary"
    elif lower:
        klass = "other-low"
    else:
        klass = "other"
    return {"category": klass, "orders": dict(sorted(orders.items())), "satellites": n}


def probe(row):
    url = row["url"]
    file = CACHE / ("prefix-" + sha(url.encode()) + ".json")
    if file.exists():
        record = json.loads(file.read_bytes())
        require(
            all(record.get(k) == v for k, v in row.items()), "Cached screen changed"
        )
        return record
    log = []
    for attempt in range(2):
        got = 0
        try:
            rq = Request(
                url,
                headers={
                    "Range": f"bytes=0-{LIMIT - 1}",
                    "Accept-Encoding": "identity",
                },
            )
            with urlopen(rq, timeout=35, context=context) as f:
                require(f.url == url and f.status in (200, 206), "Prefix response")
                if f.status == 206:
                    require(
                        f.headers.get("Content-Range", "").startswith("bytes 0-"),
                        "Misaligned prefix",
                    )
                block = f.read(LIMIT)
                got = len(block)
                log.append({"bytes": got, "status": f.status})
                out = {
                    **row,
                    **classify(block),
                    "prefix_sha256": sha(block),
                    "attempts": log,
                }
            break
        except (OSError, ValueError, zlib.error) as e:
            if len(log) <= attempt:
                log.append({"bytes": got})
            log[-1]["error"] = type(e).__name__ + str(getattr(e, "code", ""))
            out = {**row, "category": "error", "attempts": log}
            if attempt == 0:
                time.sleep(2)
    write(file, out)
    time.sleep(0.35)
    return out


def selection(rows):
    chosen = [r for r in rows if r["exposure"] == "temporal"]
    for klass, label, cap in [("mixed", None, 24), ("other-low", None, 8)] + [
        ("ordinary", label, 6) for label in SOURCES
    ]:
        pool = [
            r
            for r in rows
            if r["exposure"] == "fresh"
            and r["category"] == klass
            and (label is None or r["cohort"] == label)
        ]
        chosen.extend(sorted(pool, key=lambda r: seeded("pick", r["url"]))[:cap])
    result = []
    for r in sorted(chosen, key=lambda r: seeded("order", r["url"])):
        result.append(
            {
                "id": len(result),
                **{
                    k: r[k]
                    for k in (
                        "index",
                        "cohort",
                        "group",
                        "site",
                        "station",
                        "url",
                        "exposure",
                        "category",
                    )
                },
            }
        )
    return result


def main(args):
    OUT.mkdir(exist_ok=True, parents=True)
    path = OUT / "inventory.json"
    inv = json.loads(path.read_bytes()) if path.exists() else inventory()
    manifest(path, inv)
    rows = choose(inv)
    manifest(OUT / "screening.json", rows)
    print("Screen list", len(rows), Counter(r["cohort"] for r in rows), flush=True)
    if args.inventory:
        return
    path = OUT / "prefixes.json"
    if path.exists():
        records = json.loads(path.read_bytes())
    else:
        CACHE.mkdir(exist_ok=True, parents=True)
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            records = []
            for i, record in enumerate(pool.map(probe, rows)):
                records.append(record)
                if (i + 1) % 10 == 0 or i + 1 == len(rows):
                    print(i + 1, "prefixes", flush=True)
    for row, rec in zip(rows, records, strict=True):
        require(all(rec.get(k) == v for k, v in row.items()), "Mismatched prefix")
    manifest(path, records)
    fixed = selection(records)
    dest = OUT / "selection.json"
    manifest(dest, fixed)
    print("Screen", Counter((r["exposure"], r["category"]) for r in records))
    print(
        "Selected", len(fixed), Counter((r["exposure"], r["category"]) for r in fixed)
    )
    print("Selection digest", sha(dest.read_bytes()))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--inventory", action="store_true")
    main(p.parse_args())

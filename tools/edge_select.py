"""Input-only screen for padded identifiers and zero-rich resets on fresh stations."""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import re
import time
import zlib
from collections import Counter
from urllib.request import Request, urlopen

from fetch import sha, write
from public_https import context
from replication_select import BKG, GA, ROOT, australian_listing, get
from selection import EXCLUDE

OUT = ROOT / "studies/edges"
CACHE = ROOT / "cache/edge-screen"
SALT = "RinexPress PRN and zeros validation 2026-12-20 v1"
EUREF = "https://igs.bkg.bund.de/root_ftp/EUREF/obs/"
FEEDS = {
    "IGS": (
        BKG,
        ["2022270", "2023186", "2024286", "2025119", "2026135", "2026332"],
        230,
    ),
    "EUREF": (
        EUREF,
        ["2023047", "2024041", "2025103", "2026081", "2026201", "2026303"],
        400,
    ),
    "GA": (
        GA + "public/daily/",
        ["2023220", "2024122", "2025037", "2026031", "2026179", "2026318"],
        400,
    ),
}
LIMIT = 32768
NAME = r"[A-Z0-9]{9}_[RS]_[0-9]{7}0000_01D_30S_MO\.crx\.gz"


def seeded(tag, text):
    return sha((SALT + "|" + tag + "|" + text).encode("ascii"))


def manifest(path, data):
    if path.exists():
        if json.loads(path.read_bytes()) != data:
            raise ValueError(f"Reproduction failure in {path.name}")
    else:
        write(path, data)


def inventory():
    data = {}
    CACHE.mkdir(exist_ok=True, parents=True)
    for service, (base, days, _) in FEEDS.items():
        for day in days:
            key = service + day
            cache = CACHE / (key + ".json")
            tail = day[:4] + "/" + day[4:] + "/"
            if cache.exists():
                data[key] = json.loads(cache.read_bytes())
                continue
            if service == "GA":
                names = australian_listing("public/daily/" + tail)
            else:
                names = re.findall(
                    r'href="([A-Za-z0-9_.]+)"',
                    get(base + tail).decode("utf-8", "ignore"),
                )
            files = sorted(
                {n for n in names if re.fullmatch(NAME, n) and n[12:19] == day}
            )
            if len(files) < 30:
                raise ValueError(f"Insufficient inventory for {key}: {len(files)}")
            data[key] = files
            write(cache, files)
            print(key, len(files), flush=True)
            time.sleep(0.15)
    return data


def pick(data):
    used = set(EXCLUDE)
    seen = {"2025100"}
    for sub in ("transfer", "replication"):
        prior = json.loads((ROOT / f"studies/{sub}/selection.json").read_bytes())
        used.update(r["site"] for r in prior)
        seen.update(r["group"][:7] for r in prior)
    if len(used) != 354:
        raise ValueError("Check prior site lists")
    out = []
    for service, (base, days, cap) in FEEDS.items():
        if seen.intersection(days):
            raise ValueError("Date overlap")
        seen.update(days)
        cases = {}
        for d in days:
            for n in data[service + d]:
                if not re.fullmatch(NAME, n) or n[12:19] != d:
                    raise ValueError("Unexpected filename")
                if n[:4] not in used:
                    cases.setdefault(n[:4], []).append(n)
        for site in sorted(cases, key=lambda s: seeded("site", s))[:cap]:
            n = min(cases[site], key=lambda s: seeded("file", s))
            d = n[12:19]
            used.add(site)
            out.append(
                dict(
                    index=len(out),
                    cohort=service,
                    group=d,
                    site=site,
                    station=n[:9],
                    url=base + d[:4] + "/" + d[4:] + "/" + n,
                )
            )
    return out


def classify(block):
    """Use only the first 32 KiB of observation text after the header."""
    raw = zlib.decompressobj(wbits=31).decompress(block, 262144)
    if b"CRINEX" not in raw[:160]:
        return {"category": "unreadable"}
    end = re.search(rb"(?m)^.{60}END OF HEADER[^\n]*\n", raw)
    if end is None:
        return {"category": "short"}
    obs = raw[end.end() : end.end() + LIMIT]
    lines = obs.split(b"\n")[:-1]
    if not lines or len(obs) != LIMIT:
        return {"category": "short"}
    ep = next(
        (
            x
            for x in lines
            if x.startswith(b">")
            and len(x) >= 44
            and x[31:32] in (b"0", b"1")
            and x[32:35].strip().isdigit()
        ),
        None,
    )
    if ep is None:
        return {"category": "no_epoch"}
    n = int(ep[32:35])
    sats = [ep[i : i + 3] for i in range(41, 41 + 3 * n, 3)]
    if not sats or not all(re.fullmatch(rb"[A-Z][ 0-9][0-9]", s) for s in sats):
        return {"category": "unrecognized"}
    padded = sum(s[1:2] == b" " and s[-1:] != b"0" for s in sats)
    data = b"\n".join(lines)
    fields = re.findall(rb"(?<!\S)3&(-?\d+)(?=\s|$)", data)
    zeros = fields.count(b"0")
    dense = len(fields) >= 60 and zeros >= 10 and 10 * zeros >= len(fields)
    if padded and dense:
        klass = "both"
    elif padded:
        klass = "padded"
    elif dense:
        klass = "zeros"
    elif zeros == 0 and len(fields) >= 60:
        klass = "ordinary"
    else:
        klass = "other"
    return dict(
        category=klass, n_sats=n, padded=padded, resets=len(fields), zeros=zeros
    )


def screen(entry):
    cache = CACHE / (entry["site"] + ".json")
    if cache.exists():
        hit = json.loads(cache.read_bytes())
        if hit["url"] != entry["url"]:
            raise ValueError("Cache identity")
        return hit
    url = entry["url"]
    if not url.startswith(FEEDS[entry["cohort"]][0]) or not re.fullmatch(
        NAME, url.rsplit("/", 1)[1]
    ):
        raise ValueError("Unexpected archive URL")
    total = 0
    for attempt in range(2):
        try:
            req = Request(
                url,
                headers={
                    "Range": f"bytes=0-{LIMIT - 1}",
                    "Accept-Encoding": "identity",
                },
            )
            with urlopen(req, timeout=45, context=context) as r:
                if r.url != url or r.status not in (200, 206):
                    raise ValueError("Unexpected response")
                if r.status == 206 and not r.headers.get(
                    "Content-Range", ""
                ).startswith("bytes 0-"):
                    raise ValueError("Non-prefix response")
                block = r.read(LIMIT)
                total += len(block)
                result = dict(
                    **entry,
                    **classify(block),
                    prefix_sha256=sha(block),
                    read_bytes=total,
                    http_status=r.status,
                )
            break
        except (OSError, zlib.error) as e:
            result = dict(
                **entry, category="error", error=type(e).__name__, read_bytes=total
            )
            if attempt == 0:
                time.sleep(2)
    write(cache, result)
    time.sleep(0.35)
    return result


def selection(rows):
    chosen = []
    for label, cap in [("padded", 32), ("zeros", 32), ("both", 8), ("ordinary", 48)]:
        candidates = sorted(
            (r for r in rows if r["category"] == label),
            key=lambda r: seeded("pick", r["url"]),
        )
        for r in candidates[:cap]:
            chosen.append(
                {
                    k: r[k]
                    for k in ("category", "cohort", "group", "site", "station", "url")
                }
            )
    chosen.sort(key=lambda r: seeded("order", r["url"]))
    return [dict(id=i, **r) for i, r in enumerate(chosen)]


def main(args):
    t = time.monotonic()
    OUT.mkdir(exist_ok=True, parents=True)
    src = OUT / "inventory.json"
    inv = json.loads(src.read_bytes()) if src.exists() else inventory()
    manifest(src, inv)
    sample = pick(inv)
    manifest(OUT / "screening.json", sample)
    print("New stations", Counter(q["cohort"] for q in sample), flush=True)
    if args.inventory:
        return
    path = OUT / "prefixes.json"
    if path.exists() and not args.recheck:
        rows = json.loads(path.read_bytes())
    else:
        CACHE.mkdir(exist_ok=True, parents=True)
        with concurrent.futures.ThreadPoolExecutor(2) as ex:
            rows = []
            for row in ex.map(screen, sample):
                rows.append(row)
                if len(rows) % 50 == 0:
                    print(
                        len(rows),
                        "prefixes",
                        round(time.monotonic() - t, 1),
                        "s",
                        flush=True,
                    )
        manifest(path, rows)
    for given, measured in zip(sample, rows, strict=True):
        if not all(measured[k] == v for k, v in given.items()):
            raise ValueError("Prefix identity mismatch")
    print("Screen", Counter((r["cohort"], r["category"]) for r in rows))
    chosen = selection(rows)
    manifest(OUT / "selection.json", chosen)
    print(
        "Read",
        sum(r["read_bytes"] for r in rows),
        "prefix bytes. Full selection",
        Counter(r["category"] for r in chosen),
    )
    print("Selection sha256", sha((OUT / "selection.json").read_bytes()))
    print("Elapsed seconds", round(time.monotonic() - t, 2))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--inventory", action="store_true", help="Stop before opening station files"
    )
    ap.add_argument(
        "--recheck", action="store_true", help="Recheck prefixes from cache or origin"
    )
    main(ap.parse_args())

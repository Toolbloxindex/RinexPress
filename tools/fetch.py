"""Fetch only the frozen public station list. Writes cache/transfer, no payloads in Git."""

import argparse
import concurrent.futures
import gzip
import hashlib
import json
import os
import re
import time
from pathlib import Path
from urllib.error import HTTPError, URLError

from public_https import open_public as urlopen

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "studies" / "transfer"
CACHE = ROOT / "cache" / "transfer"
SELECTION_SHA = "31263668c2fc638c4b21db6e7cae56f71a800390327dbed5f1e5244aa1039b4a"
HOSTS = (
    "https://igs.bkg.bund.de/root_ftp/IGS/obs/",
    "https://igs.bkg.bund.de/root_ftp/IGS/highrate/",
    "https://gnss-data.kadaster.nl/data/daily/",
    "https://rgpdata.ign.fr/pub/data/",
)
COUNT = 156
LIMIT = 1400000000
BLOCK = 8_500_000


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load_list():
    manifest = (OUT / "selection.json").read_bytes()
    if sha(manifest) != SELECTION_SHA:
        raise ValueError("Selection differs from preregistration")
    rows = json.loads(manifest)
    if len(rows) != COUNT:
        raise ValueError("Missing selected entries")
    return rows


def path(row):
    filename = row["url"].rsplit("/", 1)[1]
    if not re.fullmatch(r"[A-Z0-9_]+\.crx\.gz", filename) or not row["url"].startswith(
        HOSTS
    ):
        raise ValueError("Invalid source")
    return CACHE / filename


def parse(src):
    z = gzip.decompress(src)
    if len(z) > 128 * 1024 * 1024 or b"CRINEX" not in z[:160]:
        raise ValueError("Expected CRINEX")
    hdr = z[:128000].split(b"END OF HEADER", 1)[0].splitlines()
    model = next(
        (
            x[20:40].strip().decode("ascii", "replace")
            for x in hdr
            if x[60:].startswith(b"REC # / TYPE")
        ),
        "UNKNOWN",
    )
    version = next(
        (
            x[:9].strip().decode("ascii", "replace")
            for x in hdr
            if x[60:].startswith(b"RINEX VERSION / TYPE")
        ),
        "UNKNOWN",
    )
    return {
        "published_bytes": len(src),
        "crx_bytes": len(z),
        "source_sha256": sha(src),
        "crx_sha256": sha(z),
        "receiver": model,
        "rinex": version,
    }


def write(p, x):
    data = (json.dumps(x, indent=2, ensure_ascii=True, allow_nan=False) + "\n").encode()
    t = p.with_suffix(".tmp")
    t.write_bytes(data)
    os.replace(t, p)


def fetch(item):
    row, offline, locked = item
    p = path(row)
    downloaded = 0
    if not p.exists() and offline:
        return dict(**row, problem="missing from offline cache"), 0
    try:
        if p.exists():
            source = p.read_bytes()
        else:
            with urlopen(row["url"], timeout=75) as response:
                if not response.url.startswith(HOSTS):
                    raise ValueError("Unexpected redirect")
                source = response.read(BLOCK + 1)
                downloaded = len(source)
                if downloaded > BLOCK:
                    raise ValueError("Oversized input")
        entry = dict(**row, **parse(source))
        if locked and locked != entry:
            raise RuntimeError("Published data changed at " + row["site"])
        if not p.exists():
            t = p.with_suffix(".tmp")
            t.write_bytes(source)
            os.replace(t, p)
        return entry, downloaded
    except (HTTPError, URLError, OSError, EOFError, ValueError) as e:
        msg = (
            str(e)[:140]
            if not isinstance(e, URLError)
            else type(e).__name__ + str(getattr(e, "code", ""))
        )
        return dict(**row, problem=msg), downloaded


def run(args):
    CACHE.mkdir(exist_ok=True, parents=True)
    t = time.perf_counter()
    rows = load_list()
    if args.development:
        raise ValueError(
            "The development sample is separate. Use replay_development.py."
        )
    dest = OUT / "inputs.json"
    fixed = {r["id"]: r for r in json.loads(dest.read_bytes())} if dest.exists() else {}
    receipt = CACHE / "receipt.json"
    total = (
        json.loads(receipt.read_bytes())["downloaded_bytes"] if receipt.exists() else 0
    )
    todo = [r for r in rows if not path(r).exists()]
    if not args.offline and total + len(todo) * (BLOCK + 1) > LIMIT:
        raise ValueError("Campaign transfer limit")
    report = []
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        for i, (entry, downloaded) in enumerate(
            pool.map(fetch, [(r, args.offline, fixed.get(r["id"])) for r in rows])
        ):
            total += downloaded
            report.append(entry)
            if "problem" in entry:
                print(entry["site"], entry["problem"], flush=True)
            write(receipt, {"downloaded_bytes": total, "processed": i + 1})
            if (i + 1) % 10 == 0 or i + 1 == len(rows):
                print(
                    f"{i + 1:3d} of {len(rows)}, {total / 1e6:.2f} MB fetched, {time.perf_counter() - t:.1f} s",
                    flush=True,
                )
                write(CACHE / "partial.json", report)
    missing = [r for r in report if "problem" in r]
    if missing and not args.accept_missing:
        raise SystemExit(
            "Unresolved access failures. Retry restores the other files from cache."
        )
    if fixed:
        if report != list(fixed.values()):
            raise ValueError("Unexpected change in input manifest")
    else:
        write(dest, report)
    print(
        "Records",
        len(report),
        "unavailable",
        len(missing),
        "source bytes",
        sum(r.get("published_bytes", 0) for r in report),
    )


def cli(description=__doc__):
    p = argparse.ArgumentParser(description=description)
    p.add_argument("--offline", action="store_true")
    p.add_argument(
        "--accept-missing",
        action="store_true",
        help="record unresolved access failures without replacing selected sites",
    )
    p.set_defaults(development=False)
    run(p.parse_args())


if __name__ == "__main__":
    cli()

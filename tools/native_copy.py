"""Native reader and writer of trusted, flat RinexPress-copy-1 packets.

Use a separately trusted library directory. Incoming packets never supply code.
This utility is for local research on known station data.
"""

import argparse
import hashlib
import json
import os
import re
import stat
import sys
import time
from pathlib import Path

FORM = "RinexPress-copy-1"
LIMIT = 50_000
MAX = 48 * 1024 * 1024
MAX_INDEX = 32 * 1024 * 1024


def need(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path, limit):
    info = path.lstat()
    need(
        stat.S_ISREG(info.st_mode) and 0 < info.st_size <= limit,
        "Expected a bounded ordinary file",
    )
    data = path.read_bytes()
    need(len(data) == info.st_size, "File changed while reading")
    return data


def write(path, data):
    with path.open("xb") as f:
        f.write(data)
    need(read(path, len(data)) == data, "Write verification failed")


def portable(name):
    need(
        type(name) is str
        and re.fullmatch(
            r"[a-z0-9][a-z0-9_.-]{0,192}\.crx(?:\.gz)?", name, re.IGNORECASE | re.ASCII
        )
        and not re.match(
            r"(?:AUX|CON|PRN|NUL|COM[1-9]|LPT[1-9])\.", name, re.IGNORECASE | re.ASCII
        ),
        "Unsafe GNSS filename",
    )


def unique(names):
    need(0 < len(names) <= LIMIT, "Unexpected packet length")
    for name in names:
        portable(name)
    need(len({name.lower() for name in names}) == len(names), "Duplicate destination")


def ordinary(folder):
    need(stat.S_ISDIR(folder.lstat().st_mode), "Expected an ordinary directory")


def new_output(source, out):
    ordinary(source)
    need(
        not out.resolve().is_relative_to(source.resolve()),
        "Choose an output outside the source",
    )
    out.mkdir(mode=0o700)


def obj(i, kind):
    need(kind in ("rxp", "original"), "Unknown object type")
    return f"{i:06d}.{kind}"


def result(action, records, digest, overhead, started):
    raw = sum(r["bytes"] for r in records)
    packet = sum(r["stored"] for r in records) + overhead
    count = sum(r["kind"] == "rxp" for r in records)
    return {
        "action": action,
        "files": len(records),
        "packed": count,
        "originals": len(records) - count,
        "sourceBytes": raw,
        "packetBytes": packet,
        "metadataBytes": overhead,
        "savedBytes": raw - packet,
        "seconds": time.perf_counter() - started,
        "indexSHA256": digest,
    }


def prepare(source, dest, archive):
    start = time.perf_counter()
    ordinary(source)
    names = sorted(p.name for p in source.iterdir())
    unique(names)
    new_output(source, dest)
    records = []
    for i, name in enumerate(names):
        data = read(source / name, MAX)
        coded = archive.encode(data, mode=129)
        need(archive.decode(coded) == data, "Sender verification failed")
        need(data == read(source / name, MAX), "Input changed")
        keep = len(coded) >= len(data)
        saved = data if keep else coded
        kind = "original" if keep else "rxp"
        write(dest / obj(i, kind), saved)
        records.append(
            {
                "name": name,
                "kind": kind,
                "bytes": len(data),
                "sha256": sha(data),
                "stored": len(saved),
                "objectSHA256": sha(saved),
                "recipe": None if keep else archive.inspect(coded)["recipe"],
            }
        )
    text = (
        json.dumps(
            {"format": FORM, "records": records}, separators=(",", ":"), allow_nan=False
        )
        + "\n"
    ).encode("ascii")
    need(len(text) <= MAX_INDEX, "Index too large")
    digest = sha(text)
    write(dest / "index.json", text)
    write(dest / "index.sha256", (digest + "\n").encode("ascii"))
    return result("prepare", records, digest, len(text) + 65, start)


def index_of(packet, pin):
    ordinary(packet)
    text = read(packet / "index.json", MAX_INDEX)
    digest = sha(text)
    need(
        read(packet / "index.sha256", 65) == (digest + "\n").encode("ascii")
        and pin == digest,
        "Incorrect pinned index",
    )
    data = json.loads(text)
    need(
        type(data) is dict
        and data.get("format") == FORM
        and type(data.get("records")) is list,
        "Unknown index",
    )
    records = data["records"]
    unique([r["name"] for r in records])
    expected = {"index.json", "index.sha256"}
    for i, r in enumerate(records):
        for key in ("bytes", "stored"):
            need(type(r[key]) is int and 0 < r[key] <= MAX, "Invalid object length")
        for key in ("sha256", "objectSHA256"):
            need(
                type(r[key]) is str and re.fullmatch(r"[0-9a-f]{64}", r[key]),
                "Invalid digest",
            )
        code = obj(i, r["kind"])
        if r["kind"] == "original":
            need(
                r["stored"] == r["bytes"]
                and r["sha256"] == r["objectSHA256"]
                and r["recipe"] is None,
                "Original policy",
            )
        else:
            need(
                r["stored"] < r["bytes"] and type(r["recipe"]) is str, "Archive policy"
            )
        info = (packet / code).lstat()
        need(
            stat.S_ISREG(info.st_mode) and info.st_size == r["stored"],
            "Object metadata",
        )
        expected.add(code)
    need({p.name for p in packet.iterdir()} == expected, "Unexpected object")
    return records, digest, len(text) + 65


def restore(packet, dest, pin, archive):
    started = time.perf_counter()
    records, digest, size = index_of(packet, pin)
    new_output(packet, dest)
    for i, r in enumerate(records):
        saved = read(packet / obj(i, r["kind"]), MAX)
        need(sha(saved) == r["objectSHA256"], "Object changed")
        data = saved
        if r["kind"] == "rxp":
            need(archive.inspect(saved)["recipe"] == r["recipe"], "Recipe mismatch")
            data = archive.decode(saved)
        need(
            len(data) == r["bytes"] and sha(data) == r["sha256"],
            "Restored bytes differ",
        )
        write(dest / r["name"], data)
    return result("restore", records, digest, size, started)


def main(args):
    # Load only the command operator's trusted, independent installation.
    base = args.library.resolve(strict=True)
    source = args.input.resolve(strict=True)
    need(
        not base.is_relative_to(source) and not source.is_relative_to(base),
        "Separate source and library",
    )
    need(
        sys.version_info[:2] >= (3, 14) and sys.flags.isolated and sys.flags.no_site,
        "Use Python 3.14+ in -I -S mode",
    )
    os.umask(0o077)
    sys.path.insert(0, str(base))
    from rinexpress import archive

    need(Path(archive.__file__).resolve().is_relative_to(base), "Unexpected codec")
    need(
        archive.core._stdlib and archive.core.MODEL == 129,
        "Unexpected compression backend",
    )
    if args.action == "prepare":
        return prepare(args.input, args.output, archive)
    return restore(args.input, args.output, args.pin, archive)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--library",
        required=True,
        type=Path,
        help="Directory containing the trusted rinexpress package",
    )
    p.add_argument("action", choices=("prepare", "restore"))
    p.add_argument("input", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument(
        "--pin", help="Independent SHA-256 of the copy index for restoration"
    )
    print(json.dumps(main(p.parse_args()), allow_nan=False))

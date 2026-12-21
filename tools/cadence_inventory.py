"""Independently join the public listing metadata to the frozen Australian filenames."""

import argparse
import csv
import hashlib
import io
import json
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from xml.dom import minidom

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "studies/cadence"
STUDY = ROOT / "studies/australia"
PINS = {
    "inventory": "4bc4c34f2b577d1f94b24329c571c037abbe896a0cbb9340fa3d626833c22c9a",
    "listings": "478115207cf1a5adfc60964d64a17dc0d7d123871d597252e6e145eae62cff5a",
    "stamps": "e462234e9677302d05e2ba18ab3d6d0864cf4d4ef61aad5672d9c435406deede",
    "inputs": "fd3e20fcdd0773e27e583d8330f2337f1b3f1a1439c1d3725d5b383c1b01adc3",
}
PROTOCOL = "161f5853dd9c16bf7242fa7e62703e052e982b76c894a162ce534a756cf2f2d8"
NAME = re.compile(
    r"([0-9A-Z]{4})[0-9][0-9]AUS_([RS])_(2026[0-9]{3})([0-9]{2})(00|15|30|45)_15M_01S_MO\.crx\.gz"
)
NS = 1_000_000_000


def require(test, reason):
    if not test:
        raise ValueError(reason)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path, digest=None):
    data = path.read_bytes()
    if digest:
        require(sha(data) == digest, "Changed evidence " + path.name)
    return json.loads(data)


def source(name):
    return read(STUDY / (name + ".json"), PINS[name])


def header_check():
    protocol = read(OUT / "plan.lock.json")
    require(
        protocol["sha256"] == PROTOCOL
        and protocol["snapshot"] == read(OUT / "plan.json", PROTOCOL),
        "Protocol",
    )


def archive(path, data, check=False):
    if check or path.exists():
        require(path.read_bytes() == data, "Changed " + path.name)
    else:
        with path.open("xb") as f:
            f.write(data)


def csv_bytes(rows):
    f = io.StringIO(newline="")
    writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return f.getvalue().encode()


def delay_ns(name, stamp):
    hit = NAME.fullmatch(name)
    require(hit is not None and stamp.endswith("Z"), "Expected Australian UTC stamp")
    label = "".join(hit.groups()[2:])
    close = datetime.strptime(label, "%Y%j%H%M").replace(tzinfo=UTC) + timedelta(
        minutes=15
    )
    delta = datetime.fromisoformat(stamp) - close
    return (delta.days * 86400 + delta.seconds) * NS + delta.microseconds * 1000


def text(node, tag):
    values = node.getElementsByTagNameNS("*", tag)
    require(len(values) == 1, "Missing or repeated " + tag)
    return "".join(
        child.data
        for child in values[0].childNodes
        if child.nodeType == child.TEXT_NODE
    )


def page_values(blob, day, more):
    require(b"<!DOCTYPE" not in blob and b"<!ENTITY" not in blob, "Entity declaration")
    with minidom.parseString(blob) as doc:
        prefix = text(doc, "Prefix")
        require(
            re.fullmatch("public/highrate/2026/" + day[4:] + r"/[0-9][0-9]/", prefix),
            "Unexpected key prefix",
        )
        require(
            text(doc, "IsTruncated") == ("true" if more else "false"),
            "Truncation status",
        )
        items = doc.getElementsByTagNameNS("*", "Contents")
        require(len(items) == int(text(doc, "KeyCount")) <= 1000, "Page count")
        for item in items:
            key = text(item, "Key")
            require(key.startswith(prefix), "Wrong key")
            name = key[len(prefix) :]
            hit = NAME.fullmatch(name)
            if hit is None:
                continue
            require(
                hit[3] == day and hit[4] == prefix[-3:-1],
                "Filename differs from directory",
            )
            size = int(text(item, "Size"))
            require(size >= 0, "Negative length")
            yield {
                "filename": name,
                "bytes": size,
                "last_modified": text(item, "LastModified"),
            }


def check(rows):
    header_check()
    names = source("inventory")
    require(len(names) == 8 and len(rows) == 9756, "Inventory size")
    expected = [name for day in sorted(names) for name in sorted(names[day])]
    require(
        [r["filename"] for r in rows] == expected
        and len(set(expected)) == len(expected),
        "Missing or duplicate entry",
    )
    lookup = {r["filename"]: r for r in rows}
    for ref, stamp in zip(source("inputs"), source("stamps"), strict=True):
        item = lookup[ref["url"].rsplit("/", 1)[1]]
        require(
            ref["url"] == stamp["url"] and ref["id"] == stamp["id"], "Source mismatch"
        )
        require(
            ref["published_bytes"] == stamp["listed_bytes"] == item["bytes"],
            "Sample size changed",
        )
        require(
            item["last_modified"] == stamp["last_modified"], "Sample timestamp changed"
        )
    for item in rows:
        require(item["bytes"] >= 0, "Negative size")
        delay_ns(item["filename"], item["last_modified"])


def capture(pages):
    listing = source("listings")
    require(len(listing["pages"]) == 16, "Page coverage")
    rows = []
    for i, rec in enumerate(listing["pages"]):
        day = rec["day"]
        number = rec["page"]
        path = pages / f"{day}-{number:02d}.xml"
        data = path.read_bytes()
        require(
            sha(data) == rec["body_sha256"]
            and len(data) == rec["attempts"][-1]["observed_bytes"] <= 700000,
            "Listing identity",
        )
        more = i + 1 < 16 and listing["pages"][i + 1]["day"] == day
        rows.extend(page_values(data, day, more))
    rows.sort(key=lambda r: (NAME.fullmatch(r["filename"])[3], r["filename"]))
    check(rows)
    return rows


def restored():
    content = (OUT / "metadata.csv").read_bytes()
    rows = list(csv.DictReader(io.StringIO(content.decode())))
    for r in rows:
        r["bytes"] = int(r["bytes"])
    require(csv_bytes(rows) == content, "Noncanonical evidence")
    check(rows)
    return rows


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pages", type=Path)
    p.add_argument("--check", action="store_true")
    args = p.parse_args()
    if args.pages:
        archive(OUT / "metadata.csv", csv_bytes(capture(args.pages)), args.check)
    rows = restored()
    print(
        len(rows),
        "listed names, including all 256 measured records, metadata",
        sha(csv_bytes(rows)),
    )

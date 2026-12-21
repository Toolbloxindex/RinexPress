"""Read the eight registered S3 prefixes. Separate names from later timestamps."""

import argparse
import json
import time
from urllib.parse import urlencode
from xml.etree import ElementTree

from australia_select import FILE, GA, OUT, schedule, selection
from fetch import ROOT, sha, write
from fixed_downloads import fetch_once, now, require

PAGES = ROOT / "cache/australia-pages"
LIMIT = 24_000_000
BLOCK = 700_001
PRIOR = 527_930_858


def request(index, url, total, offline):
    dest = PAGES / f"{index}.xml"
    receipt = PAGES / f"{index}.json"
    if receipt.exists():
        record = json.loads(receipt.read_bytes())
        require(
            record["request_sha256"] == sha(url.encode()), "Metadata assignment changed"
        )
    else:
        require(not offline and not dest.exists(), "Page missing")
        record = {"request_sha256": sha(url.encode()), "attempts": []}
    attempts = record["attempts"]
    total += sum(a["charged_bytes"] for a in attempts)
    while len(attempts) < 2 and (not attempts or attempts[-1]["retryable"]):
        require(
            not offline and total + BLOCK <= LIMIT, "Inventory budget or missing page"
        )
        if dest.exists():
            break
        time.sleep(2.0 if attempts else 0.2)
        attempts.append(
            {
                "charged_bytes": BLOCK,
                "observed_bytes": 0,
                "problem": "Interrupted",
                "retryable": True,
                "utc": now(),
            }
        )
        write(receipt, record)
        body, detail = fetch_once(url, BLOCK, lambda _: None)
        if detail["problem"] is None:
            dest.write_bytes(body)
            record["body_sha256"] = sha(body)
        attempts[-1].update(detail)
        write(receipt, record)
        total += detail["charged_bytes"]
    require(total <= LIMIT and not attempts[-1]["problem"], "Incomplete listing")
    data = dest.read_bytes()
    require(
        sha(data) == record["body_sha256"]
        and len(data) == attempts[-1]["observed_bytes"],
        "Metadata digest",
    )
    return data, record, total


def parse(data, prefix, *, stamps):
    require(b"<!DOCTYPE" not in data and b"<!ENTITY" not in data, "XML declaration")
    root = ElementTree.fromstring(data)
    require(root.findtext("{*}Prefix") == prefix, "Wrong prefix")
    entries = root.findall("{*}Contents")
    require(
        len(entries) == int(root.findtext("{*}KeyCount")) <= 1000, "Invalid page size"
    )
    found = {}
    for item in entries:
        path = item.findtext("{*}Key")
        require(path.startswith(prefix), "Wrong key")
        name = path.removeprefix(prefix)
        if not FILE.fullmatch(name):
            continue
        require(name not in found, "Repeated object")
        if stamps:
            found[name] = {
                "last_modified": item.findtext("{*}LastModified"),
                "listed_bytes": int(item.findtext("{*}Size")),
            }
        else:
            found[name] = None
    token = root.findtext("{*}NextContinuationToken")
    require(
        root.findtext("{*}IsTruncated") == ("true" if token else "false"),
        "Truncated index",
    )
    return found, token


def frozen(name, data):
    dest = OUT / (name + ".json")
    if dest.exists():
        require(json.loads(dest.read_bytes()) == data, "Changed " + name)
    else:
        write(dest, data)


def run(offline, stamps):
    if stamps:
        frozen_rows = json.loads((OUT / "selection.json").read_bytes())
        require(
            selection(json.loads((OUT / "inventory.json").read_bytes())) == frozen_rows,
            "Run names-only selection first",
        )
    PAGES.mkdir(parents=True, exist_ok=True)
    total = 0
    receipts = []
    inventory = {}
    evidence = {}
    for plan in schedule():
        day, prefix = plan["day"], plan["prefix"]
        params = {"list-type": "2", "max-keys": "1000", "prefix": prefix}
        rows = {}
        for page in range(12):
            data, record, total = request(
                f"{day}-{page:02d}",
                GA + "?" + urlencode(params),
                total,
                offline or stamps,
            )
            entries, token = parse(data, prefix, stamps=stamps)
            require(not (rows.keys() & entries.keys()), "Duplicate name across pages")
            rows.update(entries)
            receipts.append(dict(record, day=day, page=page))
            if not token:
                break
            params["continuation-token"] = token
        else:
            raise ValueError("Pagination limit")
        inventory[day] = sorted(rows)
        if stamps:
            evidence.update(rows)
        print(day, plan["hour"], len(rows), "AUS quarter names", flush=True)
    frozen(
        "listings",
        {"prior": PRIOR, "charged": total, "limit": LIMIT, "pages": receipts},
    )
    frozen("inventory", inventory)
    if stamps:
        selected = []
        for r in frozen_rows:
            name = r["url"].split("/")[-1]
            selected.append({"id": r["id"], "url": r["url"], **evidence[name]})
        frozen("stamps", selected)
    print("Directory body charge", total, "bytes", len(receipts), "pages")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--offline", action="store_true")
    p.add_argument("--stamps", action="store_true")
    args = p.parse_args()
    run(args.offline, args.stamps)

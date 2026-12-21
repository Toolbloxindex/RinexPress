"""Read the existing admitted gzip files and preserve only their clock evidence."""

import argparse
import json
import platform
import time
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

from stamp_clock import headers, require, single_member

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "studies/stamps"
TREE = {
    "relay": "RinexRelay",
    "quarter": "RinexQuarter",
    "paired": "RinexPaired",
    "australia": "RinexAustralia",
}
PINS = {
    "quarter/inputs.json": "bbedd7a0fac894850cda8d53931b4ae43ef6b2b3b8e50c3f0d118cd3e04ee827",
    "quarter/measurements.jsonl": "032e016244563a5d353fc968897474a7503e606b2934f9703bda85897fed3c27",
    "relay/inputs.json": "6819d519702a0b039394786ef9cea5d19be3893adc02837bd5c4beb0b4f342ad",
    "paired/inputs.json": "af225d3e2a021425ba3d40bef7d8c14be4bca937f5f5d8288b43987ade73733b",
    "australia/inputs.json": "fd3e20fcdd0773e27e583d8330f2337f1b3f1a1439c1d3725d5b383c1b01adc3",
    "australia/stamps.json": "e462234e9677302d05e2ba18ab3d6d0864cf4d4ef61aad5672d9c435406deede",
}


def digest(blob):
    return sha256(blob).hexdigest()


def tools():
    return {
        f: digest((ROOT / "tools" / f).read_bytes())
        for f in (
            "stamp_clock.py",
            "stamp_compare.py",
            "stamp_analysis.py",
            "stamp_audit.cjs",
        )
    }


def manifest(base):
    content = {}
    for key, pin in PINS.items():
        study, name = key.split("/")
        folder = ROOT if base is None else base / TREE[study]
        data = (folder / "studies" / study / name).read_bytes()
        require(digest(data) == pin, "Wrong projection " + key)
        content[key] = (
            [json.loads(v) for v in data.splitlines()]
            if name.endswith(".jsonl")
            else json.loads(data)
        )
    marks = {r["id"]: r for r in content["australia/stamps.json"]}
    original = {r["id"]: r for r in content["quarter/measurements.jsonl"]}
    entries = []
    for group in TREE:
        for i, row in enumerate(content[group + "/inputs.json"]):
            require(row["id"] == i, "Assignment")
            cohort = group
            if group == "relay":
                cohort += "-" + row["role"]
            if group == "quarter":
                cohort += "-" + row["exposure"]
            if group == "paired":
                cohort += "-" + row["product"]
            letter = row["url"].rsplit("/", 1)[-1].split("_")[1]
            require(
                letter in ("R", "S") and row.get("source", letter) == letter, "Source"
            )
            obj = {
                "key": group + "/" + str(i),
                "group": group,
                "cohort": cohort,
                "id": i,
                "site": row["site"],
                "date": row["group"],
                "slot": row["slot"],
                "source": letter,
                "product": row.get("product", "observations"),
                "issue": row.get("problem"),
            }
            if "problem" not in row:
                obj.update(
                    gzip_sha256=row["source_sha256"],
                    published_bytes=row["published_bytes"],
                    text_sha256=row.get("crx_sha256", row.get("nav_sha256")),
                )
                if group == "australia":
                    mark = marks[i]
                    require(
                        mark["url"] == row["url"]
                        and mark["listed_bytes"] == row["published_bytes"],
                        "Object label",
                    )
                    obj["s3"] = mark["last_modified"]
                if cohort == "quarter-fresh":
                    prior = original[i]
                    require(
                        prior["source_sha256"] == obj["gzip_sha256"]
                        and prior["crx_sha256"] == obj["text_sha256"],
                        "Transfer identity",
                    )
                    method = prior["methods"]["delivery"]
                    require(
                        method["verified"] and method["payload_verified"],
                        "Prior verification",
                    )
                    obj["earlier"] = {
                        "bytes": method["size"],
                        "encode_cpu": method["encode"]["cpu_s"],
                        "verify_cpu": method["verify"]["cpu_s"],
                        "decode_cpu": method["decode"]["cpu_s"],
                        "last_ticks": prior["clock"]["last_ticks"],
                    }
            entries.append((obj, row["url"].rsplit("/", 1)[-1]))
    require(
        len(entries) == 2112 and sum(x["issue"] is None for x, _ in entries) == 1854,
        "Admission count",
    )
    return entries


def inspect(sources, item, name):
    if item["issue"] is not None:
        return item
    study = item["group"]
    folder = sources / TREE[study] / "cache" / study
    file = folder / name
    require(file.resolve().parent == folder.resolve(), "Unrecognized path")
    data = file.read_bytes()
    require(
        digest(data) == item["gzip_sha256"] and len(data) == item["published_bytes"],
        "Input changed",
    )
    raw = single_member(data)
    require(digest(raw) == item["text_sha256"], "Text identity")
    try:
        labels = headers(raw, int.from_bytes(data[4:8], "little"))
    except ValueError as exc:
        labels = {"header_error": str(exc)}
    return item | labels


def main(args):
    started, cpu = time.monotonic(), time.process_time()
    info = {
        "started": datetime.now(UTC).isoformat(),
        "platform": platform.platform(),
        "python": platform.python_version(),
        "inputs": PINS,
        "tools": tools(),
    }
    candidates = manifest(args.sources)
    if args.check_manifest:
        print(
            "Confirmed",
            len(candidates),
            "assignments without opening the station cache",
        )
        return
    with (OUT / "labels.jsonl").open("xb") as file:
        for i, (item, name) in enumerate(candidates, 1):
            require(time.monotonic() - started < 1800, "Elapsed limit")
            record = inspect(args.sources, item, name)
            file.write((json.dumps(record, separators=(",", ":")) + "\n").encode())
            if i % 128 == 0:
                file.flush()
                print(i, "assignments processed")
    info.update(
        finished=datetime.now(UTC).isoformat(),
        elapsed_s=time.monotonic() - started,
        cpu_s=time.process_time() - cpu,
    )
    with (OUT / "environment.json").open("xb") as file:
        file.write((json.dumps(info, indent=2) + "\n").encode())
    require(info["elapsed_s"] <= 1800, "Over budget")
    print("All", len(candidates), "assignments retained")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources", type=Path, required=True)
    parser.add_argument("--check-manifest", action="store_true")
    main(parser.parse_args())

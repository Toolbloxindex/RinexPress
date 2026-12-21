"""Rebuild the four packet indexes and check the artificial receiver records."""

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from checked_batch_demo import digest, need, verify


def check_index(sources, row, objects):
    records = []
    for i, (source, size, detail) in enumerate(
        zip(sources, row["object_bytes"], row["send"]["details"], strict=True)
    ):
        kind = "rxp" if size < source["bytes"] else "original"
        sha = objects[f"{i:06d}.{kind}"]
        if kind == "original":
            need(
                sha == source["sha256"] and detail["recipe"] is None,
                "Original mismatch",
            )
        else:
            need(
                detail["recipe"] == ("gzip-128k" if i < 3 else "gzip-zlib"),
                "Wrong writer",
            )
        records.append(
            {
                "name": source["name"],
                "kind": kind,
                "bytes": source["bytes"],
                "sha256": source["sha256"],
                "stored": size,
                "objectSHA256": sha,
                "recipe": detail["recipe"],
            }
        )
    text = (
        json.dumps(
            {"format": "RinexPress-copy-1", "records": records}, separators=(",", ":")
        )
        + "\n"
    ).encode("ascii")
    pin = digest(text)
    need(
        len(objects) == 9
        and pin == objects["index.json"] == row["send"]["indexSHA256"]
        and digest((pin + "\n").encode("ascii")) == objects["index.sha256"]
        and len(text) + 65 == row["send"]["metadataBytes"],
        "Index receipt mismatch",
    )


def check(check_source):
    cross = json.loads((HERE / "readers.json").read_bytes())
    common_sources = None
    for target in ("linux", "windows"):
        data = json.loads((HERE / (target + ".json")).read_bytes())
        costs = verify(data)
        if common_sources is None:
            common_sources = data["sources"]
        need(data["sources"] == common_sources, "Different artificial input")
        if check_source:
            need(
                digest((ROOT / "tools/checked_batch_demo.py").read_bytes())
                == data["tool_sha256"],
                "Demo differs",
            )
            assets = {
                x["name"]: x["sha256"] for x in data["trusted_inventory"]["files"]
            }
            for name in (
                "tools/checked_batch.py",
                "tools/dispatch_codec.py",
                "tools/native_copy.py",
                "src/rinexpress/__init__.py",
                "src/rinexpress/archive.py",
                "src/rinexpress/core.py",
            ):
                original = (ROOT / name).read_bytes()
                if name == "src/rinexpress/__init__.py":
                    # The release updated the package label after this study.
                    # Compare all bytes against the original inventory.
                    original = original.replace(
                        b'__version__ = "0.6.0"', b'__version__ = "0.5.0"', 1
                    )
                need(digest(original) == assets[name], "Source differs at " + name)
        load = data["trusted_inventory"]["zipBytes"] + 64
        for key, trial in data["runs"].items():
            check_index(data["sources"], trial, cross["packets"][key])
            gain = costs[key]["net_saved_bytes"]
            if gain > 0:
                costs[key]["batches_to_repay_inventory_bytes"] = load // gain + 1
        print(target, json.dumps(costs))
    counts = [
        ("native05", "legacy"),
        ("native05", "hinted"),
        ("native06", "hinted"),
        ("node06", "hinted"),
        ("node06", "legacy"),
    ]
    need(
        [(x["target"], x["case"]) for x in cross["trials"]] == counts, "Missing control"
    )
    expected = {s["name"]: s["sha256"] for s in common_sources}
    for number, item in enumerate(cross["trials"]):
        pin = cross["packets"][item["case"]]["index.json"]
        need(item["command"][-1] == pin and item["wall_ns"] > 0, "Missing pin or time")
        if number == 1:
            need(
                item["returncode"] != 0
                and not item["files"]
                and "Unknown format or recipe" in item["stderr_last"],
                "Expected v0.5 rejection",
            )
        else:
            need(
                item["returncode"] == 0
                and item["files"] == expected
                and item["stdout"]["indexSHA256"] == pin,
                "Reader result differs",
            )
    print(
        "Eight packet indexes rebuilt. Four complete recoveries and the expected v0.5 rejection verified."
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--check-source",
        action="store_true",
        help="Also check the exact native Python sources",
    )
    check(p.parse_args().check_source)

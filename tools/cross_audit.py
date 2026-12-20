"""Offline reconciliation of native, Linux and browser-engine archives."""

import argparse
import collections
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def require(ok, label):
    if not ok:
        raise ValueError(f"Exchange mismatch, {label}")


def verify(path, targets, n):
    def read(name):
        return json.loads((path / name).read_bytes())

    inputs = read("inputs.json")
    rows = [
        json.loads(line)
        for line in (path / "measurements.jsonl").read_bytes().splitlines()
    ]
    require(len(inputs) == n, "input count")
    observed = {r["id"]: r for r in rows}
    require(len(rows) == len(observed), "duplicate receipts")
    win = read("cross/generate.json")
    linux = read("cross/restore.json")
    web = read("cross/web.json")
    require(win["platform"] == "win32" and not win["restored_only"], "Windows encoder")
    require(linux["platform"] == "linux" and linux["restored_only"], "Linux decoder")
    require(linux["records"] == win["records"], "archive exchange")
    require([r["id"] for r in win["records"]] == targets, "native subset")
    require([r["id"] for r in web["cases"]] == targets, "Wasm subset")
    recipes = collections.Counter()
    for i, record, case in zip(targets, win["records"], web["cases"], strict=True):
        src, run = inputs[i], observed[i]
        require(
            src["id"] == i
            and src["site"] == run["site"] == record["site"] == case["site"],
            "site ID",
        )
        require(
            run["input_sha256"] == record["source_sha256"] == src["source_sha256"],
            "source",
        )
        require(src["crx_sha256"] == record["crx_sha256"], "payload")
        recipes[run["methods"]["delivery"]["recipe"]] += 1
        for key in ["delivery", "rxp"]:
            m = run["methods"][key]
            require(
                m["verified"] and m["size"] == record[key + "_bytes"], f"{key} size"
            )
            require(
                m["rxp_sha256"] == record[key + "_sha256"] == case[key],
                f"{key} archive hash",
            )
    print(
        path.name,
        len(targets) * 2,
        "archives agree across three platforms",
        dict(recipes),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("study", choices=("replication", "west", "history"))
    study = p.parse_args().study
    ids, total = (
        ([i for i in range(192) if i % 8 in {0, 5}], 192)
        if study == "replication"
        else ([0, 24, 36, 48, 72, 143], 144)
    )
    if study == "history":
        ids = [
            i
            for i in range(292)
            if (i < 160 and i % 4 == 0)
            or (160 <= i < 232 and (i - 160) % 6 == 0)
            or (i >= 232 and (i - 232) % 5 == 0)
        ]
        total = 292
    verify(ROOT / "studies" / study, ids, total)

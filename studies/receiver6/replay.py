"""Verify the frozen release-case evidence locally, without station downloads."""

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PIN = "763d34324f1c163032fd855333e2eecfc8c79dd02cc30d2e67b8fad6fb0b885b"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def identity(check_source):
    require(sha((HERE / "sources.json").read_bytes()) == PIN, "Changed identity list")
    pins = read(HERE / "sources.json")
    for folder, label in ((HERE, "evidence"), (ROOT, "prior")):
        for path, expected in pins[label].items():
            require(
                sha((folder / path).read_bytes()) == expected,
                "Changed evidence " + path,
            )
    for path, expected in pins["quarter"].items():
        if (ROOT / path).is_file():
            require(
                sha((ROOT / path).read_bytes()) == expected,
                "Changed quarter study " + path,
            )
    for label in ("controls", "cross"):
        path = f"studies/quarter/{label}/generate.json"
        require(
            pins["quarter"][path] == pins["evidence"][f"prior/quarter-{label}.json"],
            "Changed quarter reference",
        )
    if check_source:
        for path, expected in pins["candidate"].items():
            raw = (ROOT / path).read_bytes().replace(b"\r\n", b"\n")
            require(sha(raw) == expected, "Different source revision " + path)
    return pins


def reference():
    cases = []
    for group in ("controls", "cross"):
        source = (
            ROOT / "studies/relay/inputs.json"
            if group == "controls"
            else HERE / "prior/quarter-subset.json"
        )
        inputs = {row["id"]: row for row in read(source)}
        check = read(HERE / "prior" / ("quarter-" + group + ".json"))
        require(check["controls"] == (group == "controls"), "Wrong prior family")
        name = (
            "exchange-quarter-controls" if group == "controls" else "exchange-quarter"
        )
        previous = (
            "../RinexRelay/cache/relay/"
            if group == "controls"
            else "../RinexQuarter/cache/quarter/"
        )
        for item in check["records"]:
            i = item["id"]
            observed = inputs[i]
            require(
                all(
                    item[k] == observed[k]
                    for k in ("site", "group", "source_sha256", "crx_sha256")
                ),
                "Quarter identity",
            )
            for key in ("legacy", "delivery", "text"):
                path = f"../RinexQuarter/build/{name}/{i:04d}-{key}.rxp"
                fields = {
                    "path": path,
                    "original": previous + observed["url"].split("/")[-1],
                    "file_hash": observed["source_sha256"],
                    "text_hash": observed["crx_sha256"],
                    "payload": key == "text",
                    "option": key == "delivery",
                    "identity": item[key]["sha256"],
                    "regenerate": True,
                }
                cases.append((fields, item[key]["recipe"]))
    require(len(cases) == 171, "French triples")
    folder = ROOT / "studies/history"
    sources = read(folder / "inputs.json")
    rows = {
        r["id"]: r
        for r in map(
            json.loads, (folder / "measurements.jsonl").read_bytes().splitlines()
        )
    }
    seen = set()
    for item in read(folder / "cross/generate.json")["records"]:
        i = item["id"]
        observed = sources[i]
        require(
            all(
                item[k] == observed[k]
                for k in ("id", "site", "source_sha256", "crx_sha256")
            ),
            "History identity",
        )
        for key in ("delivery", "rxp"):
            method = rows[i]["methods"][key]
            require(
                method["verified"]
                and method["rxp_sha256"] == item[key + "_sha256"]
                and method["size"] == item[key + "_bytes"],
                "History archive",
            )
            fields = {
                "path": f"../RinexRoute/build/exchange-history/{i:03d}-{key}.rxp",
                "original": "../RinexRoute/cache/history/"
                + observed["url"].split("/")[-1],
                "file_hash": observed["source_sha256"],
                "text_hash": observed["crx_sha256"],
                "payload": key == "rxp",
                "option": False,
                "identity": method["rxp_sha256"],
                "regenerate": method["recipe"] not in seen,
            }
            cases.append((fields, method["recipe"]))
            seen.add(method["recipe"])
    require(len(cases) == 299 and len(seen) == 8, "History recipe coverage")
    return cases


def sessions(counts, reruns, pins):
    logs = {}
    for name, value in read(HERE / "sessions.json").items():
        raw = value["stdout_and_stderr"]
        require(sha(raw.encode()) == value["sha256"], "Changed log " + name)
        body = raw.replace("\r\n", "\n")
        require(
            "Exit 0. Wall seconds " in body.splitlines()[-1], "Command failure " + name
        )
        logs[name] = body
    for name in ("release-linux-tests", "release-windows"):
        require(
            "Ran 24 tests" in logs[name] and "\nOK\n" in logs[name], "Control suite"
        )
    require(
        "Integrated WebAssembly tests passed." in logs["release-windows"],
        "Missing web tests",
    )
    engine = pins["binaries"]["build/web/engine.wasm"]
    require("engine.wasm 497644 " + engine in logs["release-webcompile"], "Web build")
    times = {}
    for platform, logtype in (
        ("linux", "release-linux-regression"),
        ("win32", "regression-windows"),
        ("web", "regression-windows"),
    ):
        label = "passed 299" if platform == "web" else "passed " + platform + " 299"
        pattern = (
            re.escape(label)
            + r" \{([^}]*)\} "
            + (engine + " " if platform == "web" else "")
            + r"([0-9.]+)\n"
        )
        match = re.search(pattern, logs[logtype])
        require(match is not None, "Missing completion " + platform)
        totals = {k: int(n) for k, n in re.findall(r"'?([\w.-]+)'?: (\d+)", match[1])}
        expected = dict(counts, regenerated=reruns)
        if platform != "web":
            expected["rejected"] = counts["gzip-128k"]
        require(totals == expected, "Wrong recipe count " + platform)
        times[platform] = float(match[2])
    return times


def replay(check_source=False):
    pins = identity(check_source)
    cases = reference()
    rows = read(HERE / "regression-inputs.json")
    require(
        rows == [r for r, _ in cases], "Changed ordered inputs or regeneration flags"
    )
    require(len({r["path"] for r in rows}) == len(rows), "Duplicate path")
    counts = Counter(recipe for _, recipe in cases)
    reruns = [r for r in rows if r["regenerate"]]
    result = {
        "release_commit": pins["commits"]["candidate"],
        "cases": len(cases),
        "originals": len({r["file_hash"] for r in rows}),
        "distinct_archives": len({r["identity"] for r in rows}),
        "regenerated": len(reruns),
        "distinct_regenerated": len({r["identity"] for r in reruns}),
        "recipes": dict(sorted(counts.items())),
        "seconds": sessions(counts, len(reruns), pins),
    }
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--check-source",
        action="store_true",
        help="Also require exact candidate source files.",
    )
    result = replay(p.parse_args().check_source)
    print(json.dumps(result, indent=2, sort_keys=True))

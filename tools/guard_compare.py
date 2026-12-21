"""Replay a bounded preflight on 150 existing sources. No downloads or new codecs."""

import argparse
import csv
import gzip
import io
import json
import os
import platform
import time
import zlib
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

from guard import LIMIT, preflight

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "studies/guard"
PATHS = {"west": "RinexEurope", "history": "RinexRoute", "tracks": "RinexTracks"}
PINS = {
    "west/inputs.json": "30771e5b9e905c117c84db44dd3e2df74e9fbb0a2eb739d469f2e15d050c40fb",
    "history/inputs.json": "e036605ceea01e0cd5b508255f282a488a6e22da77dd6ed4cf74f2baa79d6a6f",
    "tracks/inputs.json": "02e3469d27bc1318cf20f9f6c1dedff68e8938a25741e3c015329467b287c326",
    "tracks/measurements.jsonl": "622d626a3df57ff36411b539d1bf6ccd90d4075bc059b3c986bd2f7efbc4ea35",
    "tracks/by_site.csv": "2bdb80e7ffaa27712b0c5b64cf244743b7081f861e7cb61c57f84096b2ae3364",
    "rivals/selection.json": "89de3f6231c9f43e7baf4f17844bd798505b43133c88a199ce32a431cd1fd8fb",
    "rivals/measurements.jsonl": "4d9cb5767b3e86515a5829099503efad7c804d88bad5d94c6573c475d97c617d",
    "rivals/by_site.csv": "7cfca1356105191c75f63c6e13a019ef4fec0d153bbacfd946a34374e982189e",
}


def require(condition, label):
    if not condition:
        raise ValueError(label)


def digest(blob):
    return sha256(blob).hexdigest()


def identities():
    names = ("guard.py", "guard_compare.py", "guard_analysis.py", "guard_audit.cjs")
    return {f: digest((ROOT / "tools" / f).read_bytes()) for f in names}


def cases(rivals):
    content = {}
    for name, pin in PINS.items():
        path = (
            (rivals / name[7:])
            if name.startswith("rivals/")
            else ROOT / "studies" / name
        )
        data = path.read_bytes()
        require(digest(data) == pin, "Changed source " + name)
        if name.endswith(".json"):
            rows = json.loads(data)
        elif name.endswith(".jsonl"):
            rows = [json.loads(v) for v in data.splitlines()]
        else:
            rows = list(csv.DictReader(io.StringIO(data.decode())))
        content[name] = rows
    sources = {
        key: {r["id"]: r for r in content[key + "/inputs.json"]} for key in PATHS
    }
    all_cases = []
    for group, n in (("rivals", 101), ("tracks", 49)):
        evidence = content[group + "/measurements.jsonl"]
        table = content[group + "/by_site.csv"]
        require(len(evidence) == len(table) == n, "Missing source pair")
        for i, (row, measured) in enumerate(zip(table, evidence, strict=True)):
            require(i == measured["index"] == int(row["index"]), "Panel order")
            origin = "tracks"
            if group == "rivals":
                selected = content["rivals/selection.json"][i]
                origin = selected["study"]
                require(
                    selected["index"] == i
                    and selected["id"] == measured["id"]
                    and selected["source_sha256"] == measured["input_sha256"],
                    "Selection",
                )
            src = sources[origin][measured["id"]]
            require(
                src["source_sha256"] == measured["input_sha256"]
                and src["crx_sha256"] == measured["crx_sha256"]
                and src["published_bytes"] == measured["published_bytes"]
                and src["site"] == measured["site"] == row["site"]
                and src["id"] == int(row["id"]),
                "Input identity",
            )
            require(
                measured["paired"]
                and all(d["verified"] for d in measured["methods"].values()),
                "Historical receipt incomplete",
            )
            keys = ["rxp", "ppmd8", "zstd9"] + (
                ["delivery"] if group == "rivals" else []
            )
            methods = measured["methods"]
            for key in keys:
                if key + "_bytes" in row:
                    require(
                        int(row[key + "_bytes"]) == methods[key]["size"], "Method size"
                    )
            minimum = min(
                [src["published_bytes"]]
                + [
                    d["size"]
                    for k, d in methods.items()
                    if k not in {"rxp", "arc", "delivery", "arc_delivery"}
                ]
            )
            level = "deep" if measured["deep"] else "ppmd"
            require(int(row[level + "_bytes"]) == minimum, "Reference mismatch")
            subset = (
                ("stress" if i >= 96 else "dates")
                if group == "rivals"
                else (src["exposure"] + "-" + src["category"])
            )
            all_cases.append(
                {
                    "key": group + "/" + str(i),
                    "group": group,
                    "index": i,
                    "origin": origin,
                    "subset": subset,
                    "deep": measured["deep"],
                    "source": src,
                    "methods": {
                        k: {
                            "bytes": methods[k]["size"],
                            "encoder_s": methods[k]["encode"]["cpu_s"],
                            "decoder_s": methods[k]["decode"]["cpu_s"],
                        }
                        for k in keys
                    },
                    "reference": minimum,
                }
            )
    require(len(all_cases) == 150, "Wrong denominator")
    return all_cases


def evaluate(case, originals):
    src = case["source"]
    origin = case["origin"]
    folder = originals / PATHS[origin] / "cache" / origin
    path = folder / src["url"].rsplit("/", 1)[-1]
    require(path.resolve().parent == folder.resolve(), "Unrecognized file")
    wall, cpu = time.perf_counter_ns(), time.process_time_ns()
    with path.open("rb") as stream:
        prefix = stream.read(LIMIT)
    advisory = preflight(prefix)
    elapsed, cost = time.perf_counter_ns() - wall, time.process_time_ns() - cpu
    # Verify pinning outside measured work. This costs a separate full read.
    blob = path.read_bytes()
    require(
        blob[:LIMIT] == prefix and digest(blob) == src["source_sha256"],
        "Published bytes",
    )
    raw = gzip.decompress(blob)
    require(digest(raw) == src["crx_sha256"], "CRX integrity")
    if origin == "tracks":
        require(advisory["category"] == src["category"], "Frozen declaration screen")
    return {
        "key": case["key"],
        "source_sha256": src["source_sha256"],
        "crx_sha256": src["crx_sha256"],
        "prefix_sha256": digest(prefix),
        "prefix_bytes": len(prefix),
        "cpu_ns": cost,
        "elapsed_ns": elapsed,
        "declarations": advisory,
    }


def main(args):
    started = time.monotonic()
    cpu = time.process_time()
    info = {
        "start_utc": datetime.now(UTC).isoformat(),
        "affinity": sorted(os.sched_getaffinity(0)),
        "pins": PINS,
        "tools": identities(),
        "python": platform.python_version(),
        "zlib": zlib.ZLIB_RUNTIME_VERSION,
        "platform": platform.platform(),
    }
    require(len(info["affinity"]) == 1, "Use taskset to restrict to one processor")
    inputs = cases(args.rivals)
    with (OUT / "prefixes.jsonl").open("xb") as file:
        for i, case in enumerate(inputs):
            require(time.monotonic() - started < 1200, "Expired")
            record = evaluate(case, args.originals)
            file.write((json.dumps(record, separators=(",", ":")) + "\n").encode())
            file.flush()
            if i % 25 == 24:
                print(i + 1, "prefixes and full input digests complete")
    info.update(
        elapsed_s=time.monotonic() - started,
        cpu_s=time.process_time() - cpu,
        finish_utc=datetime.now(UTC).isoformat(),
    )
    with (OUT / "environment.json").open("x", encoding="utf-8") as file:
        json.dump(info, file, indent=2)
        file.write("\n")
    require(info["elapsed_s"] <= 1200, "Budget")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rivals", type=Path, default=ROOT / "studies/rivals")
    p.add_argument("--originals", type=Path, required=True)
    main(p.parse_args())

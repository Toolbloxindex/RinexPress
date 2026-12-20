"""Reproduce the 24-file packet exercise. The original measurements used v0.5."""

import argparse
import hashlib
import json
import platform
import shutil
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "studies/packet"
WORK = ROOT / "build/packet"
SOURCE = WORK / "sources"
PACKET = WORK / "packet"
TOOL = ROOT / "tools/copy.cjs"
STRESS = {"SPAB", "TALV", "SMDV"}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def save(path, data):
    raw = json.dumps(data, sort_keys=True, indent=2, allow_nan=False).encode() + b"\n"
    with path.open("xb") as file:
        file.write(raw)


def panel():
    out = {}
    counts = Counter()
    for study in ("replication", "west"):
        for r in read(ROOT / "studies" / study / "inputs.json"):
            name = r["url"].rsplit("/", 1)[1]
            group = r["cohort"]
            counts[group] += 1
            if counts[group] <= 3 or r["site"] in STRESS:
                require(name not in out, name)
                out[name] = {
                    "sample": study,
                    "id": r["id"],
                    "site": r["site"],
                    "cohort": group,
                    "sha256": r["source_sha256"],
                    "bytes": r["published_bytes"],
                }
    require(len(out) == 24 and len(counts) == 7, "Changed panel")
    return out


def verify_files(root, selected):
    require({p.name for p in root.iterdir()} == set(selected), "Wrong file list")
    result = {}
    for name, info in sorted(selected.items()):
        data = (root / name).read_bytes()
        value = sha(data)
        require(len(data) == info["bytes"] and value == info["sha256"], name)
        result[name] = value
    return result


def invoke(*args):
    exe = shutil.which("node")
    if not exe:
        raise RuntimeError("Node 22 or later required")
    version = subprocess.check_output([exe, "--version"], text=True).strip()
    app = ROOT / "RinexPress.html"
    if not app.exists():
        app = ROOT / "build/web/RinexPress.html"
    environment = {
        "system": platform.system(),
        "machine": platform.machine(),
        "python": platform.python_version(),
        "node": version,
        "tool": sha(TOOL.read_bytes()),
        "app": sha(app.read_bytes()),
        "tool_bytes": TOOL.stat().st_size,
        "app_bytes": app.stat().st_size,
    }
    begin = time.perf_counter()
    obj = json.loads(
        subprocess.check_output(
            [exe, "--max-old-space-size=150", TOOL, *args], cwd=ROOT
        )
    )
    return {
        "environment": environment,
        "result": obj,
        "wall_s": time.perf_counter() - begin,
    }


def prepare(args):
    chosen = panel()
    folders = {"west": args.west, "replication": args.replication}
    require(all(folders.values()), "Pass both data cache directories.")
    SOURCE.mkdir(parents=True, exist_ok=False)
    for name, row in chosen.items():
        shutil.copyfile(folders[row["sample"]] / name, SOURCE / name)
    verify_files(SOURCE, chosen)
    x = invoke("prepare", SOURCE, PACKET)
    x["panel"] = chosen
    x["sources_after"] = verify_files(SOURCE, chosen)
    x["packet_files"] = {p.name: p.stat().st_size for p in sorted(PACKET.iterdir())}
    x["index"] = (PACKET / "index.json").read_text(encoding="utf-8")
    save(WORK / "prepare.json", x)
    print(x["result"], flush=True)


def raw_copy(where, chosen):
    begin = time.perf_counter()
    where.mkdir()
    for name in sorted(chosen):
        dest = where / name
        original = (SOURCE / name).read_bytes()
        with dest.open("xb") as f:
            f.write(original)
        require(
            original == dest.read_bytes() and sha(original) == chosen[name]["sha256"],
            name,
        )
    return time.perf_counter() - begin


def recover():
    chosen = panel()
    key = platform.system().lower()
    require(key in {"windows", "linux"}, "Choose a Windows or Linux receiver")
    x = read(WORK / "prepare.json")
    sig = x["result"]["indexSHA256"]
    direct = WORK / ("direct-" + key)
    restored = WORK / ("restored-" + key)
    verify_files(SOURCE, chosen)
    if key == "windows":
        seconds = raw_copy(direct, chosen)
    y = invoke("restore", PACKET, restored, sig)
    if key == "linux":
        seconds = raw_copy(direct, chosen)
    y["direct_copy_s"] = seconds
    y["restored"] = verify_files(restored, chosen)
    y["sources_after"] = verify_files(SOURCE, chosen)
    for name in chosen:
        require((SOURCE / name).read_bytes() == (restored / name).read_bytes(), name)
    save(WORK / (key + ".json"), y)
    print(y["result"], "Direct file copy", seconds, "s")


def report(folder):
    chosen = panel()
    expected = {k: v["sha256"] for k, v in chosen.items()}
    job = read(folder / "prepare.json")
    require(
        job["panel"] == chosen and job["sources_after"] == expected,
        "Preparation mismatch",
    )
    digest = sha(job["index"].encode())
    index = json.loads(job["index"])
    objects = {"index.json": len(job["index"].encode()), "index.sha256": 65}
    require(
        [m["name"] for m in index["records"]] == sorted(chosen), "Membership mismatch"
    )
    for i, record in enumerate(index["records"]):
        r = chosen[record["name"]]
        require(
            record["sha256"] == r["sha256"]
            and record["bytes"] == r["bytes"]
            and 0 < record["stored"] <= r["bytes"],
            "Record size or digest",
        )
        objects[f"{i:06d}." + record["kind"]] = record["stored"]
    require(job["packet_files"] == objects, "Disk totals disagree")
    original = sum(x["bytes"] for x in chosen.values())
    packet = sum(objects.values())
    saved = original - packet
    env = job["environment"]
    setup = env["tool_bytes"] + env["app_bytes"]
    cases = {}
    for host in ("windows", "linux"):
        receipt = read(folder / (host + ".json"))
        require(receipt["environment"]["system"].lower() == host, "Incorrect platform")
        for field in ("app", "tool", "app_bytes", "tool_bytes"):
            require(receipt["environment"][field] == env[field], "Different " + field)
        require(
            receipt["restored"] == receipt["sources_after"] == expected,
            host + " restoration",
        )
        for item in (job, receipt):
            r = item["result"]
            require(
                r["sourceBytes"] == original
                and r["packetBytes"] == packet
                and r["files"] == 24
                and r["indexSHA256"] == digest,
                host + " totals",
            )
        penalty = receipt["wall_s"] - receipt["direct_copy_s"]
        cases[host] = {
            "restore_s": receipt["wall_s"],
            "direct_copy_s": receipt["direct_copy_s"],
            "preinstalled_mbps": 8e-6 * saved / penalty if penalty > 0 else None,
            "first_download_mbps": 8e-6 * (saved - setup) / penalty
            if penalty > 0
            else None,
        }
    return {
        "files": len(expected),
        "source_bytes": original,
        "packet_bytes": packet,
        "decoder_and_command": setup,
        "packed": job["result"]["packed"],
        "unchanged": job["result"]["originals"],
        "prepare_s": job["wall_s"],
        "saved_fraction": saved / original,
        "first_use_saved_fraction": (saved - setup) / original,
        "receivers": cases,
        "volume_pass": (4 * saved >= original and saved > setup),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("prepare", "recover", "report", "check"))
    p.add_argument("--west", type=Path)
    p.add_argument("--replication", type=Path)
    a = p.parse_args()
    if a.action == "prepare":
        prepare(a)
    elif a.action == "recover":
        recover()
    else:
        summary = report(WORK if a.action == "report" else OUT)
        if a.action == "check":
            require(summary == read(OUT / "summary.json"), "Recorded report differs")
        else:
            save(WORK / "summary.json", summary)
        print(json.dumps(summary, indent=2))
        sys.exit(0 if summary["volume_pass"] else 1)

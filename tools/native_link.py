"""Match the earlier 16-file Windows loopback sequence on one Linux CPU."""

import argparse
import gzip
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from native_pacing import (
    JOBS,
    checks,
    load,
    paced,
    pack,
    recover,
    require,
    sha,
    store,
    verify,
)
from relay_package import BUNDLE, SOURCE, unpack, verified

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "studies/native-link"
WORK = ROOT / "build/native-link"
TOOL = ROOT / "tools/native_copy.py"
ENGINE = "46526979610426f5e63c3f8ec1435f4137ffef2d813e243c1c03452e4bd3cdd6"
TOOL_HASH = "e90f89bdfdff07c8723f2fe6c514389e9a5312e76811f1848fb12cdcba61bdb1"
PACING_HASH = "6f057af4086f4ad6980e8f4041e7039f99d49ce000db054b517b6aff75539bfb"
INPUTS = "9ae639240c42d8f469242a3f4de2d2aa5e6c7245f8f16c9ec3b8df78b731ba03"
# From the earlier Windows environment.json. This identity comparison is
# orthogonal to the measured time gates, so differences remain visible.
WINDOWS = {
    "environment": "91227e559222907c557d9d7a531340b233a79924472d423f09d5c086e34629a7",
    "index": "363369b96209707917771f14e068351b41adbee14c14048988061f0e0e3b964c",
    "direct": "5b68de3cf791e02a569b771bf070d12c973262facadf8d1f978e156c8d5d8081",
    "packet": "414070d959d5f8b574cf6bcf7053e6c5429c5fc9933eb1ce08ed04afb46a453c",
}


def panel():
    p = ROOT / "studies/relay/loopback.json"
    require(sha(p.read_bytes()) == INPUTS, "Changed input list")
    records = load(p)
    selected = {r["url"].rsplit("/", 1)[1]: r["source_sha256"] for r in records}
    require(
        len(selected) == 16 and all(r["role"] == "loopback" for r in records),
        "Changed membership",
    )
    return selected


def trusted():
    receipt = verified()
    require(
        receipt["sha256"] == ENGINE and sha(TOOL.read_bytes()) == TOOL_HASH,
        "Changed local software",
    )
    require(
        sha((ROOT / "tools/native_pacing.py").read_bytes()) == PACING_HASH,
        "Timing change",
    )
    return receipt


def install(where, receipt, alias):
    # The package reader always uses the trusted local BUNDLE constant.
    # No path or executable is selected from a transferred byte stream.
    where.mkdir()
    unpack(where, receipt, alias)
    return where


def invoke(library, action, input_dir, output_dir, pin=None):
    command = [
        sys.executable,
        "-I",
        "-S",
        "-B",
        str(TOOL),
        "--library",
        str(library),
        action,
        str(input_dir),
        str(output_dir),
    ]
    if pin:
        command.extend(["--pin", pin])
    return json.loads(subprocess.check_output(command, cwd=ROOT, timeout=240))


def smoke():
    from fixture import synthetic

    receipt = trusted()
    with tempfile.TemporaryDirectory(prefix="native-test-") as tmp:
        base = Path(tmp)
        local = install(base / "trusted", receipt, "native_smoke")
        src = base / "original"
        src.mkdir()
        (src / "TEST.crx.gz").write_bytes(
            gzip.compress(synthetic(), compresslevel=6, mtime=0)
        )
        (src / "TEST2.crx").write_bytes(b"012345")
        packet = base / "packet"
        prepared = invoke(local, "prepare", src, packet)
        require(prepared["files"] == 2 and prepared["originals"] == 1, "Storage policy")
        sig = prepared["indexSHA256"]
        restored = base / "restored"
        result = invoke(local, "restore", packet, restored, sig)
        require(result["indexSHA256"] == sig, "Round trip")
        verify(restored, {p.name: sha(p.read_bytes()) for p in src.iterdir()})
        # Test a malformed object on a local artificial packet only.
        obj = packet / "000000.rxp"
        saved = obj.read_bytes()
        obj.write_bytes(saved[:-1] + bytes([saved[-1] ^ 1]))
        failed = subprocess.run(
            [
                sys.executable,
                "-I",
                "-S",
                "-B",
                str(TOOL),
                "--library",
                str(local),
                "restore",
                str(packet),
                str(base / "rejected"),
                "--pin",
                sig,
            ],
            check=False,
            capture_output=True,
            timeout=30,
        )
        require(
            failed.returncode != 0 and b"Object changed" in failed.stderr,
            "Corruption control",
        )
    print(
        "Verified both storage policies, corrupted packet rejection and",
        len(panel()),
        "input identities",
    )


def elapsed_cpu():
    import resource

    c = resource.getrusage(resource.RUSAGE_CHILDREN)
    return time.process_time() + c.ru_stime + c.ru_utime


def run(cache):
    from native_abi import inspect

    require(
        sys.platform == "linux" and len(os.sched_getaffinity(0)) == 1,
        "Pin one Linux logical CPU",
    )
    os.environ["GOMAXPROCS"] = "1"
    software_receipt = trusted()
    selected = panel()
    abi = inspect(SOURCE)
    require(
        abi["python"] == "3.14.4"
        and abi["machine"] == "x86_64"
        and abi["sys_zstd"] == "1.5.7",
        "Runtime changed",
    )
    source = WORK / "original"
    packet_dir = WORK / "prepared"
    WORK.mkdir(exist_ok=False)
    source.mkdir()
    for name in selected:
        shutil.copyfile(cache / name, source / name)
    verify(source, selected)
    local = install(WORK / "trusted", software_receipt, "native_local")
    start, cpu = time.perf_counter(), elapsed_cpu()
    preparation = invoke(local, "prepare", source, packet_dir)
    wall = time.perf_counter() - start
    prepare_cpu = elapsed_cpu() - cpu
    verify(source, selected)
    base = {p.name: p.read_bytes() for p in sorted(source.iterdir())}
    packet = {p.name: p.read_bytes() for p in sorted(packet_dir.iterdir())}
    software = {"software-1": BUNDLE.read_bytes(), "software-2": TOOL.read_bytes()}
    streams = {"direct": base, "packet": packet, "cold": packet | software}
    wires = {k: pack(v) for k, v in streams.items()}
    descriptor = {
        "host": "Linux",
        "cpu": next(iter(os.sched_getaffinity(0))),
        "engine": ENGINE,
        "command": TOOL_HASH,
        "pacing": PACING_HASH,
        "receiver_bytes": sum(map(len, software.values())),
        "package": software_receipt,
        "abi": abi,
        "prepare": preparation,
        "prepare_wall_s": wall,
        "prepare_cpu_s": prepare_cpu,
        "wire": {k: {"bytes": len(b), "sha256": sha(b)} for k, b in wires.items()},
    }
    store(WORK / "environment.json", descriptor)
    print("Sender ready", wall, "s", flush=True)
    t0 = time.monotonic()
    for j, (speed, route) in enumerate(JOBS):
        require(time.monotonic() - t0 < 1650, "Time limit")
        to = WORK / f"r{j:02d}"
        data = wires[route]
        start = time.perf_counter()
        observed, transmit = paced(data, speed)
        arrived = time.perf_counter()
        c = elapsed_cpu()
        files = recover(observed, streams[route])
        library = local
        if route == "cold":
            for key, expected in software.items():
                require(files.pop(key) == expected, "Application transfer differs")
            # Install only the independent trusted local package. Transferred
            # software remains an inert in-memory copy, never written or loaded.
            library = install(WORK / "cold", trusted(), "native_cold")
        to.mkdir()
        for name, value in files.items():
            (to / name).write_bytes(value)
        receipt = None
        if route != "direct":
            restored = WORK / f"out{j:02d}"
            receipt = invoke(
                library, "restore", to, restored, preparation["indexSHA256"]
            )
        else:
            restored = to
        delivered = verify(restored, selected)
        end = time.perf_counter()
        report = {
            "id": j,
            "route": route,
            "mbps": speed,
            "wire_bytes": len(observed),
            "wire_s": transmit,
            "receiver_s": end - arrived,
            "elapsed_s": end - start,
            "receiver_cpu_s": elapsed_cpu() - c,
            "receipt": receipt,
            "restored": delivered,
            "wire_sha256": sha(observed),
        }
        store(WORK / f"r{j:02d}.json", report)
        print(
            j,
            route,
            speed,
            "wire",
            round(transmit, 3),
            "receiver",
            round(end - arrived, 3),
            "all",
            round(end - start, 3),
            flush=True,
        )
    verify(source, selected)
    require(time.monotonic() - t0 <= 1800, "Paced limit")
    print("Measurement elapsed", time.monotonic() - t0)
    store(WORK / "summary.json", summarize(WORK))


def summarize(folder):
    selected = panel()
    env = load(folder / "environment.json")
    require(
        env["engine"] == ENGINE == env["package"]["sha256"]
        and env["command"] == TOOL_HASH
        and env["pacing"] == PACING_HASH,
        "Decoder",
    )
    require(
        env["receiver_bytes"] == env["package"]["bytes"] + TOOL.stat().st_size,
        "Software accounting",
    )
    require(
        env["wire"]["cold"]["bytes"] - env["wire"]["packet"]["bytes"]
        == env["receiver_bytes"] + 2 * (10 + len("software-1") + 32),
        "Software framing",
    )
    q = env["prepare"]
    require(q["files"] == 16 and q["sourceBytes"] == 10689094, "Sender panel")
    totals = {}
    for i, (speed, route) in enumerate(JOBS):
        r = load(folder / f"r{i:02d}.json")
        method = env["wire"][route]
        require((r["id"], r["mbps"], r["route"]) == (i, speed, route), "Order")
        require(
            r["restored"] == selected
            and r["wire_sha256"] == method["sha256"]
            and r["wire_bytes"] == method["bytes"],
            "Byte conservation",
        )
        require(
            r["receiver_cpu_s"] >= 0
            and r["receiver_s"] > 0
            and r["elapsed_s"] >= r["wire_s"] + r["receiver_s"] - 1e-6,
            "Timing",
        )
        if route != "direct":
            require(
                all(
                    r["receipt"][k] == q[k]
                    for k in ("files", "packetBytes", "sourceBytes", "indexSHA256")
                ),
                "Receiver mismatch",
            )
        pacing = r["wire_s"] * speed * 125000 / r["wire_bytes"]
        totals.setdefault((speed, route), []).append((r["elapsed_s"], pacing))
    result = decide(totals, env["prepare_wall_s"])
    result["same_as_windows"] = {
        "index": q["indexSHA256"] == WINDOWS["index"],
        "direct": env["wire"]["direct"]["sha256"] == WINDOWS["direct"],
        "packet": env["wire"]["packet"]["sha256"] == WINDOWS["packet"],
    }
    return result


def decide(totals, preparation):
    out = {}
    for speed in (1, 5, 20):
        direct = totals[speed, "direct"]
        packed = totals[speed, "packet"]
        gains = [1 - p / d for (d, _), (p, _) in zip(direct, packed, strict=True)]
        ok = all(0.99 <= x <= 1.15 for _, x in direct + packed)
        boundary = 0.20 if speed == 1 else 0.10
        status = (
            "INCONCLUSIVE"
            if not ok
            else "DIAGNOSTIC"
            if speed == 20
            else "PROMISING"
            if min(gains) >= boundary
            else "STOP"
        )
        out[str(speed)] = {
            "relative_savings": gains,
            "direct": direct,
            "packet": packed,
            "decision": status,
        }
    cold = totals[1, "cold"]
    direct = totals[1, "direct"]
    all_s = cold[0][0] + preparation
    gains = [1 - all_s / d for d, _ in direct]
    ok = all(0.99 <= x <= 1.15 for _, x in cold + direct)
    out["cold"] = {
        "elapsed_including_sender": all_s,
        "relative_savings": gains,
        "cold": cold,
        "decision": "INCONCLUSIVE"
        if not ok
        else "PROMISING"
        if min(gains) >= 0.10
        else "STOP",
    }
    return json.loads(json.dumps(out))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("step", choices=("test", "run", "check"))
    p.add_argument("--cache", type=Path, default=ROOT / "cache/relay")
    a = p.parse_args()
    checks()
    if a.step == "test":
        smoke()
    if a.step == "run":
        run(a.cache)
    if a.step == "check":
        report = summarize(OUT)
        require(report == load(OUT / "summary.json"), "Summary changed")
        print({k: v["decision"] for k, v in report.items() if "decision" in v})
        print("Windows identities", report["same_as_windows"])

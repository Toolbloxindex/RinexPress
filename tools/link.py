"""Paced Windows loopback transfer of the independent, four-site 1 Hz panel."""

import argparse
import hashlib
import io
import json
import platform
import shutil
import socket
import struct
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "studies/link"
WORK = ROOT / "build/link"
TOOL = ROOT / "tools/copy.cjs"
SOURCE = WORK / "original"
PACKET = WORK / "prepared"
ENGINE = "768b0e66571424a68984bb03a80af8434dd16ea59012809141b2f30019b33332"
TOOL_HASH = "affe79217435406b760bc48070e47449b4d3aa2440106ed8568050d072600047"
INPUTS = "9ae639240c42d8f469242a3f4de2d2aa5e6c7245f8f16c9ec3b8df78b731ba03"
JOBS = [
    (1, "direct"),
    (1, "packet"),
    (5, "packet"),
    (5, "direct"),
    (20, "direct"),
    (20, "packet"),
    (5, "direct"),
    (5, "packet"),
    (1, "packet"),
    (1, "direct"),
    (1, "cold"),
]


def require(ok, where):
    if not ok:
        raise ValueError(where)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def store(path, value):
    raw = json.dumps(value, indent=2, sort_keys=True, allow_nan=False).encode() + b"\n"
    with path.open("xb") as f:
        f.write(raw)


def load(p):
    return json.loads(p.read_bytes())


def panel():
    p = OUT / "loopback.json"
    require(sha(p.read_bytes()) == INPUTS, "Changed input list")
    records = load(p)
    selected = {r["url"].rsplit("/", 1)[1]: r["source_sha256"] for r in records}
    require(
        len(selected) == 16 and all(r["role"] == "loopback" for r in records),
        "Changed membership",
    )
    return selected


def pack(files):
    stream = io.BytesIO()
    for name, value in files.items():
        key = name.encode("ascii")
        stream.write(struct.pack("<HQ", len(key), len(value)))
        stream.write(key)
        stream.write(hashlib.sha256(value).digest())
        stream.write(value)
    return stream.getvalue()


def recover(data, allowed):
    source = io.BytesIO(data)
    files = {}
    while source.tell() < len(data):
        n, k = struct.unpack("<HQ", source.read(10))
        name = source.read(n).decode("ascii")
        require(name in allowed and name not in files, "Frame names")
        digest = source.read(32)
        value = source.read(k)
        require(
            len(value) == k and hashlib.sha256(value).digest() == digest, "Frame digest"
        )
        files[name] = value
    require(set(files) == set(allowed), "Frame incomplete")
    return files


def paced(data, mbps):
    a, b = socket.socketpair(socket.AF_INET, socket.SOCK_STREAM)
    with a, b, ThreadPoolExecutor(1) as pool:
        require(
            a.getsockname()[0] == b.getsockname()[0] == "127.0.0.1",
            "Localhost required",
        )
        a.settimeout(8)
        b.settimeout(8)
        a.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        rate = mbps * 125000
        # Release each 20 ms chunk only after its link time has elapsed.
        step = rate // 50
        start = time.perf_counter()

        def sender():
            for i in range(0, len(data), step):
                end = min(len(data), i + step)
                delay = start + end / rate - time.perf_counter()
                if delay > 0:
                    time.sleep(delay)
                a.sendall(data[i:end])
            a.shutdown(socket.SHUT_WR)

        job = pool.submit(sender)
        out = bytearray()
        while True:
            buf = b.recv(262144)
            if not buf:
                break
            out.extend(buf)
        duration = time.perf_counter() - start
        job.result()
        require(bytes(out) == data, "Loopback bytes")
        return out, duration


def checks():
    frame = pack({"A": b"test"})
    require(recover(frame, {"A"})["A"] == b"test", "Frame check")
    try:
        recover(frame[:-1] + bytes([frame[-1] ^ 1]), {"A"})
    except ValueError as e:
        require(str(e) == "Frame digest", "Wrong failure")
    else:
        raise ValueError("Corruption accepted")


def node(args):
    tool = shutil.which("node")
    return json.loads(
        subprocess.check_output(
            [tool, "--max-old-space-size=150", TOOL, *args], cwd=ROOT
        )
    )


def verify(directory, selected):
    hashes = {p.name: sha(p.read_bytes()) for p in directory.iterdir()}
    require(hashes == selected, "Receiver output mismatch")
    return hashes


def run(cache):
    checks()
    selected = panel()
    app = ROOT / "RinexPress.html"
    if not app.exists():
        app = ROOT / "build/web/RinexPress.html"
    require(
        sha(app.read_bytes()) == ENGINE and sha(TOOL.read_bytes()) == TOOL_HASH,
        "Use the registered receiver build",
    )
    runtime = subprocess.check_output(
        [shutil.which("node"), "--version"], text=True
    ).strip()
    SOURCE.mkdir(parents=True, exist_ok=False)
    for name in selected:
        shutil.copyfile(cache / name, SOURCE / name)
    verify(SOURCE, selected)
    ts = time.perf_counter()
    preparation = node(["prepare", SOURCE, PACKET])
    wall = time.perf_counter() - ts
    verify(SOURCE, selected)
    base = {p.name: p.read_bytes() for p in sorted(SOURCE.iterdir())}
    packet = {p.name: p.read_bytes() for p in sorted(PACKET.iterdir())}
    software = {"software-1": app.read_bytes(), "software-2": TOOL.read_bytes()}
    streams = {"direct": base, "packet": packet, "cold": packet | software}
    wires = {k: pack(v) for k, v in streams.items()}
    descriptor = {
        "node": runtime,
        "python": platform.python_version(),
        "host": platform.system(),
        "engine": ENGINE,
        "command": TOOL_HASH,
        "receiver_bytes": sum(map(len, software.values())),
        "prepare": preparation,
        "prepare_wall_s": wall,
        "wire": {k: {"bytes": len(b), "sha256": sha(b)} for k, b in wires.items()},
    }
    store(WORK / "environment.json", descriptor)
    print("Sender ready", wall, descriptor["wire"], flush=True)
    t0 = time.monotonic()
    for j, (speed, route) in enumerate(JOBS):
        require(time.monotonic() - t0 < 1650, "Time limit")
        to = WORK / f"r{j:02d}"
        data = wires[route]
        start = time.perf_counter()
        observed, transmit = paced(data, speed)
        arrived = time.perf_counter()
        files = recover(observed, streams[route])
        if route == "cold":
            # Never execute bytes received from the stream.
            for key, expected in software.items():
                require(files.pop(key) == expected, "Application transfer differs")
        to.mkdir()
        for name, value in files.items():
            (to / name).write_bytes(value)
        receipt = None
        if route != "direct":
            restored = WORK / f"out{j:02d}"
            receipt = node(["restore", to, restored, preparation["indexSHA256"]])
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
    verify(SOURCE, selected)
    print("Measurement elapsed", time.monotonic() - t0)
    store(WORK / "summary.json", summarize(WORK))


def summarize(folder):
    selected = panel()
    env = load(folder / "environment.json")
    require(env["engine"] == ENGINE and env["command"] == TOOL_HASH, "Decoder")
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
        if route != "direct":
            require(
                all(
                    r["receipt"][k] == q[k]
                    for k in ("files", "packetBytes", "sourceBytes", "indexSHA256")
                ),
                "Receiver result",
            )
        pacing = r["wire_s"] * speed * 125000 / r["wire_bytes"]
        totals.setdefault((speed, route), []).append((r["elapsed_s"], pacing))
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
    all_s = cold[0][0] + env["prepare_wall_s"]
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
    p.add_argument("--cache", type=Path)
    a = p.parse_args()
    checks()
    if a.step == "test":
        print("Checks passed", len(panel()))
    if a.step == "run":
        run(a.cache)
    if a.step == "check":
        report = summarize(OUT)
        require(report == load(OUT / "summary.json"), "Summary changed")
        print({k: v["decision"] for k, v in report.items()})

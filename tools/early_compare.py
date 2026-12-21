"""Replay three early producer schedules using the archived bytes as ground truth."""

import argparse
import gzip
import json
import os
import platform
import struct
import sys
import time
import zlib
from bisect import bisect_left
from datetime import UTC, datetime
from hashlib import sha256
from io import BytesIO
from pathlib import Path

from window_epochs import TICKS, timestamp

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "studies/early"
sys.path.insert(0, str(ROOT / "src"))
from rinexpress import archive

FIXED = {
    "studies/quarter/inputs.json": "bbedd7a0fac894850cda8d53931b4ae43ef6b2b3b8e50c3f0d118cd3e04ee827",
    "studies/quarter/measurements.jsonl": "032e016244563a5d353fc968897474a7503e606b2934f9703bda85897fed3c27",
    "studies/quarter/summary.json": "a7ab07ce9bc7397451d15f03660fd1789579f4f5abb3e315bce39c15a801c1fe",
    "src/rinexpress/archive.py": "1beed8e3ab6fd5e4906f7d2b0c3b7ce7b4646bc726a2af27a669e4dea5a442c6",
    "tools/window_epochs.py": "414db0d461d6bb63fc1af6220b63e8d960cc90552b9d0a17ff6bf145a7e6cd90",
}
STEP = 131072
ROUTES = ("known", "held", "body")
# Sequence, source block, encoded length, route, gzip header length, CRX header length.
FRAME = struct.Struct("<8sIIIIII32s")
END = struct.Struct("<32s32s960x")
MAGIC = b"EARLY001"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(blob):
    return sha256(blob).hexdigest()


def sources():
    files = list(FIXED) + [
        "tools/early_compare.py",
        "tools/early_model.py",
        "tools/early_analysis.py",
        "tools/early_audit.cjs",
        "studies/early/plan.lock.json",
    ]
    return {f: digest((ROOT / f).read_bytes()) for f in files}


def prior():
    path = ROOT / "studies/quarter"
    for filename, expected in FIXED.items():
        if filename.startswith("studies/"):
            require(digest((ROOT / filename).read_bytes()) == expected, filename)
    assignments = json.loads((path / "inputs.json").read_bytes())
    receipts = [
        json.loads(v) for v in (path / "measurements.jsonl").read_bytes().splitlines()
    ]
    index = {x["id"]: x for x in receipts}
    require(len(index) == len(receipts) == 655, "Quarter measurements")
    pairs = []
    for r in assignments:
        if r["exposure"] != "fresh":
            continue
        p = index[r["id"]]
        for k in (
            "site",
            "group",
            "slot",
            "exposure",
            "source_sha256",
            "crx_sha256",
            "published_bytes",
            "crx_bytes",
        ):
            require(p[k] == r[k], k)
        require(p["methods"]["delivery"]["recipe"] == "gzip-128k", "Writer support")
        pairs.append((r, p))
    require(len({r["id"] for r, p in pairs}) == len(pairs) == 528, "Panel membership")
    return pairs


def epoch_ends(raw, group, slot, clock):
    """CRINEX 3 epoch line edits. Reject event records or non-observation cases."""
    start = datetime.strptime(group + slot, "%Y%j%H%M")
    stream = BytesIO(raw)
    while True:
        line = stream.readline()
        require(line.endswith(b"\n"), "Unterminated header")
        if line[60:73] == b"END OF HEADER":
            header = stream.tell()
            break
    offsets, times = [], []
    line = None
    while stream.tell() < len(raw):
        entry = stream.readline().rstrip(b"\r\n")
        if entry.startswith(b">"):
            line = bytearray(b" " * 35)
        require(line is not None, "Missing first epoch")
        for i, b in enumerate(entry[:35]):
            if b != 32:
                line[i] = 32 if b == 38 else b
        require(line[31] in b"01", "Event")
        satellites = int(line[32:35])
        require(0 < satellites < 1000, "Satellite count")
        t = timestamp(bytes(line), start)
        require(
            0 <= t < 900 * TICKS and (not times or t > times[-1]), "Out-of-order time"
        )
        for _ in range(1 + satellites):
            require(stream.readline() != b"", "Truncated epoch")
        times.append(t)
        offsets.append(stream.tell())
    require(times, "No epochs")
    stats = {
        "count": len(times),
        "first_ticks": times[0],
        "last_ticks": times[-1],
        "complete_grid": times == list(range(0, 900 * TICKS, TICKS)),
    }
    require(
        all(v == clock.get(k) for k, v in stats.items()),
        "Disagrees with expanded clock",
    )
    return header, offsets, times


def jobs(length, header, offsets, times, mode):
    """Earliest safe release requires a following byte, or explicit finalization."""
    require(mode in ROUTES and 0 < header < length, "Layout")
    origin = header if mode == "body" else 0
    queue = []
    for i, start in enumerate(range(origin, length, STEP)):
        end = min(start + STEP, length)
        final = end == length
        held = final or (mode == "held" and start - 32768 < header)
        # A non-final block cannot be known to be non-final at its exact end.
        epoch = times[bisect_left(offsets, end if final else end + 1)]
        queue.append(
            {
                "block": i,
                "start": start,
                "end": end,
                "ticks": epoch,
                "close": held,
                "final": final,
            }
        )
    return sorted(queue, key=lambda x: (x["close"], x["ticks"], x["block"]))


def deflate(raw, job):
    a, b = job["start"], job["end"]
    options = {"zdict": raw[a - 32768 : a]} if a else {}
    encoder = zlib.compressobj(
        6, zlib.DEFLATED, -15, 8, zlib.Z_DEFAULT_STRATEGY, **options
    )
    segment = encoder.compress(raw[a:b])
    if job["final"]:
        return segment + encoder.flush(zlib.Z_FINISH)
    return segment + encoder.flush(zlib.Z_BLOCK) + archive._align128(encoder)


def emit(seq, job, raw, original, header, mode):
    a, b = job["start"], job["end"]
    glen = hlen = 0
    if mode == "body":
        wire = zlib.compress(raw[a:b], 6)
        if job["final"]:
            gz = archive._header(original)
            glen, hlen = len(gz), header
            wire = gz + raw[:header] + wire
    else:
        wire = deflate(raw, job)
        if not a:
            wire = archive._header(original) + wire
        if job["final"]:
            wire += struct.pack("<II", zlib.crc32(raw), len(raw))
    trailer = (
        END.pack(sha256(original).digest(), sha256(raw).digest())
        if job["final"]
        else b""
    )
    frame = FRAME.pack(
        MAGIC,
        seq,
        job["block"],
        len(wire),
        ROUTES.index(mode),
        glen,
        hlen,
        sha256(wire).digest(),
    )
    return frame + wire + trailer


def receive(frames, mode):
    """Check all framing, reassemble by block and independently decode both products."""
    packets = {}
    prefix = gzip_header = b""
    require(frames and mode in ROUTES, "No packets")
    for seq, frame in enumerate(frames):
        magic, num, i, size, route, glen, hlen, want = FRAME.unpack_from(frame)
        require(
            magic == MAGIC and seq == num and route == ROUTES.index(mode),
            "Packet order",
        )
        require(i < len(frames) and i not in packets, "Block identity")
        final = seq + 1 == len(frames)
        require((i + 1 == len(frames)) == final, "Closing block")
        stop = FRAME.size + size
        require(len(frame) == stop + (END.size if final else 0), "Payload length")
        payload = frame[FRAME.size : stop]
        require(sha256(payload).digest() == want, "Block digest")
        if mode == "body" and final:
            require(hlen > 0 and glen >= 10 and glen + hlen < size, "Prefix sizes")
            gzip_header, prefix = payload[:glen], payload[glen : glen + hlen]
            payload = payload[glen + hlen :]
        else:
            require(glen == hlen == 0, "Unexpected prefix")
        packets[i] = payload if mode != "body" else zlib.decompress(payload)
        if final:
            expected, crx = END.unpack_from(frame, stop)
            require(frame[stop:] == END.pack(expected, crx), "Reserved field")
    data = b"".join(packets[i] for i in range(len(packets)))
    if mode == "body":
        raw = prefix + data
        original = archive._gzip(gzip_header, archive._deflate128(raw), raw)
    else:
        original = data
    restored = gzip.decompress(original)
    require(
        sha256(restored).digest() == crx and sha256(original).digest() == expected,
        "Reconstruction mismatch",
    )
    if mode == "body":
        require(restored == raw, "Writer round trip")
    return original, restored


def replay(original, raw, timeline, mode):
    header, offsets, times = timeline
    queue = jobs(len(raw), header, offsets, times, mode)
    frames = []
    for seq, job in enumerate(queue):
        start = time.process_time_ns()
        frame = emit(seq, job, raw, original, header, mode)
        job["sender_ns"] = time.process_time_ns() - start
        job["wire_bytes"] = len(frame)
        frames.append(frame)
    start = time.process_time_ns()
    result, restored = receive(frames, mode)
    receiver = time.process_time_ns() - start
    require(result == original and restored == raw, "Recovered bytes differ")
    return {
        "jobs": queue,
        "receiver_ns": receiver,
        "source_sha256": digest(result),
        "crx_sha256": digest(restored),
        "packet_sha256": digest(b"".join(frames)),
    }


def measure(folder, r, receipt):
    file = folder / r["url"].rsplit("/", 1)[-1]
    require(file.resolve().parent == folder.resolve(), "Source location")
    original = file.read_bytes()
    require(digest(original) == r["source_sha256"], "Original changed")
    raw = gzip.decompress(original)
    require(digest(raw) == r["crx_sha256"], "CRX changed")
    results = {"id": r["id"], "routes": {}}
    try:
        timeline = epoch_ends(raw, r["group"], r["slot"], receipt["clock"])
    except (ValueError, KeyError, OverflowError) as err:
        return results | {"clock_error": str(err)}
    header, offsets, times = timeline
    results.update(
        {
            "header_bytes": header,
            "gzip_header_bytes": len(archive._header(original)),
            "epochs": len(times),
            "first_ticks": times[0],
            "last_ticks": times[-1],
            "offsets_sha256": digest(
                b"".join(
                    struct.pack("<IQ", pos, tick)
                    for pos, tick in zip(offsets, times, strict=True)
                )
            ),
        }
    )
    i = r["id"] % len(ROUTES)
    for mode in ROUTES[i:] + ROUTES[:i]:
        try:
            results["routes"][mode] = replay(original, raw, timeline, mode)
        except (
            ValueError,
            gzip.BadGzipFile,
            zlib.error,
            struct.error,
            EOFError,
        ) as err:
            results["routes"][mode] = {"failure": str(err)}
    return results


def main(folder):
    start, cpu = time.perf_counter(), time.process_time()
    info = {
        "started": datetime.now(UTC).isoformat(),
        "platform": platform.platform(),
        "python": platform.python_version(),
        "zlib": zlib.ZLIB_RUNTIME_VERSION,
        "affinity": sorted(os.sched_getaffinity(0)),
        "sources": sources(),
    }
    require(len(info["affinity"]) == 1, "Use taskset to restrict to one processor")
    require(all(info["sources"][k] == v for k, v in FIXED.items()), "Frozen inputs")
    with (OUT / "environment.json").open("x", encoding="utf-8") as file:
        json.dump(info, file, indent=2)
        file.write("\n")
    with (OUT / "measurements.jsonl").open("xb") as file:
        for i, (row, previous) in enumerate(prior(), 1):
            require(time.perf_counter() - start < 3600, "Replay time budget exhausted")
            t, c = time.perf_counter_ns(), time.process_time_ns()
            result = measure(folder, row, previous)
            result.update(
                cpu_ns=time.process_time_ns() - c, elapsed_ns=time.perf_counter_ns() - t
            )
            file.write((json.dumps(result, separators=(",", ":")) + "\n").encode())
            file.flush()
            if i % 8 == 0:
                print(i, "replays complete")
    info.update(
        finished=datetime.now(UTC).isoformat(),
        elapsed_s=time.perf_counter() - start,
        cpu_s=time.process_time() - cpu,
    )
    (OUT / "environment.json").write_text(
        json.dumps(info, indent=2) + "\n", encoding="utf-8"
    )
    require(info["elapsed_s"] <= 3600, "Replay exceeded time budget")
    print("Completed 528 assignments.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    main(parser.parse_args().input)

"""Framing and pacing from the earlier Node loopback at af1ca20.

Use an explicit TCP connection on 127.0.0.1 because Linux socketpair does not
provide the Windows IPv4 emulation. The schedule and byte framing are identical.
"""

import hashlib
import io
import json
import socket
import struct
import time
from concurrent.futures import ThreadPoolExecutor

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


def tcp():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        listener.settimeout(8)
        listener.listen(1)
        sender = socket.create_connection(listener.getsockname(), 8)
        try:
            receiver, peer = listener.accept()
            require(
                peer == sender.getsockname() and peer[0] == "127.0.0.1",
                "Loopback peer mismatch",
            )
        except Exception:
            sender.close()
            raise
    return sender, receiver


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
    a, b = tcp()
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


def verify(directory, selected):
    hashes = {p.name: sha(p.read_bytes()) for p in directory.iterdir()}
    require(hashes == selected, "Receiver output mismatch")
    return hashes

"""Two installed Linux endpoints. Everything sent over TCP is data or fixed feedback."""

import contextlib
import multiprocessing as mp
import os
import queue
import resource
import secrets
import socket
import threading
import time
import traceback
from pathlib import Path

from flow_plan import ROUTES, filename, require, sha
from flow_wire import (
    ACK,
    HEADER,
    Expected,
    IntegrityError,
    boundaries,
    make_frame,
    parse,
    same,
)

HOST = "127.0.0.1"
TIMEOUT = 90
clock = time.perf_counter_ns


def cpu_worker():
    return sorted(os.sched_getaffinity(0))


def pin(core):
    os.sched_setaffinity(0, {core})
    require(cpu_worker() == [core], "Affinity failed")


def cpu_children():
    r = resource.getrusage(resource.RUSAGE_CHILDREN)
    return round((r.ru_utime + r.ru_stime) * 1e9)


def cpu_stage():
    return time.thread_time_ns() + cpu_children()


def usage():
    return {
        "process_ns": time.process_time_ns(),
        "child_ns": cpu_children(),
        "max_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "max_child_rss_kib": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
    }


def elapsed(before):
    after = usage()
    for k in ("process_ns", "child_ns"):
        after[k] -= before[k]
    after["affinity"] = cpu_worker()
    return after


def snapshot(cpus):
    """Linux guest counters include both experiment and ambient guest activity."""
    keys = {f"cpu{i}" for i in cpus}
    counters = {}
    for line in Path("/proc/stat").read_text().splitlines():
        key, *ticks = line.split()
        if key in keys:
            counters[key] = list(map(int, ticks[:8]))
    require(set(counters) == keys, "No CPU activity counters")
    return {"ticks": counters, "load": list(os.getloadavg()), "clock_ns": clock()}


def load_codec():
    from rinexpress import archive

    require(
        archive.core.MODEL == 129 and archive.core.NATIVE_VERSION == 3, "Codec version"
    )
    archive.core.library()
    archive._load_classic(archive.CLASSIC)
    return archive


def connection(sock):
    sock.settimeout(TIMEOUT)
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    require(
        sock.getsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY) == 1,
        "Delayed TCP writes",
    )


def exact(sock, size):
    data = bytearray(size)
    view = memoryview(data)
    while view:
        n = sock.recv_into(view)
        if not n:
            raise ConnectionError("Unexpected EOF")
        view = view[n:]
    return bytes(data)


def guarded(func, errors):
    try:
        func()
    except Exception as exc:  # noqa: BLE001 - forward every thread failure to the coordinator
        errors.put(exc)


def wait(channel, errors):
    limit = clock() + TIMEOUT * 10**9
    while clock() < limit:
        if not errors.empty():
            raise errors.get_nowait()
        try:
            return channel.get(timeout=0.25)
        except queue.Empty:
            continue
    raise TimeoutError("Stage timeout")


def prepare(archive, path, index, identity, route):
    start, cpu = clock(), cpu_stage()
    source = path.read_bytes()
    identity.verify(source)
    read = clock()
    candidate = None
    body = source
    packed = False
    if route != "direct":
        blob = archive.encode(source, mode=129, gzip128=True)
        encoded = clock()
        same(archive.decode(blob) == source, "Failed complete sender round trip")
        verified = clock()
        kind = archive.inspect(blob)["recipe"]
        candidate = {
            "recipe": kind,
            "bytes": len(blob),
            "sha256": sha(blob),
            "encode_ns": encoded - read,
            "verify_ns": verified - encoded,
        }
        if len(blob) < len(source):
            body, packed = blob, True
    frame, detail = make_frame(index, identity, body, packed)
    end = clock()
    return frame, {
        "index": index,
        "id": identity.number,
        "source_sha256": identity.digest.hex(),
        "source_bytes": identity.size,
        "start_ns": start,
        "end_ns": end,
        "cpu_ns": cpu_stage() - cpu,
        "read_ns": read - start,
        "candidate": candidate,
        "packet": detail,
    }


def output_name(folder, i):
    return folder / f"received-{i:04d}.bin"


def handoff(codec, info, body, identity, path):
    info.verify(body)
    raw = codec.decode(body) if info.packed else body
    identity.verify(raw)
    decoded = clock()
    with path.open("xb") as f:
        same(f.write(raw) == len(raw), "Short disk write")
        f.flush()
        os.fsync(f.fileno())
    check = path.read_bytes()
    identity.verify(check)
    same(check == raw, "Disk readback disagrees")
    return decoded, sha(check)


def receive(sock, codec, identities, folder, before):
    packets = queue.Queue(maxsize=1)
    errors = queue.Queue()

    def reader():
        for i, identity in enumerate(identities):
            h = exact(sock, HEADER.size)
            info = parse(h, i, identity)
            data = exact(sock, info.length)
            packets.put((clock(), sha(h), info, data), timeout=TIMEOUT)

    reader_thread = threading.Thread(target=guarded, args=(reader, errors), daemon=True)
    reader_thread.start()
    proofs = []
    for i, identity in enumerate(identities):
        arrival, header_digest, info, data = wait(packets, errors)
        start, cpu = clock(), cpu_stage()
        decoded, digest = handoff(codec, info, data, identity, output_name(folder, i))
        ack = identity.acknowledgement()
        ready = clock()
        sock.sendall(ack)
        done = clock()
        if i + 1 == len(identities):
            work = elapsed(before)
        proofs.append(
            {
                "index": i,
                "id": identity.number,
                "arrived_ns": arrival,
                "start_ns": start,
                "decoded_ns": decoded,
                "ack_start_ns": ready,
                "ack_end_ns": done,
                "cpu_ns": cpu_stage() - cpu,
                "packed": info.packed,
                "header_sha256": header_digest,
                "body_sha256": info.digest.hex(),
                "body_bytes": info.length,
                "disk_sha256": digest,
                "ack_sha256": sha(ack),
            }
        )
    reader_thread.join(timeout=TIMEOUT)
    require(not reader_thread.is_alive(), "Read thread failed to finish")
    return proofs, done, work


def endpoint(pipe, core, address, nonce, identities, folder):
    try:
        pin(core)
        codec = load_codec()
        with socket.create_connection(address, timeout=TIMEOUT) as sock:
            connection(sock)
            sock.sendall(nonce)
            pipe.send({"ready": True, "affinity": cpu_worker()})
            if not pipe.poll(TIMEOUT) or pipe.recv() != "start":
                return
            t_start, cpu = clock(), usage()
            records, t_stop, work = receive(sock, codec, identities, folder, cpu)
            pipe.send(
                {
                    "ok": True,
                    "start_ns": t_start,
                    "end_ns": t_stop,
                    "cpu": work,
                    "records": records,
                }
            )
    except Exception as exc:  # noqa: BLE001 - preserve the original remote traceback
        with contextlib.suppress(BrokenPipeError, EOFError):
            pipe.send(
                {
                    "ok": False,
                    "problem": type(exc).__name__,
                    "detail": traceback.format_exc(),
                }
            )
    finally:
        pipe.close()


def wait_until(target):
    while (delay := target - clock()) > 0:
        time.sleep(delay / 1e9)


def paced(sock, frame, mbps, release):
    """A frame gets its feedback byte allowance in its final paced write."""
    start = clock()
    release()
    view = memoryview(frame)
    prev = 0
    late = []
    for last, deadline in boundaries(len(view), mbps):
        wait_until(start + deadline)
        sock.sendall(view[prev:last])
        late.append(clock() - start - deadline)
        prev = last
    return {
        "start_ns": start,
        "end_ns": start + deadline + late[-1],
        "deadline_ns": deadline,
        "completion_lag_ns": late,
    }


def transmit(sock, codec, identities, paths, route, mbps, pipe):
    requests = queue.Queue(maxsize=1)
    prepared = queue.Queue(maxsize=1)
    acknowledgements = queue.Queue()
    errors = queue.Queue()
    stop = threading.Event()
    count = len(identities)

    def producer():
        for i, identity in enumerate(identities):
            while not stop.is_set():
                try:
                    j = requests.get(timeout=0.25)
                except queue.Empty:
                    continue
                require(j == i, "Wrong preparation order")
                prepared.put(
                    prepare(codec, paths[i], i, identity, route), timeout=TIMEOUT
                )
                break
            else:
                return

    def feedback():
        for i, identity in enumerate(identities):
            ack = exact(sock, ACK.size)
            identity.verify_ack(ack)
            acknowledgements.put(
                {
                    "index": i,
                    "id": identity.number,
                    "ack_sha256": sha(ack),
                    "arrival_ns": clock(),
                }
            )

    threads = [
        threading.Thread(target=guarded, args=(f, errors), daemon=True)
        for f in (producer, feedback)
    ]
    for thread in threads:
        thread.start()
    messages = []
    replies = []

    def confirm():
        proof = wait(acknowledgements, errors)
        same(proof["index"] == len(replies), "Feedback order")
        replies.append(proof)

    try:
        before = usage()
        start = clock()
        pipe.send("start")
        requests.put(0, timeout=TIMEOUT)
        for i in range(count):
            if i - len(replies) == 2:
                confirm()
            frame, source = wait(prepared, errors)
            require(source["index"] == i, "Producer order")

            def advance(index=i):
                if index + 1 < count:
                    requests.put(index + 1, timeout=TIMEOUT)

            wire = paced(
                sock, frame, mbps, advance if route != "serial" else lambda: None
            )
            messages.append({"source": source, "wire": wire})
            if route == "serial":
                confirm()
                advance()
        while len(replies) < count:
            confirm()
        end = clock()
        work = elapsed(before)
    finally:
        stop.set()
    for thread in threads:
        thread.join(timeout=TIMEOUT)
        require(not thread.is_alive(), "Sender stage did not finish")
    return {
        "start_ns": start,
        "end_ns": end,
        "cpu": work,
        "messages": messages,
        "replies": replies,
    }


def read_reply(pipe):
    if not pipe.poll(TIMEOUT):
        raise TimeoutError("Receiver timeout")
    result = pipe.recv()
    if not result.get("ok", True):
        kind = (
            IntegrityError
            if result["problem"] in ("IntegrityError", "ArchiveError")
            else RuntimeError
        )
        raise kind(result["detail"])
    return result


def exchange(rows, cache, folder, offer, cores):
    """Use a fresh recipient with only identities and an empty write destination."""
    route = offer["route"]
    require(route in ROUTES, "Route")
    require(len(cores) == 2 and len(set(cores)) == 2, "Dedicated processors")
    require(cpu_worker() == [cores[0]], "Producer processor")
    sources = [cache / filename(r) for r in rows]
    identities = [Expected.from_row(r) for r in rows]
    nonce = secrets.token_bytes(32)
    codec = load_codec()
    ctx = mp.get_context("spawn")
    pipe, child = ctx.Pipe()
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind((HOST, 0))
        listener.settimeout(TIMEOUT)
        listener.listen(1)
        process = ctx.Process(
            target=endpoint,
            args=(child, cores[1], listener.getsockname(), nonce, identities, folder),
        )
        process.start()
        child.close()
        try:
            sock, peer = listener.accept()
            with sock:
                connection(sock)
                require(
                    peer[0] == HOST and exact(sock, len(nonce)) == nonce,
                    "Unexpected peer",
                )
                ready = read_reply(pipe)
                require(
                    ready == {"ready": True, "affinity": [cores[1]]},
                    "Recipient processor",
                )
                ambient = snapshot(cores)
                try:
                    sent = transmit(
                        sock, codec, identities, sources, route, offer["mbps"], pipe
                    )
                except Exception:
                    with contextlib.suppress(OSError):
                        sock.shutdown(socket.SHUT_RDWR)
                    if pipe.poll(2):
                        read_reply(pipe)
                    raise
                returned = read_reply(pipe)
                after = snapshot(cores)
        finally:
            pipe.close()
            process.join(timeout=TIMEOUT)
            if process.is_alive():
                process.terminate()
                process.join(timeout=5)
                raise TimeoutError("Isolated receiver did not exit")
    require(process.exitcode == 0, "Receiver exited with an error")
    # Path equality is separate from all socket and receiver assertions.
    matches = []
    for i, (path, identity) in enumerate(zip(sources, identities, strict=True)):
        source = path.read_bytes()
        restored = output_name(folder, i).read_bytes()
        identity.verify(source)
        same(source == restored, "Final independent comparison")
        matches.append(sha(restored))
    return {
        "case": offer,
        "sender": sent,
        "receiver": returned,
        "before": ambient,
        "after": after,
        "equality": matches,
    }

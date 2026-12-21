"""Use the original network and recipient checks with one different sender stage.

The dispatch transmitter has the same source as flow_endpoint.transmit. Its
prepare function accepts the frozen control or the new fully verified sender.
The connection constructor differs only in the per-batch sender selection.
"""

import contextlib
import multiprocessing as mp
import queue
import secrets
import socket
import threading

from dispatch_codec import CheckedPacker
from dispatch_plan import ROUTES
from dispatch_wire import boundaries
from flow_endpoint import (
    HOST,
    TIMEOUT,
    clock,
    connection,
    cpu_stage,
    cpu_worker,
    elapsed,
    endpoint,
    exact,
    guarded,
    load_codec,
    output_name,
    read_reply,
    snapshot,
    usage,
    wait,
    wait_until,
)
from flow_endpoint import prepare as original_prepare
from flow_plan import filename, require, sha
from flow_wire import ACK, Expected, make_frame, same


def prepare(codec, path, index, identity, route):
    if route in ("release", "direct"):
        return original_prepare(codec, path, index, identity, route)
    start, cpu = clock(), cpu_stage()
    source = path.read_bytes()
    identity.verify(source)
    read = clock()
    result = codec.pack(source)
    candidate = {
        "recipe": result.recipe,
        "bytes": len(result.archive),
        "sha256": sha(result.archive),
        "encode_ns": result.encoding_ns,
        "verify_ns": result.verification_ns,
        "writer": result.evidence,
    }
    frame, detail = make_frame(index, identity, result.body, result.packed)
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
    if route not in ("release", "direct"):
        codec = CheckedPacker(codec, route, gzip128=True)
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

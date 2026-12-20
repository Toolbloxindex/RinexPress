"""Measure paired legacy, opt-in and CRX-only routes. Linux only."""

import argparse
import gzip
import json
import multiprocessing as mp
import os
import resource
import signal
import sys
import tempfile
import time
import zlib
from pathlib import Path

import relay_package
from compare import check, codec, cpu, expire, timed, version
from crx_reference import TARGET
from fetch import ROOT, sha, write
from fixed_downloads import resource as location
from fixture import synthetic
from gzip128 import compose
from quarter_exchange import ROUTES, SCORES
from quarter_fetch import CACHE, OUT, audit
from west_compare import memory_mb
from window_epochs import check_source

OLD = ROOT / "build/legacy-receiver.zip"
PREVIOUS_SHA = "46526979610426f5e63c3f8ec1435f4137ffef2d813e243c1c03452e4bd3cdd6"
INPUT_SHA = "bbedd7a0fac894850cda8d53931b4ae43ef6b2b3b8e50c3f0d118cd3e04ee827"
ZIP_SHA = "abdaae91bd9ecc282bf592d8b57e2362d598a152998186de683fa42bcaf27514"


def pinned_inputs():
    data = (OUT / "inputs.json").read_bytes()
    check(sha(data) == INPUT_SHA, "Input manifest changed")
    rows = json.loads(data)
    audit(rows, json.loads((OUT / "acquisition.json").read_bytes()))
    return rows


def environment(mode):
    check(sys.platform == "linux" and sys.version_info[:2] == (3, 14), "Platform")
    record = version()
    record.update(mode=mode, zlib=zlib.ZLIB_RUNTIME_VERSION)
    historical = json.loads((ROOT / "studies/relay/host.json").read_bytes())
    old, new = historical["receiver"], relay_package.verified()
    check(old["sha256"] == sha(OLD.read_bytes()) == PREVIOUS_SHA, "Legacy identity")
    check(
        new["sha256"] == ZIP_SHA
        and new == json.loads((OUT / "receiver.json").read_bytes()),
        "Current identity",
    )
    check(
        {k for k in old["files"] if old["files"][k] != new["files"][k]}
        == {"archive.py", "__main__.py"},
        "Unexpected software changes",
    )
    record.update(legacy=old, receiver=new)
    files = [
        Path(__file__),
        TARGET / "crx2rnx",
        *(
            ROOT / "tools" / name
            for name in (
                "quarter_exchange.py",
                "quarter_select.py",
                "quarter_fetch.py",
                "fixed_downloads.py",
                "compare.py",
                "normalize.py",
                "window_epochs.py",
                "relay_package.py",
                "west_compare.py",
            )
        ),
    ]
    record["artifacts"] = {p.name: sha(p.read_bytes()) for p in files}
    check(
        record["artifacts"]["crx2rnx"] == historical["artifacts"]["crx2rnx"],
        "Converter changed",
    )
    record["study"] = {
        name: sha((OUT / name).read_bytes())
        for name in (
            "plan.json",
            "plan.lock.json",
            "selection.json",
            "acquisition.json",
            "inputs.json",
        )
    }
    record["fingerprint"] = sha(json.dumps(record, sort_keys=True).encode())
    return record


def separate_installs(folder, env):
    current = relay_package.BUNDLE
    modules = {}
    try:
        for which, path in (("legacy", OLD), ("receiver", current)):
            relay_package.BUNDLE = path
            for role in ("sender", "recipient"):
                name = which + "_" + role
                dest = folder / name
                dest.mkdir()
                modules[name] = relay_package.unpack(dest, env[which], name)
    finally:
        relay_package.BUNDLE = current
    return modules


def route(folder, source, expected, raw, name, modules):
    prefix = "legacy_" if name == "legacy" else "receiver_"
    sender = modules[prefix + "sender"]
    recipient = modules[prefix + "recipient"]
    written = folder / (name + ".rxp")
    restored = folder / (name + ".copy")

    def encode(data):
        if name == "delivery":
            return sender.encode(data, mode=129, gzip128=True)
        return sender.encode(data, mode=129)

    _, et = timed(lambda: codec(source, written, encode))
    _, vt = timed(
        lambda: check(
            sender.decode(written.read_bytes()) == source.read_bytes(),
            "Sender verification failed",
        )
    )
    _, dt = timed(lambda: codec(written, restored, recipient.decode))
    check(restored.read_bytes() == expected, "Receiver verification failed")
    blob = written.read_bytes()
    payload, extraction = timed(lambda: recipient.decode(blob, payload_only=True))
    check(payload == raw, "Payload verification failed")
    result = {
        "size": len(blob),
        "sha256": sha(blob),
        "recipe": recipient.inspect(blob)["recipe"],
        "encode": et,
        "verify": vt,
        "decode": dt,
        "extract": extraction,
        "verified": True,
        "payload_verified": True,
    }
    return result, blob


def evaluate(row, path, modules):
    data = path.read_bytes()
    check(
        sha(data) == row["source_sha256"] and len(data) == row["published_bytes"],
        "Changed source",
    )
    result = {
        key: row[key]
        for key in (
            "id",
            "site",
            "group",
            "slot",
            "exposure",
            "source_sha256",
            "crx_sha256",
            "published_bytes",
            "crx_bytes",
        )
    }
    with tempfile.TemporaryDirectory(prefix="quarter-local-") as workdir:
        folder = Path(workdir)
        src, plain = folder / "source.gz", folder / "source.crx"
        src.write_bytes(data)
        _, result["gunzip"] = timed(lambda: codec(src, plain, gzip.decompress))
        raw = plain.read_bytes()
        check(
            sha(raw) == row["crx_sha256"] and len(raw) == row["crx_bytes"],
            "Changed payload",
        )
        methods, blobs = {}, {}
        # Cycle all three routes before checking compatibility independently.
        offset = row["id"] % 3
        order = ROUTES[offset:] + ROUTES[:offset]
        result["order"] = list(order)
        for tag in order:
            source, expected = (plain, raw) if tag == "text" else (src, data)
            methods[tag], blobs[tag] = route(
                folder, source, expected, raw, tag, modules
            )
        result["methods"] = methods
        default, result["default_check"] = timed(
            lambda: modules["receiver_sender"].encode(data, mode=129)
        )
        check(default == blobs["legacy"], "Legacy default changed")
        if methods["delivery"]["recipe"] == "gzip-128k":
            check(
                methods["legacy"]["recipe"] == "stored", "Old active writer displaced"
            )
            try:
                modules["legacy_recipient"].decode(blobs["delivery"])
            except modules["legacy_recipient"].ArchiveError:
                result["older_receiver_rejects"] = True
            else:
                raise RuntimeError("Legacy decoder accepted recipe eight")
        else:
            check(blobs["legacy"] == blobs["delivery"], "Prior output changed")
        result["legacy_compatible"] = True
        result["clock"], result["clock_check"] = timed(lambda: check_source(row, src))
    return result


def worker(index, processor, queue, output, env, end, stop):
    os.environ["GOMAXPROCS"] = "1"
    os.sched_setaffinity(0, {processor})
    resource.setrlimit(resource.RLIMIT_AS, (2**31, 2**31))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    signal.signal(signal.SIGALRM, expire)
    with tempfile.TemporaryDirectory(prefix="quarter-packages-") as workdir:
        installed = separate_installs(Path(workdir), env)
        for row, source in queue:
            seq = row["id"]
            receipt = output / f"{seq:04d}.json"
            if receipt.exists():
                old = json.loads(receipt.read_bytes())
                check(
                    old["fingerprint"] == env["fingerprint"]
                    and old["source_sha256"] == row["source_sha256"],
                    "Checkpoint changed",
                )
                continue
            if stop.is_set():
                return
            check(time.time() < end, "Budget expired")
            available = memory_mb()
            check(available >= 1536, "Low memory, retain checkpoints")
            attempts = output / f"{seq:04d}.attempts"
            started, t, c = time.time(), time.monotonic(), cpu()
            with attempts.open("a", encoding="ascii") as f:
                print(started, processor, available, file=f)
            info = {
                "worker": index,
                "cpu": processor,
                "fingerprint": env["fingerprint"],
                "started": started,
                "attempt": len(attempts.read_bytes().splitlines()),
            }
            try:
                result = evaluate(row, source, installed)
            except Exception as exc:
                stop.set()
                write(
                    output / f"{seq:04d}.failure.json",
                    {
                        **info,
                        "id": seq,
                        "site": row["site"],
                        "error": type(exc).__name__,
                        "reason": str(exc)
                        if type(exc) is RuntimeError
                        else "diagnose locally",
                        "wall_s": time.monotonic() - t,
                        "cpu_s": cpu() - c,
                    },
                )
                raise
            result.update(
                **info, total_wall_s=time.monotonic() - t, total_cpu_s=cpu() - c
            )
            write(receipt, result)
            if seq % 16 < 2:
                print(f"{seq:04d} complete {result['total_wall_s']:.2f} s", flush=True)


def launch(queue, jobs, output, mode, start):
    check(1 <= jobs <= 2 and len(queue) >= jobs, "Worker count")
    env = json.loads(json.dumps(environment(mode)))
    output.mkdir(exist_ok=True, parents=True)
    check(not list(output.glob("*.failure.json")), "Terminal failure recorded")
    for filename, obj in (
        ("host", env),
        ("budget", {"start": start, "hours": 3, "jobs": jobs}),
    ):
        target = output / (filename + ".json")
        if not target.exists():
            write(target, obj)
        old = json.loads(target.read_bytes())
        if filename == "host":
            check(old == env, "Implementation changed")
        else:
            check(old["hours"] == 3 and old["jobs"] == jobs, "Ceiling changed")
            end = old["start"] + 10800
    ids = sorted(os.sched_getaffinity(0))[::2]
    check(len(ids) >= jobs, "Available CPUs")
    stop = mp.Event()
    pool = [
        mp.Process(
            target=worker, args=(j, ids[j], queue[j::jobs], output, env, end, stop)
        )
        for j in range(jobs)
    ]
    for job in pool:
        job.start()
    for job in pool:
        job.join()
    check(all(job.exitcode == 0 for job in pool), "Retain every checkpoint and failure")
    check(
        all((output / f"{row['id']:04d}.json").exists() for row, _ in queue),
        "Missing receipts",
    )
    check(time.time() <= end, "Over budget")
    print(f"{len(queue)} receipts, invocation {time.time() - start:.3f} s")


def smoke(start):
    with tempfile.TemporaryDirectory(prefix="quarter-smoke-") as workdir:
        folder = Path(workdir)
        queue = []
        raw = synthetic(700, 10).replace(b"     3.0", b"3.0     ", 1)
        for i, data in enumerate(
            (
                compose(b"\x1f\x8b\x08\x00\x01\x02\x03\x04\x00\x03", raw),
                gzip.compress(raw, compresslevel=6, mtime=123),
                gzip.compress(raw, compresslevel=0, mtime=123),
            )
        ):
            path = folder / f"{i}.crx.gz"
            path.write_bytes(data)
            row = {
                "id": i,
                "site": "TEST",
                "group": "2026004",
                "slot": "0000",
                "exposure": "synthetic",
                "published_bytes": len(data),
                "crx_bytes": len(raw),
                "source_sha256": sha(data),
                "crx_sha256": sha(raw),
            }
            queue.append((row, path))
        launch(queue, 1, folder, "synthetic", start)
        for i, tag in enumerate(("gzip-128k", "gzip-zlib", "stored")):
            r = json.loads((folder / f"{i:04d}.json").read_bytes())
            check(r["methods"]["delivery"]["recipe"] == tag, "Wrong integration")
            check(r["clock"].get("issue") == "outside_slot", "Epoch control")


if __name__ == "__main__":
    start = time.time()
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--jobs", type=int, choices=(1, 2), default=2)
    p.add_argument("--smoke", action="store_true")
    args = p.parse_args()
    if args.smoke:
        smoke(start)
    else:
        queue = [(r, location(CACHE, r)) for r in pinned_inputs() if "problem" not in r]
        launch(queue, args.jobs, SCORES, "quarter", start)

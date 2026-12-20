"""Verify second-copy scenarios on Linux, excluding the separate loopback files."""

import argparse
import gzip
import json
import multiprocessing as mp
import os
import resource
import shutil
import signal
import sys
import tempfile
import time
from pathlib import Path

from compare import (
    COMMANDS,
    REFERENCES,
    archive,
    check,
    core,
    cpu,
    expire,
    implementation,
    timed,
    version,
)
from compare_headers import BIN
from crx_reference import TARGET
from fetch import ROOT, sha, write
from fixture import synthetic
from relay_bench import evaluate
from relay_fetch import audit, study
from relay_package import unpack, verified
from relay_select import OUT
from west_compare import memory_mb

WRITERS = ("HELPER", "HELPER27", "CLASSIC", "PARALLEL", "KP20")
DEST = ROOT / "cache/scores-relay"


def environment(mode):
    check(
        sys.platform == "linux" and core.MODEL == 129 and core.NATIVE_VERSION == 4,
        "Wrong code or platform",
    )
    env = version()
    env["mode"] = mode
    files = [
        Path(__file__),
        TARGET / "crx2rnx",
        *(getattr(archive, k) for k in WRITERS),
        *(
            ROOT / "tools" / n
            for n in (
                "normalize.py",
                "fetch.py",
                "relay_package.py",
                "relay_bench.py",
                "relay_select.py",
                "relay_fetch.py",
                "compare_headers.py",
            )
        ),
    ]
    env["artifacts"] = implementation() | {f.name: sha(f.read_bytes()) for f in files}
    env["artifacts"].update(
        {"corrected_" + k: sha((BIN / k).read_bytes()) for k in COMMANDS}
    )
    env["receiver"] = verified()
    env["study"] = {
        name: sha((OUT / name).read_bytes())
        for name in ("plan.json", "inventory.json", "selection.json", "inputs.json")
    }
    env["fingerprint"] = sha(json.dumps(env, sort_keys=True).encode())
    return env


def speed_test(package):
    samples = []
    for i in range(3):
        with tempfile.TemporaryDirectory(prefix="receiver-setup-") as tmp:
            _, record = timed(
                lambda location=tmp, index=i: unpack(
                    Path(location), package, "trial_receiver_" + str(index)
                )
            )
            samples.append(record)
    return samples


def prepare(bins, receipt):
    for loader, folder in (("standard", REFERENCES), ("corrected", BIN)):
        target = bins / loader
        target.mkdir()
        for k in COMMANDS:
            shutil.copy2(folder / k, target / k)
    shutil.copy2(TARGET / "crx2rnx", bins / "crx2rnx")
    for key in WRITERS:
        file = getattr(archive, key)
        shutil.copy2(file, bins / file.name)
        setattr(archive, key, bins / file.name)
    core.library()
    return unpack(bins, receipt, "client_package")


def worker(index, processor, queue, output, env, end, stop):
    os.environ["GOMAXPROCS"] = "1"
    os.sched_setaffinity(0, {processor})
    resource.setrlimit(resource.RLIMIT_AS, (2**31, 2**31))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    signal.signal(signal.SIGALRM, expire)
    with tempfile.TemporaryDirectory(prefix="relay-binaries-") as workdir:
        bins = Path(workdir)
        receiver = prepare(bins, env["receiver"])
        for row, source in queue:
            check(row["role"] == "main", "Separate file included")
            seq = row["id"]
            receipt = output / f"{seq:03d}.json"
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
            check(time.time() < end, "Panel budget expired")
            available = memory_mb()
            check(available >= 1536, "Insufficient memory. Resume current checkpoints.")
            attempts = output / f"{seq:03d}.attempts"
            started = time.time()
            with attempts.open("a", encoding="ascii") as f:
                print(started, processor, available, file=f)
            t, c = time.monotonic(), cpu()
            info = {
                "index": seq,
                "id": seq,
                "worker": index,
                "cpu": processor,
                "site": row["site"],
                "fingerprint": env["fingerprint"],
                "source_sha256": row["source_sha256"],
                "started": started,
                "attempt": len(attempts.read_bytes().splitlines()),
            }
            try:
                result = evaluate(row, source, bins, receiver)
            except Exception as e:
                stop.set()
                write(
                    output / f"{seq:03d}.failure.json",
                    {
                        **info,
                        "error": type(e).__name__,
                        "elapsed": time.monotonic() - t,
                        "cpu_s": cpu() - c,
                        "mismatch": str(e)
                        in (
                            "Sender verification failed",
                            "Receiver verification failed",
                            "CRX extraction mismatch",
                        ),
                    },
                )
                raise
            result.update(
                **info, total_wall_s=time.monotonic() - t, total_cpu_s=cpu() - c
            )
            write(receipt, result)
            if seq % 16 < 2:
                print(f"{seq:03d} complete {result['total_wall_s']:.2f} s", flush=True)


def launch(queue, jobs, output, mode):
    check(1 <= jobs <= 2 and len(queue) >= jobs, "Worker budget")
    env = environment(mode)
    output.mkdir(exist_ok=True, parents=True)
    check(not list(output.glob("*.failure.json")), "Terminal failure already recorded")
    host = output / "host.json"
    if host.exists():
        check(json.loads(host.read_bytes()) == env, "Implementation changed")
    else:
        write(host, env)
    budget = output / "budget.json"
    if not budget.exists():
        write(budget, {"start": time.time(), "hours": 3, "jobs": jobs})
    schedule = json.loads(budget.read_bytes())
    check(
        schedule["hours"] == 3 and schedule["jobs"] == jobs, "Resource settings changed"
    )
    end = schedule["start"] + 10800
    ids = sorted(os.sched_getaffinity(0))[::2]
    check(len(ids) >= jobs, "Insufficient CPU")
    begin = time.monotonic()
    signal.signal(signal.SIGALRM, expire)
    setup = output / "setup.json"
    if not setup.exists():
        previous = os.sched_getaffinity(0)
        os.sched_setaffinity(0, {ids[0]})
        try:
            timings = speed_test(env["receiver"])
        finally:
            os.sched_setaffinity(0, previous)
        write(
            setup,
            {"fingerprint": env["fingerprint"], "samples": timings, "cpu": ids[0]},
        )
    check(
        json.loads(setup.read_bytes())["fingerprint"] == env["fingerprint"],
        "Setup changed",
    )
    stop = mp.Event()
    pool = [
        mp.Process(
            target=worker, args=(j, ids[j], queue[j::jobs], output, env, end, stop)
        )
        for j in range(jobs)
    ]
    for p in pool:
        p.start()
    for p in pool:
        p.join()
    check(
        all(p.exitcode == 0 for p in pool),
        "Interrupted. Retain every checkpoint and failure.",
    )
    check(
        all((output / f"{row['id']:03d}.json").exists() for row, _ in queue),
        "Incomplete receipts",
    )
    check(time.time() <= end, "Panel exceeded registered ceiling")
    print(f"{len(queue)} receipts, invocation {time.monotonic() - begin:.3f} s")


def smoke():
    from relay_analysis import detail, receiver_info

    with tempfile.TemporaryDirectory(prefix="relay-smoke-") as loc:
        out = Path(loc)
        queue = []
        for i in range(2):
            raw = synthetic(epochs=70, satellites=4, seed=11 + i).replace(
                b"     3.0", b"3.0     ", 1
            )
            blob = gzip.compress(raw, compresslevel=6, mtime=0)
            source = out / f"{i}.crx.gz"
            source.write_bytes(blob)
            row = {
                "id": i,
                "site": "TEST",
                "role": "main",
                "group": "synthetic",
                "slot": f"{i:02d}00",
                "station": "TEST00ZZZ",
                "receiver": "ARTIFICIAL",
                "published_bytes": len(blob),
                "crx_bytes": len(raw),
                "source_sha256": sha(blob),
                "crx_sha256": sha(raw),
            }
            queue.append((row, source))
        launch(queue, 1, out, "relay-smoke")
        receiver_info(
            json.loads((out / "host.json").read_bytes()),
            json.loads((out / "setup.json").read_bytes()),
        )
        for i in range(2):
            rec = json.loads((out / f"{i:03d}.json").read_bytes())
            detail(queue[i][0], rec)
            scores = rec["methods"]
            check(
                len(scores) == 6 and all(v["verified"] for v in scores.values()),
                "Synthetic pairing failed",
            )
        print(
            "Verified both artificial archives including the packaged receiver and SRNX comparison."
        )


def main(args):
    if args.smoke:
        return smoke()
    rows = json.loads((OUT / "inputs.json").read_bytes())
    audit(rows)
    loader = study()
    queue = [
        (r, loader.path(r)) for r in rows if r["role"] == "main" and "problem" not in r
    ]
    check(len(queue) == 512, "Incomplete main panel")
    launch(queue, args.jobs, DEST, "relay")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--jobs", type=int, default=2)
    p.add_argument("--smoke", action="store_true")
    main(p.parse_args())

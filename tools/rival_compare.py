"""Two-worker Linux runner for the fixed rival panel, reusable on new orders."""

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
    brotli_lib,
    check,
    core,
    cpu,
    expire,
    implementation,
    version,
)
from compare_headers import BIN
from crx_reference import TARGET
from fetch import ROOT, sha, write
from fixture import synthetic
from rival_bench import evaluate, ppmd
from rival_build import EXTRA, VENDOR
from rival_select import OUT, manifests, select
from west_compare import memory_mb

WRITERS = ("HELPER", "HELPER27", "CLASSIC", "PARALLEL", "KP20")


def environment(name, additions):
    check(
        sys.platform == "linux" and core.MODEL == 129 and core.NATIVE_VERSION == 4,
        "Wrong code or platform",
    )
    env = version()
    env["mode"] = name
    files = [
        Path(__file__),
        TARGET / "crx2rnx",
        *(getattr(archive, k) for k in WRITERS),
        *(
            ROOT / "tools" / n
            for n in (
                "normalize.py",
                "fetch.py",
                "rival_build.py",
                "rival_bench.py",
                "rival_select.py",
                "rival_spec.py",
                "compare_headers.py",
            )
        ),
    ]
    env["artifacts"] = implementation() | {f.name: sha(f.read_bytes()) for f in files}
    builds = json.loads((EXTRA / "build.json").read_bytes())
    for fname, digest in builds["loader"]["binaries"].items():
        check(sha((BIN / fname).read_bytes()) == digest, "Corrected build changed")
    for folder, digest in builds["extended_binaries"].items():
        check(
            sha((EXTRA / folder / "rnx2srnx").read_bytes()) == digest,
            "Modified build changed",
        )
    for fname, digest in builds["ppmd"]["files"].items():
        check(sha((VENDOR / fname).read_bytes()) == digest, "PPMd build changed")
    env["builds"] = builds
    env["study"] = additions
    env["fingerprint"] = sha(json.dumps(env, sort_keys=True).encode())
    return env


def prepare(bins):
    for loader, folder in (("standard", REFERENCES), ("corrected", BIN)):
        target = bins / loader
        (target / "all").mkdir(parents=True)
        for k in COMMANDS:
            shutil.copy2(folder / k, target / k)
            other = (EXTRA / loader) if k == "rnx2srnx" else folder
            shutil.copy2(other / k, target / "all" / k)
    shutil.copy2(TARGET / "crx2rnx", bins / "crx2rnx")
    for key in WRITERS:
        file = getattr(archive, key)
        shutil.copy2(file, bins / file.name)
        setattr(archive, key, bins / file.name)
    core.library()
    brotli_lib()
    ppmd()


def worker(index, processor, queue, output, fingerprint, end, stop, legacy_fn):
    os.environ["GOMAXPROCS"] = "1"
    os.sched_setaffinity(0, {processor})
    resource.setrlimit(resource.RLIMIT_AS, (2**31, 2**31))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    signal.signal(signal.SIGALRM, expire)
    with tempfile.TemporaryDirectory(prefix="rival-bin-") as workdir:
        bins = Path(workdir)
        prepare(bins)
        legacy = legacy_fn() if legacy_fn else None
        for seq, row, source, deep in queue:
            receipt = output / f"{seq:03d}.json"
            if receipt.exists():
                old = json.loads(receipt.read_bytes())
                check(
                    old["fingerprint"] == fingerprint
                    and old["input_sha256"] == row["source_sha256"]
                    and old["deep"] == deep,
                    "Checkpoint mismatch",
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
                "id": row["id"],
                "worker": index,
                "cpu": processor,
                "site": row["site"],
                "fingerprint": fingerprint,
                "input_sha256": row["source_sha256"],
                "started": started,
                "attempt": len(attempts.read_bytes().splitlines()),
            }
            try:
                result = evaluate(row, source, bins, deep=deep, legacy=legacy)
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
                            "Legacy mode changed",
                            "Candidate text extraction mismatch",
                            "Byte mismatch",
                        ),
                    },
                )
                raise
            result.update(
                **info, total_wall_s=time.monotonic() - t, total_cpu_s=cpu() - c
            )
            write(receipt, result)
            print(f"{seq:03d} complete {result['total_wall_s']:.1f} s", flush=True)


def launch(name, queue, jobs, hours, study, *, legacy=None, output=None):
    check(1 <= jobs <= 2 and len(queue) >= jobs, "Worker budget")
    env = environment(name, study)
    output = output or ROOT / "cache" / ("scores-" + name)
    output.mkdir(exist_ok=True, parents=True)
    check(not list(output.glob("*.failure.json")), "Terminal failure already recorded")
    host = output / "host.json"
    if host.exists():
        check(json.loads(host.read_bytes()) == env, "Implementation changed")
    else:
        write(host, env)
    budget = output / "budget.json"
    if not budget.exists():
        write(budget, {"start": time.time(), "hours": hours, "jobs": jobs})
    schedule = json.loads(budget.read_bytes())
    check(
        schedule["hours"] == hours and schedule["jobs"] == jobs,
        "Resource settings changed",
    )
    end = schedule["start"] + 3600 * hours
    ids = sorted(os.sched_getaffinity(0))[::2]
    check(len(ids) >= jobs, "Insufficient CPU")
    begin = time.monotonic()
    stop = mp.Event()
    pool = [
        mp.Process(
            target=worker,
            args=(
                j,
                ids[j],
                queue[j::jobs],
                output,
                env["fingerprint"],
                end,
                stop,
                legacy,
            ),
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
        all((output / f"{item[0]:03d}.json").exists() for item in queue),
        "Incomplete receipts",
    )
    check(time.time() <= end, "Panel exceeded registered ceiling")
    print(f"{len(queue)} receipts, invocation {time.monotonic() - begin:.3f} s")


def smoke(legacy=None):
    with tempfile.TemporaryDirectory(prefix="rival-smoke-") as loc:
        out = Path(loc)
        source = out / "synthetic.crx.gz"
        # The earlier in-house fixture right-aligns the version. Upstream
        # requires the CRINEX declaration at the start of the first column.
        raw = synthetic(epochs=70, satellites=4).replace(b"     3.0", b"3.0     ", 1)
        blob = gzip.compress(raw, compresslevel=6, mtime=0)
        source.write_bytes(blob)
        row = {
            "id": 0,
            "site": "TEST",
            "source_sha256": sha(blob),
            "crx_sha256": sha(raw),
        }
        launch(
            "rival-smoke", [(0, row, source, True)], 1, 1, {}, legacy=legacy, output=out
        )
        record = json.loads((out / "000.json").read_bytes())
        if not record["paired"]:
            print(
                "Synthetic failures",
                record.get("reference_attempts"),
                record.get("conversion_failure"),
                {
                    key: value
                    for key, value in record["methods"].items()
                    if not value["verified"]
                },
            )
        check(record["paired"], "Synthetic reference pairing failed")
        print("Verified", len(record["methods"]), "synthetic paths")


def main(args):
    if args.smoke:
        return smoke()
    rows = manifests()
    panel = select()
    check(
        panel == json.loads((OUT / "selection.json").read_bytes()), "Selection changed"
    )
    places = {"west": args.west, "history": args.history}
    queue = []
    for r in panel:
        inp = rows[r["study"]][r["id"]]
        source = places[r["study"]] / inp["url"].rsplit("/", 1)[1]
        queue.append((r["index"], inp, source, r["deep"]))
    pins = {
        "selection": sha((OUT / "selection.json").read_bytes()),
        "plan": sha((OUT / "plan.json").read_bytes()),
    }
    launch("rivals", queue, args.jobs, 7, pins)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--west", type=Path, default=ROOT / "cache/west")
    p.add_argument("--history", type=Path, default=ROOT / "cache/history")
    p.add_argument("--jobs", type=int, default=2)
    p.add_argument("--smoke", action="store_true")
    main(p.parse_args())

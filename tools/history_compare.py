"""Historical v0.5. Reuse the European comparison with two additional writers."""

from __future__ import annotations

import argparse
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
    sha,
    version,
)
from crx_reference import TARGET
from fetch import ROOT, write
from history_fetch import study
from history_select import OUT
from west_compare import evaluate, memory_mb

ALTERNATIVE = ROOT / "build/edge-reference"


def runner(index, processor, queue, output, fingerprint, floor):
    os.environ["GOMAXPROCS"] = "1"
    os.sched_setaffinity(0, {processor})
    resource.setrlimit(resource.RLIMIT_AS, (2**31, 2**31))
    signal.signal(signal.SIGALRM, expire)
    with tempfile.TemporaryDirectory(prefix="replicate-bin-") as temp:
        bins = Path(temp)
        (bins / "corrected").mkdir()
        for name in COMMANDS:
            shutil.copy2(REFERENCES / name, bins / name)
            shutil.copy2(ALTERNATIVE / name, bins / "corrected" / name)
        shutil.copy2(TARGET / "crx2rnx", bins / "crx2rnx")
        for key in ["HELPER", "HELPER27", "CLASSIC", "PARALLEL", "KP20"]:
            src = getattr(archive, key)
            dest = bins / src.name
            shutil.copy2(src, dest)
            setattr(archive, key, dest)
        core.library()
        brotli_lib()
        for row, source in queue:
            file = output / f"{row['id']:03d}.json"
            if file.exists():
                existing = json.loads(file.read_bytes())
                check(
                    existing["fingerprint"] == fingerprint
                    and existing["input_sha256"] == row["source_sha256"],
                    "Checkpoint mismatch. Use a new results directory.",
                )
                continue
            avail = memory_mb()
            if avail < floor:
                raise RuntimeError(f"Checkpointed. Only {avail} MiB available.")
            attempt = output / f"{row['id']:03d}.attempts"
            with attempt.open("a", encoding="ascii") as f:
                print(int(time.time()), processor, avail, file=f)
            t0, c0 = time.monotonic(), cpu()
            answer = evaluate(row, source, bins)
            answer.update(
                worker=index,
                cpu=processor,
                fingerprint=fingerprint,
                attempt=len(attempt.read_bytes().splitlines()),
                total_wall_s=time.monotonic() - t0,
                total_cpu_s=cpu() - c0,
            )
            write(file, answer)
            print(
                f"{row['id']:03d} complete {answer['total_wall_s']:.1f} s", flush=True
            )


def fingerprint_data(mode):
    env = version()
    files = [
        Path(__file__),
        ROOT / "tools/normalize.py",
        ROOT / "tools/history_fetch.py",
        ROOT / "tools/history_select.py",
        ROOT / "tools/west_compare.py",
        ROOT / "tools/build_writers.py",
        ROOT / "tools/writers/main.go",
        ROOT / "tools/writers/go.mod",
        ROOT / "tools/writers/go.sum",
        ROOT / "tools/writers/writers20.mod",
        ROOT / "tools/writers/writers20.sum",
        archive.PARALLEL,
        archive.KP20,
        ROOT / "tools/west_select.py",
        ROOT / "tools/build_compat.py",
        ROOT / "tools/classic_blocks.h",
        ROOT / "tools/compat_writer.c",
        archive.CLASSIC,
        ROOT / "tools/fetch.py",
        ROOT / "tools/regzip.go",
        archive.HELPER27,
        TARGET / "crx2rnx",
    ]
    env["artifacts"] = implementation() | {f.name: sha(f.read_bytes()) for f in files}
    env["artifacts"].update(
        {"corrected_" + k: sha((ALTERNATIVE / k).read_bytes()) for k in COMMANDS}
    )
    env["mode"] = mode
    env["model"] = core.MODEL
    check(core.MODEL == 129, "Run the v0.5 research build")
    env["fingerprint"] = sha(json.dumps(env, sort_keys=True).encode())
    return env


def run(args):
    check(sys.platform == "linux", "Use Linux x86-64 on this configuration")
    if args.smoke:
        old = json.loads((ROOT / "studies/replication/inputs.json").read_bytes())
        picks = ("VILL", "SPT0", "QUIN")
        inputs = [
            (r, args.smoke / r["url"].split("/")[-1]) for r in old if r["site"] in picks
        ]
        check(len(inputs) == len(set(picks)), "Missing smoke-test files")
        mode = "history-smoke"
    else:
        loader = study()
        selected = loader.load_list()
        records = json.loads((OUT / "inputs.json").read_bytes())
        check(
            [{k: r[k] for k in selected[0]} for r in records] == selected,
            "Unexpected station list",
        )
        inputs = [(r, loader.path(r)) for r in records if "problem" not in r]
        mode = "history"
    env = fingerprint_data(mode)
    output = args.results or ROOT / "cache" / ("scores-" + mode)
    output.mkdir(exist_ok=True, parents=True)
    jobs = min(args.jobs, len(inputs))
    available = sorted(os.sched_getaffinity(0))
    check(1 <= jobs <= min(4, len(available)), "Invalid jobs")
    processors = available[::2][:jobs]
    if len(processors) < jobs:
        processors = available[:jobs]
    host = output / "host.json"
    if host.exists():
        check(json.loads(host.read_bytes()) == env, "Different host or implementation")
    else:
        write(host, env)
    begin = time.monotonic()
    workers = [
        mp.Process(
            target=runner,
            args=(
                j,
                processors[j],
                inputs[j::jobs],
                output,
                env["fingerprint"],
                args.min_free_mib,
            ),
        )
        for j in range(jobs)
    ]
    for p in workers:
        p.start()
    for p in workers:
        p.join()
    check(
        all(p.exitcode == 0 for p in workers), "Interrupted. Resume from checkpoints."
    )
    print(
        f"{len(inputs)} records available, invocation {time.monotonic() - begin:.2f} s"
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--jobs", type=int, default=1)
    p.add_argument("--results", type=Path)
    p.add_argument(
        "--smoke", type=Path, help="directory with the earlier replication data"
    )
    p.add_argument("--min-free-mib", type=int, default=1536)
    run(p.parse_args())

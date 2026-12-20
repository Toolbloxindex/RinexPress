"""Pinned, single-core-per-file comparison. CPU seconds include subprocess children."""

from __future__ import annotations

import argparse
import ctypes as ct
import functools
import gzip
import json
import lzma
import multiprocessing as mp
import os
import platform
import resource
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from fetch import OUT, ROOT, load_list, path, sha, write

sys.path.insert(0, str(ROOT / "src"))
from rinexpress import archive, core

REFERENCES = ROOT / "build/reference"
COMMANDS = ("rnx2srnx", "srnx2rnx", "rnxcmp")
SCAN = ["--order-search=scan", "--order-margin=off", "--pred-margin=off"]
BASELINE = ("gzip9", "xz6", "zstd9", "zstd19", "brotli9")
SECONDARY = ("xz6", "zstd9", "zstd19", "brotli9")
ABLATE = {"no_common": 126, "no_linear": 95, "no_layout": 119, "basic": 0}
BUDGET_SECONDS = 120


def check(ok, msg):
    if not ok:
        raise RuntimeError(msg)


def cpu():
    c = resource.getrusage(resource.RUSAGE_CHILDREN)
    return time.process_time() + c.ru_utime + c.ru_stime


def expire(sig, frame):
    raise TimeoutError("Method exceeded its time budget")


def timed(fn):
    before = cpu()
    signal.alarm(BUDGET_SECONDS)
    start = time.perf_counter()
    try:
        out = fn()
    finally:
        signal.alarm(0)
    seconds = time.perf_counter() - start
    return out, {"wall_s": seconds, "cpu_s": cpu() - before}


@functools.cache
def brotli_lib():
    enc = ct.CDLL("libbrotlienc.so.1")
    dec = ct.CDLL("libbrotlidec.so.1")
    n = ct.c_size_t
    p = ct.c_void_p
    i = ct.c_int
    enc.BrotliEncoderMaxCompressedSize.argtypes = [n]
    enc.BrotliEncoderMaxCompressedSize.restype = n
    enc.BrotliEncoderCompress.argtypes = [i, i, i, n, p, ct.POINTER(n), p]
    enc.BrotliEncoderCompress.restype = i
    dec.BrotliDecoderDecompress.argtypes = [n, p, ct.POINTER(n), p]
    dec.BrotliDecoderDecompress.restype = i
    return enc, dec


def brotli(data, n=None):
    e, d = brotli_lib()
    size = ct.c_size_t(
        n if n is not None else e.BrotliEncoderMaxCompressedSize(len(data))
    )
    dst = ct.create_string_buffer(size.value)
    if n is None:
        ok = e.BrotliEncoderCompress(9, 22, 0, len(data), data, ct.byref(size), dst)
    else:
        ok = d.BrotliDecoderDecompress(len(data), data, ct.byref(size), dst)
    check(ok == 1, "Brotli error")
    return dst[: size.value]


def zstd(data, level=0):
    if core._stdlib:
        return (
            core.zs.compress(data, level=level) if level else core.zs.decompress(data)
        )
    if level:
        return core.zs.ZstdCompressor(level=level).compress(data)
    return core.zs.ZstdDecompressor().decompress(data)


def generic(name):
    if name == "gzip9":
        return lambda b: gzip.compress(
            b, compresslevel=9, mtime=0
        ), lambda b, n: gzip.decompress(b)
    if name == "xz6":
        return lambda b: lzma.compress(b, preset=6), lambda b, n: lzma.decompress(b)
    if name.startswith("zstd"):
        return lambda b: zstd(b, int(name[4:])), lambda b, n: zstd(b)
    if name == "brotli9":
        return brotli, brotli
    raise ValueError(name)


def codec(src, dst, fn):
    dst.write_bytes(fn(src.read_bytes()))


def measure(src, raw, d, encode, decode):
    out = d / "coded"
    rest = d / "copy"
    _, et = timed(lambda: codec(src, out, encode))
    _, dt = timed(lambda: codec(out, rest, lambda b: decode(b, len(raw))))
    check(rest.read_bytes() == raw, "Byte mismatch")
    return {"size": out.stat().st_size, "encode": et, "decode": dt, "verified": True}


def runbin(folder, command, *args):
    p = subprocess.run(
        [str(folder / command), *map(str, args)],
        capture_output=True,
        timeout=119,
        check=False,
    )
    # Keep warning counts and status. Never record header contacts, local filenames or paths.
    return {
        "status": p.returncode,
        "warnings": p.stderr.count(b"Warning:"),
        "stdout_bytes": len(p.stdout),
        "stderr_bytes": len(p.stderr),
    }


def specialist(bins, d, src, variant):
    dest = d / (variant + ".srnx")
    restored = d / (variant + ".rnx")
    opts = SCAN if variant == "scan" else []
    c, e = timed(lambda: runbin(bins, "rnx2srnx", *opts, src, dest))
    info = {"encode": e, "encoder": c, "verified": False}
    if c["status"] != 0 or not dest.exists():
        return info, None
    dec, de = timed(lambda: runbin(bins, "srnx2rnx", dest, restored))
    comp = runbin(bins, "rnxcmp", src, dest)
    back = (
        runbin(bins, "rnxcmp", src, restored) if dec["status"] == 0 else {"status": -1}
    )
    ok = all(r["status"] == 0 for r in (dec, comp, back))
    info.update(
        size=dest.stat().st_size,
        decode=de,
        decoder=dec,
        compare=comp,
        compare_restored=back,
        verified=ok,
    )
    return info, dest if ok else None


def evaluate(row, inputfile, bins, ablate=True, all_comparators=True):
    z = inputfile.read_bytes()
    check(sha(z) == row["source_sha256"], "Source changed")
    raw = gzip.decompress(z)
    check(sha(raw) == row["crx_sha256"], "CRX changed")
    result = {
        "id": row["id"],
        "site": row["site"],
        "input_sha256": row["source_sha256"],
        "methods": {},
    }
    methods = result["methods"]
    with tempfile.TemporaryDirectory(prefix="rxp-record-") as tmp:
        d = Path(tmp)
        src = d / "input.crx"
        source = d / "delivered.crx.gz"
        src.write_bytes(raw)
        source.write_bytes(z)

        def candidate(key, mode=127, delivery=False):
            results = measure(
                source if delivery else src,
                z if delivery else raw,
                d,
                lambda b: archive.encode(b, mode=mode),
                lambda b, n: archive.decode(b),
            )
            data = (d / "coded").read_bytes()
            r = archive.inspect(data)
            results["recipe"] = r["recipe"]
            results["rxp_sha256"] = sha(data)
            if delivery:
                check(
                    archive.decode(data, payload_only=True) == raw,
                    "Gzip payload mismatch",
                )
            methods[key] = results

        def direct():
            methods["srnx"], _ = specialist(bins, d, src, "default")
            methods["scan"], scan = specialist(bins, d, src, "scan")
            if scan is not None and all_comparators:
                data = scan.read_bytes()
                for name in SECONDARY:
                    methods["scan_" + name] = measure(scan, data, d, *generic(name))

        def primary():
            candidate("rxp")
            candidate("delivery", delivery=True)

        for block in (primary, direct) if row["id"] % 2 == 0 else (direct, primary):
            block()
        if all_comparators:
            for name in BASELINE:
                methods[name] = measure(src, raw, d, *generic(name))
        if ablate:
            for label, mode in ABLATE.items():
                candidate(label, mode)
    result["paired"] = bool(methods["srnx"]["verified"] and methods["scan"]["verified"])
    return result


def version():
    return {
        "python": platform.python_version(),
        "machine": platform.machine(),
        "platform": platform.system(),
        "kernel": platform.release().split("-")[0],
        "zstd": core.zs.zstd_version
        if core._stdlib
        else ".".join(map(str, core.zs.ZSTD_VERSION)),
        "compiler": subprocess.check_output(
            ["cc", "-dumpfullversion"], text=True
        ).strip(),
        "hashing": "SHA-256",
        "cpu": next(
            (
                x.split(":", 1)[1].strip()
                for x in Path("/proc/cpuinfo").read_text().splitlines()
                if x.startswith("model name")
            ),
            "unavailable",
        ),
        "max_seconds": BUDGET_SECONDS,
        "threads_per_record": 1,
    }


def implementation():
    paths = [
        Path(__file__),
        ROOT / "src/rinexpress/core.py",
        ROOT / "src/rinexpress/archive.py",
        ROOT / "src/rinexpress/codec.c",
        core.FILE / "_native.so",
        archive.HELPER,
        *[REFERENCES / k for k in COMMANDS],
    ]
    return {p.name: sha(p.read_bytes()) for p in paths}


def worker(index, processor, queue, output, fingerprint, mode):
    os.environ["GOMAXPROCS"] = "1"
    os.sched_setaffinity(0, {processor})
    resource.setrlimit(resource.RLIMIT_AS, (2**31, 2**31))
    signal.signal(signal.SIGALRM, expire)
    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="rxp-tools-") as tmp:
        bins = Path(tmp)
        for cmd in COMMANDS:
            shutil.copy2(REFERENCES / cmd, bins / cmd)
        shutil.copy2(archive.HELPER, bins / "regzip")
        archive.HELPER = bins / "regzip"
        # Resolve the shared library before measuring the first input.
        core.library()
        brotli_lib()
        for row, source in queue:
            if time.monotonic() - start >= 4 * 3600 - 240:
                raise TimeoutError("Four hour campaign limit")
            filename = output / f"{row['id']:03d}.json"
            if filename.exists():
                old = json.loads(filename.read_bytes())
                check(
                    old["fingerprint"] == fingerprint
                    and old["input_sha256"] == row["source_sha256"],
                    "Stale checkpoint. Use a new run directory.",
                )
                continue
            t0 = time.monotonic()
            result = evaluate(
                row,
                source,
                bins,
                ablate=mode != "timing",
                all_comparators=mode != "timing",
            )
            result.update(
                worker=index,
                cpu=processor,
                fingerprint=fingerprint,
                total_wall_s=time.monotonic() - t0,
            )
            write(filename, result)
            print(
                f"{row['id']:03d} {row['site']} {result['total_wall_s']:.2f} seconds paired={result['paired']}",
                flush=True,
            )


def main(a):
    if sys.platform != "linux":
        raise RuntimeError("Use Linux x86-64 or WSL with the reference build.")
    if a.smoke:
        dev = json.loads((ROOT / "studies/development/inputs.json").read_bytes())[-1]
        dev.update(site="AIRA", id=0)
        pairs = [(dev, a.smoke / dev["url"].split("/")[-1])]
        mode = "smoke"
    else:
        allrows = json.loads((OUT / "inputs.json").read_bytes())
        check(
            [
                {k: r[k] for k in ("id", "cohort", "group", "site", "station", "url")}
                for r in allrows
            ]
            == load_list(),
            "Selection mismatch",
        )
        pairs = [(r, path(r)) for r in allrows if "problem" not in r]
        if a.timing:
            pairs = [p for p in pairs if p[0]["id"] < 96 and p[0]["id"] % 8 in (0, 5)]
        mode = "timing" if a.timing else "transfer"
    output = a.results or ROOT / "cache" / ("scores-" + mode)
    output.mkdir(exist_ok=True, parents=True)
    env = version()
    env["artifacts"] = implementation()
    fingerprint = sha(json.dumps([env, mode], sort_keys=True).encode())
    n = min(a.jobs, len(pairs))
    available = sorted(os.sched_getaffinity(0))
    check(1 <= n <= min(len(available), 4), "Invalid job count")
    cpus = available[::2][:n]
    if len(cpus) < n:
        cpus = available[:n]
    env.update(jobs=n, cpus=cpus, mode=mode, fingerprint=fingerprint)
    write(output / "host.json", env)
    t0 = time.monotonic()
    processes = [
        mp.Process(
            target=worker, args=(i, cpus[i], pairs[i::n], output, fingerprint, mode)
        )
        for i in range(n)
    ]
    for p in processes:
        p.start()
    for p in processes:
        p.join()
    check(all(p.exitcode == 0 for p in processes), "One or more measurements failed")
    print(f"Finished {len(pairs)} records in {time.monotonic() - t0:.2f} s")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--jobs", type=int, default=1)
    p.add_argument(
        "--smoke", type=Path, help="directory containing the AIRA development file"
    )
    p.add_argument(
        "--timing",
        action="store_true",
        help="fixed 24-file repeat without secondary or ablation runs",
    )
    p.add_argument("--results", type=Path)
    main(p.parse_args())

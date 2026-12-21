"""Private two-endpoint experiment with bounded overlap. Only synthetic tests or a single locked run."""

import argparse
import gzip
import json
import os
import platform
import signal
import sys
import tempfile
import time
import traceback
import zlib
from pathlib import Path

from flow_endpoint import clock, exchange, handoff, load_codec, pin
from flow_plan import (
    CACHE,
    INPUTS,
    ROOT,
    ROUTES,
    archive,
    filename,
    formatted,
    require,
    sha,
    verify,
)
from flow_wire import HEADER, Expected, IntegrityError, make_frame, parse

sys.path.insert(0, str(ROOT / "src"))
CEILING_S = 90 * 60
CORES = (0, 2)


def environment(plan):
    require(
        sys.platform == "linux" and sys.version_info[:2] == (3, 14),
        "Frozen Linux Python",
    )
    require(set(CORES) <= os.sched_getaffinity(0), "Two usable processors")
    os.environ["GOMAXPROCS"] = "1"
    pin(CORES[0])
    for key, digest in plan["release"].items():
        require(
            sha((ROOT / key).read_bytes()) == digest,
            "Incorrect release material " + key,
        )
    codec = load_codec()
    require(
        Path(codec.__file__).resolve()
        == (ROOT / "src/rinexpress/archive.py").resolve(),
        "Import",
    )
    require(codec.core._stdlib, "Expected standard Zstandard")
    require(
        zlib.ZLIB_RUNTIME_VERSION == "1.3.1" and codec.core.zs.zstd_version == "1.5.7",
        "Changed host libraries",
    )
    scripts = [
        "flow.py",
        "flow_plan.py",
        "flow_endpoint.py",
        "flow_wire.py",
        "flow_report.py",
        "flow_host.py",
        "flow_audit.cjs",
        "fixture.py",
    ]
    return {
        "identity": INPUTS,
        "python": sys.version,
        "kernel": platform.release(),
        "machine": platform.machine(),
        "libc": platform.libc_ver(),
        "zlib": zlib.ZLIB_RUNTIME_VERSION,
        "zstd": codec.core.zs.zstd_version,
        "release": plan["release"],
        "cores": CORES,
        "go_max_procs": os.environ["GOMAXPROCS"],
        "ticks_per_s": os.sysconf("SC_CLK_TCK"),
        "tools": {n: sha((ROOT / "tools" / n).read_bytes()) for n in scripts},
    }


def expect_failure(function, *args):
    try:
        function(*args)
    except ValueError:
        return
    raise AssertionError("A negative control was accepted")


def damaged_cases(folder, raw):
    codec = load_codec()
    identity = Expected.from_row(
        {"id": 8, "published_bytes": len(raw), "source_sha256": sha(raw)}
    )
    packed = codec.encode(raw, mode=129, gzip128=True)
    require(
        codec.inspect(packed)["recipe"] == "gzip-128k" and len(packed) < len(raw),
        "Synthetic dictionary",
    )
    frame, detail = make_frame(0, identity, packed, True)
    h = frame[: HEADER.size]
    meta = parse(h, 0, identity)
    require(detail["packed"] and meta.packed, "Compressed packet")
    wrong = Expected(8, len(raw), bytes(32))
    expect_failure(parse, h, 0, wrong)
    expect_failure(parse, h, 1, identity)
    expect_failure(parse, b"BAD!" + h[4:], 0, identity)
    expect_failure(parse, h[:-1], 0, identity)
    expect_failure(make_frame, 0, identity, packed, False)
    expect_failure(make_frame, 0, identity, raw, True)
    expect_failure(identity.verify_ack, wrong.acknowledgement())
    expect_failure(identity.verify_ack, h)
    bad = packed[:-1] + bytes([packed[-1] ^ 1])
    expect_failure(meta.verify, bad)
    corrupt, _ = make_frame(0, identity, bad, True)
    claimed = parse(corrupt[: HEADER.size], 0, identity)
    path = folder / "bad.bin"
    expect_failure(handoff, codec, claimed, bad, identity, path)
    require(not path.exists(), "Damaged packet reached disk")
    return 10


def artificial():
    from fixture import synthetic
    from flow_report import audit_run, tests

    tests()
    codec = load_codec()
    crx = synthetic(700, 10)
    fake = codec._gzip(
        bytes.fromhex("1f8b0800010203040003"), codec._deflate128(crx), crx
    )
    plain = gzip.compress(b"independent literal" * 4000, compresslevel=0, mtime=321)
    other = gzip.compress(synthetic(120, 4), compresslevel=6, mtime=321)
    CACHE.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=CACHE) as root:
        station = Path(root)
        negatives = damaged_cases(station, fake)
        rows = []
        for i, raw in enumerate((fake, plain, other, fake)):
            record = {
                "id": i + 1,
                "source_sha256": sha(raw),
                "published_bytes": len(raw),
                "url": f"https://example.invalid/SYNTHETIC_{i}.crx.gz",
            }
            (station / filename(record)).write_bytes(raw)
            rows.append(record)
        for i, route in enumerate(ROUTES):
            folder = station / route
            folder.mkdir()
            offer = {"index": i, "panel": "test", "route": route, "mbps": 5, "round": 1}
            result = exchange(rows, station, folder, offer, CORES)
            summary, _ = audit_run(result, rows, CORES)
            if route == "direct":
                require(summary["packed"] == 0, "Direct packet changed")
            else:
                require(0 < summary["packed"] < len(rows), "Mixed selection missing")
            print(
                "Artificial",
                route,
                len(rows),
                "restored, pace",
                round(summary["pace"], 5),
            )
    print("Covered", negatives, "negative cases and threshold tests")


class BudgetError(TimeoutError):
    """The experiment has reached its fixed time limit."""


def timer_expired(*_):
    raise BudgetError("Registered timing ceiling")


def stage_sources(rows, folder):
    for row in rows:
        path = folder / filename(row)
        blob = path.read_bytes()
        Expected.from_row(row).verify(blob)
        require(sha(gzip.decompress(blob)) == row["crx_sha256"], "Payload mismatch")


def dump_case(case, receipt):
    dest = CACHE / f"{case['index']:02d}.json"
    content = (
        json.dumps(receipt, separators=(",", ":"), allow_nan=False) + "\n"
    ).encode()
    archive(dest, content)


def launch(args, plan, host, epoch, begin):
    CACHE.mkdir(parents=True, exist_ok=True)
    marker = CACHE / "start.json"
    require(
        not marker.exists() and not list(CACHE.glob("[0-9][0-9].json")),
        "A run has already started",
    )
    sources = {"FR": args.fr, "AU": args.au}
    host.update(utc_start_ns=epoch, mono_start_ns=begin, limit_s=CEILING_S)
    archive(marker, formatted(host))
    signal.signal(signal.SIGALRM, timer_expired)
    signal.setitimer(
        signal.ITIMER_REAL, max(0.001, CEILING_S - (clock() - begin) / 1e9)
    )
    failures = {}
    done = 0
    try:
        for panel, entries in plan["panels"].items():
            try:
                stage_sources(entries, sources[panel])
            except (OSError, ValueError) as err:
                failures[panel] = {
                    "problem": "Source error",
                    "detail": str(err),
                    "integrity": False,
                }
        for offer in plan["schedule"]:
            panel = offer["panel"]
            stamp = time.time_ns()
            if panel in failures:
                result = {"case": offer, **failures[panel]}
            else:
                try:
                    with tempfile.TemporaryDirectory(dir=CACHE) as scratch:
                        result = exchange(
                            plan["panels"][panel],
                            sources[panel],
                            Path(scratch),
                            offer,
                            CORES,
                        )
                except BudgetError:
                    raise
                except (OSError, ValueError, RuntimeError, EOFError) as err:
                    result = {
                        "case": offer,
                        "problem": type(err).__name__,
                        "detail": traceback.format_exc(),
                        "integrity": isinstance(err, IntegrityError)
                        or type(err).__name__ == "ArchiveError",
                    }
            result["utc_start_ns"] = stamp
            result["utc_stop_ns"] = time.time_ns()
            dump_case(offer, result)
            done += 1
            print(f"Recorded {done:02d}/{len(plan['schedule'])}", flush=True)
    except (OSError, ValueError, RuntimeError, KeyboardInterrupt, EOFError) as err:
        archive(
            CACHE / "failure.json",
            formatted(
                {"problem": type(err).__name__, "detail": traceback.format_exc()}
            ),
        )
        raise
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        archive(
            CACHE / "end.json",
            formatted(
                {
                    "utc_stop_ns": time.time_ns(),
                    "mono_stop_ns": clock(),
                    "records": done,
                }
            ),
        )


def main():
    epoch, begin = time.time_ns(), clock()
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="action", required=True)
    subs.add_parser("test")
    run = subs.add_parser("run")
    run.add_argument("--fr", type=Path, required=True)
    run.add_argument("--au", type=Path, required=True)
    args = parser.parse_args()
    plan = verify()
    host = environment(plan)
    if args.action == "test":
        artificial()
    else:
        launch(args, plan, host, epoch, begin)


if __name__ == "__main__":
    main()

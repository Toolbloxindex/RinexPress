"""One prior-screened schedule, five physical paths and no change to receiver code."""

import argparse
import gzip
import json
import signal
import tempfile
import time
import traceback
from pathlib import Path

from dispatch_codec import RecoveryError
from dispatch_endpoint import exchange
from dispatch_plan import (
    CACHE,
    INPUTS,
    ROOT,
    ROUTES,
    archive,
    formatted,
    require,
    sha,
    verify,
)
from flow import (
    CORES,
    BudgetError,
    damaged_cases,
    environment,
    stage_sources,
    timer_expired,
)
from flow_endpoint import clock, load_codec
from flow_plan import filename
from flow_wire import IntegrityError

CEILING_S = 60 * 60


def artificial():
    from dispatch_report import audit_run, audit_strategies, verify_tests
    from fixture import synthetic

    verify_tests()
    codec = load_codec()
    crx = synthetic(700, 10)
    prefix = bytes.fromhex("1f8b0800010203040003")
    fake = codec._gzip(prefix, codec._deflate128(crx), crx)
    standard = codec._gzip(prefix, codec._deflate(crx, 6), crx)
    plain = gzip.compress(b"independent literal" * 4000, compresslevel=0, mtime=321)
    CACHE.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=CACHE) as root:
        station = Path(root)
        negatives = damaged_cases(station, fake)
        rows = []
        for i, raw in enumerate((fake, fake, standard, standard, plain)):
            record = {
                "id": i + 1,
                "source_sha256": sha(raw),
                "published_bytes": len(raw),
                "url": f"https://example.invalid/SYNTHETIC_{i}.crx.gz",
            }
            (station / filename(record)).write_bytes(raw)
            rows.append(record)
        bodies = {}
        for i, route in enumerate(ROUTES):
            folder = station / route
            folder.mkdir()
            offer = {"index": i, "panel": "test", "route": route, "mbps": 8, "round": 1}
            result = exchange(rows, station, folder, offer, CORES)
            summary, files = audit_run(result, rows, CORES)
            audit_strategies(result, files)
            bodies[route] = [r["wire_sha256"] for r in files]
            if route == "direct":
                require(summary["packed"] == 0, "Direct packet changed")
            elif route in ("release", "hinted"):
                require(0 < summary["packed"] < len(rows), "Mixed selection missing")
            if route == "hinted":
                require(
                    files[0]["selection"] == "cold"
                    and files[1]["selection"] == "hint"
                    and files[2]["selection"] == "fallback"
                    and files[3]["selection"] == "hint",
                    "No proven writer switch",
                )
                require(
                    bodies["hinted"] == bodies["release"],
                    "Ordinary release packet changed",
                )
            print(
                "Artificial",
                route,
                len(rows),
                "restored, pace",
                round(summary["pace"], 5),
            )
    print("Covered", negatives, "negative controls, writer changes and threshold tests")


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
    sources = {"FR": args.fr, "AU": args.au, "FX": args.fx}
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
                        "integrity": isinstance(err, (IntegrityError, RecoveryError))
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
    run.add_argument("--fx", type=Path, required=True)
    args = parser.parse_args()
    plan = verify()
    require(all(v["possible"] for v in plan["screen"].values()), "Screen failed")
    host = environment(plan)
    host["parent_inputs"] = host["identity"]
    host["identity"] = INPUTS
    for name in (
        "dispatch.py",
        "dispatch_plan.py",
        "dispatch_report.py",
        "dispatch_host.py",
        "dispatch_wire.py",
        "dispatch_codec.py",
        "dispatch_endpoint.py",
        "dispatch_audit.cjs",
        "dispatch_switch.py",
    ):
        host["tools"][name] = sha((ROOT / "tools" / name).read_bytes())
    if args.action == "test":
        artificial()
    else:
        launch(args, plan, host, epoch, begin)


if __name__ == "__main__":
    main()

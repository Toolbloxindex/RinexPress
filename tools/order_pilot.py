"""Reproduce the 144-site mixed-order diagnostic using previous West records."""

import argparse
import gzip
import json
import lzma
import platform
import sys
import time
from functools import partial
from pathlib import Path

from fetch import ROOT, sha, write

sys.path.insert(0, str(ROOT / "src"))
from rinexpress import archive, core

WEST = ROOT / "studies/west"
OUTPUT = ROOT / "build/order-pilot"
TARGETS = {"SPAB", "TALV", "SMDV"}


def require(ok, label):
    if not ok:
        raise ValueError(label)


def clock(fn):
    t, c = time.monotonic(), time.process_time()
    value = fn()
    return value, {"cpu_s": time.process_time() - c, "wall_s": time.monotonic() - t}


def experiment_id():
    import brotli

    return {
        "station_panel": sha((WEST / "inputs.json").read_bytes()),
        "reference": sha((WEST / "measurements.jsonl").read_bytes()),
        "python": platform.python_version(),
        "platform": sys.platform,
        "brotli": brotli.__version__,
        "zstd": list(core.zs.ZSTD_VERSION),
        "hashes": {
            p.name: sha(p.read_bytes())
            for p in [
                Path(__file__),
                core.FILE / "codec.c",
                core.FILE / "_native.dll",
                core.FILE / "core.py",
                core.FILE / "archive.py",
                archive.CLASSIC,
                archive.HELPER,
                archive.HELPER27,
                archive.PARALLEL,
                archive.KP20,
            ]
        },
    }


def measure(data, encode, decode):
    packed, enc = clock(lambda: encode(data))
    restored, dec = clock(lambda: decode(packed))
    require(data == restored, "Round trip differs")
    return packed, {
        "bytes": len(packed),
        "sha256": sha(packed),
        "verified": True,
        "encode": enc,
        "decode": dec,
    }


def load(row, cache):
    src = (cache / row["url"].rsplit("/", 1)[1]).read_bytes()
    raw = gzip.decompress(src)
    require(sha(src) == row["source_sha256"], "Source identity")
    require(sha(raw) == row["crx_sha256"], "Payload identity")
    return src, raw


def native(src, raw, row, ref):
    ans = {
        "id": row["id"],
        "site": row["site"],
        "source_sha256": sha(src),
        "crx_sha256": sha(raw),
        "methods": {},
    }
    methods = ans["methods"]
    target = row["site"] in TARGETS
    order = [("old", 129), ("new", 130)]
    if row["id"] % 2:
        order.reverse()
    for tag, mode in order:
        stats = {}
        packed, data = measure(
            raw,
            partial(archive.encode, mode=mode, stats=stats),
            archive.decode,
        )
        if tag == "old":
            require(
                sha(packed) == ref["methods"]["rxp"]["rxp_sha256"], "Mode 129 drift"
            )
        else:
            if target:
                (OUTPUT / (row["site"] + "-new.rxp")).write_bytes(packed)
        data.update({k: stats[k] for k in ("suffix", "layout", "symbols")})
        methods[tag] = data
    if target:
        import brotli

        packed, data = measure(
            src, lambda b: archive.encode(b, mode=130), archive.decode
        )
        require(archive.decode(packed, payload_only=True) == raw, "Wrong payload")
        data["recipe"] = archive.inspect(packed)["recipe"]
        methods["delivery"] = data
        (OUTPUT / (row["site"] + "-delivery.rxp")).write_bytes(packed)
        extra = {
            "zstd22": (
                core.zs.ZstdCompressor(level=22).compress,
                core.zs.ZstdDecompressor().decompress,
            ),
            "xz9e": (
                lambda b: lzma.compress(b, preset=9 | lzma.PRESET_EXTREME),
                lzma.decompress,
            ),
            "brotli11": (lambda b: brotli.compress(b, quality=11), brotli.decompress),
        }
        for key, (enc, dec) in extra.items():
            _, methods[key] = measure(raw, enc, dec)
    return ans


def check_receipt(rec, row, ref):
    require(
        rec["site"] == row["site"] == ref["site"]
        and rec["source_sha256"] == row["source_sha256"] == ref["input_sha256"]
        and rec["id"] == row["id"] == ref["id"]
        and rec["crx_sha256"] == row["crx_sha256"],
        "Wrong input",
    )
    expected = {"old", "new"}
    if row["site"] in TARGETS:
        expected.update(("delivery", "zstd22", "xz9e", "brotli11"))
    methods = rec["methods"]
    require(set(methods) == expected, "Incomplete measurements")
    require(
        all(m["verified"] and m["bytes"] > 0 for m in methods.values())
        and methods["old"]["sha256"] == ref["methods"]["rxp"]["rxp_sha256"]
        and methods["old"]["bytes"] == ref["methods"]["rxp"]["size"],
        "Invalid verification",
    )


def exchange(rows, cache):
    checks = []
    records = json.loads((OUTPUT / "native.json").read_bytes())["records"]
    for row in rows:
        if row["site"] not in TARGETS:
            continue
        src, raw = load(row, cache)
        ans = {"id": row["id"], "site": row["site"]}
        for key, expected in (("delivery", src), ("new", raw)):
            packed = (OUTPUT / (row["site"] + "-" + key + ".rxp")).read_bytes()
            require(
                sha(packed) == records[row["id"]]["methods"][key]["sha256"]
                and archive.decode(packed) == expected
                and archive.decode(packed, payload_only=True) == raw,
                "Cross-platform failure",
            )
            ans[key] = sha(packed)
        checks.append(ans)
        print("Verified", row["site"], flush=True)
    require({r["site"] for r in checks} == TARGETS, "Coverage")
    return checks


def main(args):
    rows = json.loads((WEST / "inputs.json").read_bytes())
    refs = (WEST / "measurements.jsonl").read_bytes().splitlines()
    require(len(rows) == len(refs) == 144, "Missing West panel")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    if args.restore:
        require(sys.platform == "linux", "Verify on Linux")
        cases, elapsed = clock(lambda: exchange(rows, args.cache))
        write(
            OUTPUT / "restore.json",
            {"records": cases, "platform": sys.platform, **elapsed},
        )
        return
    require(sys.platform == "win32", "Run on Windows")
    env = experiment_id()
    fixed = OUTPUT / "environment.json"
    if fixed.exists():
        require(env == json.loads(fixed.read_bytes()), "Build or input changed")
    else:
        write(fixed, env)
    records = []
    start = time.monotonic()
    for row, blob in zip(rows, refs, strict=True):
        ref = json.loads(blob)
        dest = OUTPUT / f"{row['id']:03d}.json"
        if not dest.exists():
            src, raw = load(row, args.cache)
            rec, elapsed = clock(partial(native, src, raw, row, ref))
            rec.update(elapsed)
            check_receipt(rec, row, ref)
            write(dest, rec)
        rec = json.loads(dest.read_bytes())
        check_receipt(rec, row, ref)
        records.append(rec)
        if len(records) % 8 == 0:
            print(
                len(records),
                "verified",
                round(time.monotonic() - start, 2),
                "s",
                flush=True,
            )
    write(OUTPUT / "native.json", {"environment": env, "records": records})


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--restore", action="store_true")
    p.add_argument("--cache", type=Path, default=ROOT / "cache/west")
    main(p.parse_args())

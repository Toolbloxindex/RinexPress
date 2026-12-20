"""Independent, post-study SRNX comparison for observation counts divisible by thirteen.

Only the build copy of the reference is changed. The raw CRX and decoder checks stay
the same. Use after build_reference.sh. No part of this test enters a locked gate.
"""

import argparse
import gzip
import json
import signal
import subprocess
import tempfile
from pathlib import Path

from compare import (
    COMMANDS,
    REFERENCES,
    SECONDARY,
    check,
    expire,
    generic,
    measure,
    specialist,
)
from fetch import OUT, ROOT, path, sha, write

PIN = "10165df248d221e250e32ef670ea21395f8e1584b14b4e96d56a26d9fcfb2115"
BIN = ROOT / "build/edge-reference"
ART = ROOT / "cache/edge-reference"


def build(src, b3):
    BIN.mkdir(exist_ok=True, parents=True)
    raw = (src / "rinex/rinex_load.c").read_bytes().replace(b"\r\n", b"\n")
    check(sha(raw) == PIN, "Check upstream commit")
    old = b"if (ofs % 13 == 12)"
    check(raw.count(old) == 1, "Wrong source version")
    fix = raw.replace(old, b"if (ofs % 13 == 12 && ofs + 1 < n_obs)")
    copy = BIN / "rinex_load.c"
    copy.write_bytes(fix)
    flags = [
        "cc",
        "-O3",
        "-march=native",
        "-DNDEBUG",
        "-DHAVE_BLAKE3",
        "-DHAVE_AVX2",
        "-I" + str(src),
        "-I" + str(b3 / "c"),
    ]
    obj = BIN / "rinex_load.o"
    subprocess.run([*flags, "-c", str(copy), "-o", str(obj)], check=True)
    # Linking the revised object first satisfies all loader symbols before the
    # archive is searched. No other unit is changed.
    for name in COMMANDS:
        subprocess.run(
            [
                *flags,
                str(src / "bin" / (name + ".c")),
                str(obj),
                str(REFERENCES / "libs.a"),
                "-lm",
                "-o",
                str(BIN / name),
            ],
            check=True,
        )
    return {
        "loader_lf_sha256": PIN,
        "patched_loader_sha256": sha(fix),
        "binaries": {name: sha((BIN / name).read_bytes()) for name in COMMANDS},
    }


def probe(r, old):
    data = path(r).read_bytes()
    check(sha(data) == r["source_sha256"] == old["input_sha256"], "Source mismatch")
    raw = gzip.decompress(data)
    check(sha(raw) == r["crx_sha256"], "Payload mismatch")
    head = raw.split(b"END OF HEADER", 1)[0].splitlines()
    counts = {
        chr(x[0]): int(x[3:6])
        for x in head
        if x[60:].startswith(b"SYS / # / OBS TYPES") and x[0] != 32
    }
    with tempfile.TemporaryDirectory() as work:
        d = Path(work)
        file = d / "initial.crx"
        file.write_bytes(raw)
        m = {}
        m["srnx"], _ = specialist(BIN, d, file, "default")
        m["scan"], packed = specialist(BIN, d, file, "scan")
        if old["paired"]:
            for name in ("srnx", "scan"):
                check(
                    m[name]["verified"]
                    and m[name]["size"] == old["methods"][name]["size"],
                    "Control result changed",
                )
        if packed and not old["paired"]:
            body = packed.read_bytes()
            for k in SECONDARY:
                m["scan_" + k] = measure(packed, body, d, *generic(k))
        return {
            "site": r["site"],
            "id": r["id"],
            "cohort": r["cohort"],
            "counts": counts,
            "originally_paired": old["paired"],
            "input_sha256": sha(data),
            "methods": m,
            "pairable": all(v["verified"] for v in m.values()),
        }


def main(a):
    signal.signal(signal.SIGALRM, expire)
    ART.mkdir(exist_ok=True, parents=True)
    write(ART / "loader.json", build(a.srnx.resolve(), a.blake3.resolve()))
    old = [
        json.loads(line)
        for line in (OUT / "measurements.jsonl").read_bytes().splitlines()
    ]
    targets = {"DUBI", "SIN1", "UCAL", "CUUT", "M0SE", "SUTH", "LICC"}
    for r in json.loads((OUT / "inputs.json").read_bytes()):
        if r["site"] not in targets:
            continue
        result = probe(r, old[r["id"]])
        write(ART / f"{r['id']:03d}.json", result)
        print(
            r["site"],
            result["counts"],
            result["originally_paired"],
            result["pairable"],
            flush=True,
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--srnx", type=Path, default=ROOT.parent / "srnx")
    p.add_argument("--blake3", type=Path, default=ROOT.parent / "blake3")
    main(p.parse_args())

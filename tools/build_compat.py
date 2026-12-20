"""Build an isolated zlib 1.3.2 variant for the classic 32K-token gzip recipe."""

import argparse
import os
import subprocess
import sys

from web_deps import OUT, ROOT, ZLIB, fetch


def altered():
    f = OUT / ZLIB / "deflate.c"
    raw = f.read_bytes()
    target = b"s->hash_bits = (uInt)memLevel + 7;"
    if raw.count(target) != 1:
        raise ValueError("Check upstream zlib layout")
    mark = b'#include "deflate.h"'
    if raw.count(mark) != 1:
        raise ValueError("Check deflate internals")
    raw = raw.replace(
        mark, mark + b"\n" + (ROOT / "tools/classic_blocks.h").read_bytes()
    )
    for line in (
        b"s->prev_length - MIN_MATCH, bflush);",
        b"_tr_tally_lit(s, s->window[s->strstart - 1], bflush);",
    ):
        if line not in raw:
            raise ValueError("Cannot locate lazy token boundary")
        raw = raw.replace(
            line,
            line
            + b"\n            if (!bflush && s->lit_bufsize == 32768) bflush = rx_early_block(s);",
            1,
        )
    p = OUT / "rxdeflate.c"
    p.write_bytes(
        b"/* ALTERED by RinexPress: memLevel 9 uses 15 hash bits and block cost checks. */\n"
        + raw.replace(
            target, b"s->hash_bits = (memLevel == 9) ? 15 : (uInt)memLevel + 7;"
        )
    )
    return p


def build(offline, zig):
    fetch(offline=offline, only=ZLIB)
    lib = OUT / ZLIB
    deps = [lib / f for f in ["zutil.c", "adler32.c", "crc32.c", "trees.c"]]
    inputs = [ROOT / "tools" / "compat_writer.c", altered(), *deps]
    env = os.environ.copy()
    env.update(
        ZIG_GLOBAL_CACHE_DIR=str(ROOT / "build/zig-global"),
        ZIG_LOCAL_CACHE_DIR=str(ROOT / "build/zig-local"),
    )
    cc = (
        [sys.executable, "-m", "ziglang", "cc"] if zig else [os.environ.get("CC", "cc")]
    )
    dst = OUT / ("compat.dll" if os.name == "nt" else "compat.so")
    subprocess.run(
        [
            *cc,
            "-O3",
            "-DZ_PREFIX",
            "-I" + str(lib),
            "-std=c11",
            "-fPIC",
            "-shared",
            *map(str, inputs),
            "-o",
            str(dst),
        ],
        cwd=ROOT,
        env=env,
        check=True,
    )
    final = ROOT / "src/rinexpress" / ("_classic" + dst.suffix)
    os.replace(dst, final)
    print("Built", final.name)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--offline", action="store_true")
    p.add_argument("--zig", action="store_true")
    args = p.parse_args()
    build(args.offline, args.zig)

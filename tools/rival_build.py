"""Build the SOC2 all-order control and isolate the pinned PPMd wheel.

First run bash tools/build_reference.sh with the same two source directories.
Only a temporary build copy of the reference encoder is modified.
"""

import argparse
import io
import subprocess
import sys
import zipfile
from pathlib import Path

from compare import REFERENCES, check
from compare_headers import BIN
from compare_headers import build as build_loader
from fetch import ROOT, sha, write
from public_https import open_public

WHEEL_URL = "https://files.pythonhosted.org/packages/db/85/1fbe296c588270c386eb8e2f5a44c1f7bbb0cedbd180f62bc799a049a3c4/pyppmd-1.3.3-cp314-cp314-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl"
WHEEL_SHA = "9c456dbfa59321e06be0f5724f9de133b35389bdc4b0098a114bf24fd2a9de28"
SOURCE_SHA = "09e91e99802e46515ec632dfbfa44a5ed195d4e04ce9408373a9fcf49f4ff686"
VENDOR = ROOT / "build/vendor"
EXTRA = ROOT / "build/all-orders"
PPMD = VENDOR / "pyppmd/c/_ppmd.cpython-314-x86_64-linux-gnu.so"
WHEEL = VENDOR / WHEEL_URL.rsplit("/", 1)[-1]


def wheel(offline):
    check(
        sys.platform == "linux" and sys.version_info[:2] == (3, 14),
        "Use Linux CPython 3.14",
    )
    VENDOR.mkdir(exist_ok=True, parents=True)
    if WHEEL.exists():
        data = WHEEL.read_bytes()
    else:
        check(not offline, "Cache the pinned PPMd wheel first")
        with open_public(WHEEL_URL, 60) as f:
            data = f.read(3_000_000)
    check(sha(data) == WHEEL_SHA, "Wrong wheel")
    if not WHEEL.exists():
        WHEEL.write_bytes(data)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        members = [
            "pyppmd/__init__.py",
            "pyppmd/c/c_ppmd.py",
            PPMD.relative_to(VENDOR).as_posix(),
            "pyppmd-1.3.3.dist-info/METADATA",
            "pyppmd-1.3.3.dist-info/licenses/LICENSE",
        ]
        for name in members:
            path = VENDOR / name
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_bytes(z.read(name))
    sys.path.insert(0, str(VENDOR))
    import pyppmd

    check(pyppmd.__version__ == "1.3.3", "Unexpected PPMd version")
    check(
        Path(pyppmd.__file__).resolve().is_relative_to(VENDOR), "Wrong import directory"
    )
    for blob in (b"\x00", bytes(range(256)) * 100, b" 123 0 2&-11111 \n" * 10000):
        opts = {"max_order": 8, "mem_size": 64 << 20, "variant": "I"}
        check(
            pyppmd.decompress(pyppmd.compress(blob, **opts), **opts) == blob,
            "PPMd smoke",
        )
    return {
        "pyppmd": pyppmd.__version__,
        "wheel": WHEEL_SHA,
        "files": {m: sha((VENDOR / m).read_bytes()) for m in members},
    }


def extend(raw):
    source = raw.replace(b"\r\n", b"\n")
    check(sha(source) == SOURCE_SHA, "Unexpected encoder version")
    head, body = source.split(b"static int rice_select_order(", 1)
    old = b"else if (++no_improve >= 2)"
    index = body.index(old)
    check(
        body.index(b"if (g_order_search == ORDER_SCAN)")
        < body.index(b"ord <= 7 && ord < count")
        < index,
        "Unexpected order scan",
    )
    # Starting at zero, no order 1 through 7 can trigger the new limit of eight.
    # This leaves the rest of SOC2 and the alternate SOCD path unchanged.
    new = body.replace(old, b"else if (++no_improve >= 8)", 1)
    return head + b"static int rice_select_order(" + new


def build(src, b3, offline):
    EXTRA.mkdir(exist_ok=True, parents=True)
    pp = wheel(offline)
    loader = build_loader(src, b3)
    updated = extend((src / "bin/rnx2srnx.c").read_bytes())
    copy = EXTRA / "rnx2srnx.c"
    copy.write_bytes(updated)
    flags = [
        "cc",
        "-O3",
        "-march=native",
        "-DNDEBUG",
        "-DHAVE_BLAKE3",
        "-DHAVE_AVX2",
        "-I" + str(src),
        "-I" + str(b3 / "c"),
        str(copy),
    ]
    outputs = {}
    for name in ("standard", "corrected"):
        directory = EXTRA / name
        directory.mkdir(exist_ok=True)
        target = directory / "rnx2srnx"
        objects = [] if name == "standard" else [str(BIN / "rinex_load.o")]
        subprocess.run(
            [*flags, *objects, str(REFERENCES / "libs.a"), "-lm", "-o", str(target)],
            check=True,
        )
        outputs[name] = sha(target.read_bytes())
    return {
        "encoder_lf_sha256": SOURCE_SHA,
        "extended_lf_sha256": sha(updated),
        "extended_binaries": outputs,
        "loader": loader,
        "ppmd": pp,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--srnx", type=Path, default=ROOT.parent / "srnx")
    p.add_argument("--blake3", type=Path, default=ROOT.parent / "blake3")
    p.add_argument("--offline", action="store_true")
    args = p.parse_args()
    result = build(args.srnx.resolve(), args.blake3.resolve(), args.offline)
    write(EXTRA / "build.json", result)
    print(
        "Validated PPMd 1.3.3 and built both all-order SOC2 encoders",
        result["extended_binaries"],
    )

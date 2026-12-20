"""Audit runtime dependencies of the local Linux receiver with ELF metadata."""

import _ctypes
import _hashlib
import hashlib
import json
import platform
import re
import subprocess
import sys
import zlib
from pathlib import Path

import _zstd
from compression import zstd


def elf(file):
    name = Path(file)
    raw = subprocess.check_output(
        ["readelf", "-W", "-d", "-V", "--dyn-syms", str(name)],
        text=True,
        stderr=subprocess.STDOUT,
    )
    needed = sorted(set(re.findall(r"Shared library: \[([^\]]+)\]", raw)))
    versions = sorted(
        {
            tuple(map(int, x.split(".")))
            for x in re.findall(r"GLIBC_([0-9]+(?:\.[0-9]+)+)", raw)
        }
    )
    zstd_symbols = sorted(set(re.findall(r"UND\s+(ZSTD_[A-Za-z0-9_]+)", raw)))
    return {
        "sha256": hashlib.sha256(name.read_bytes()).hexdigest(),
        "needs": needed,
        "max_glibc_symbol": ".".join(map(str, versions[-1])) if versions else None,
        "zstd_symbols": zstd_symbols,
    }


def inspect(folder):
    assert sys.platform == "linux"
    modules = {
        "python": elf(sys.executable),
        "compression.zstd": elf(_zstd.__file__),
        "ctypes": elf(_ctypes.__file__),
        "hashlib": elf(_hashlib.__file__),
        "zlib": elf(zlib.__file__)
        if getattr(zlib, "__file__", None)
        else "built into Python",
    }
    package = {
        k: elf(folder / k)
        for k in (
            "_native.so",
            "_classic.so",
            "_regzip",
            "_regzip27",
            "_parallel",
            "_kp20",
        )
    }
    return {
        "os": platform.system(),
        "kernel": platform.release().split("-")[0],
        "machine": platform.machine(),
        "interpreter": platform.python_implementation(),
        "python": platform.python_version(),
        "sys_zstd": zstd.zstd_version,
        "sys_zlib": zlib.ZLIB_RUNTIME_VERSION,
        "libc": list(platform.libc_ver()),
        "python_objects": modules,
        "receiver_objects": package,
    }


if __name__ == "__main__":
    print(
        json.dumps(
            inspect(Path(__file__).resolve().parents[1] / "src/rinexpress"), indent=2
        )
    )

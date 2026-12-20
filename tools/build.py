"""Build the native transform in place. All compiler caches stay in build/."""

import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "rinexpress"
BUILD = ROOT / "build"


def build(zig=False, regzip=False):
    env = os.environ.copy()
    BUILD.mkdir(exist_ok=True)
    env.update(
        ZIG_GLOBAL_CACHE_DIR=str(BUILD / "zig-global"),
        ZIG_LOCAL_CACHE_DIR=str(BUILD / "zig-local"),
    )
    ext = ".dll" if os.name == "nt" else ".so"
    dest = SRC / ("_native" + ext)
    temp = BUILD / ("_stage" + ext)
    cmd = (
        [sys.executable, "-m", "ziglang", "cc"] if zig else [os.environ.get("CC", "cc")]
    )
    cmd += ["-O3", "-std=c99", "-Wall", "-Wextra", "-Werror", "-shared"]
    if os.name != "nt":
        cmd += ["-fPIC"]
    subprocess.run(
        [*cmd, "-o", str(temp), str(SRC / "codec.c")], cwd=ROOT, env=env, check=True
    )
    os.replace(temp, dest)
    print("Built", dest.name, flush=True)
    if regzip:
        go = env.get("GO", "go")
        env.update(
            GOTOOLCHAIN="local",
            GOPROXY="off",
            GOCACHE=str(BUILD / "go-cache"),
            GOTELEMETRY="off",
            CGO_ENABLED="0",
            GOENV="off",
            GOMAXPROCS="4",
        )
        version = subprocess.check_output([go, "version"], env=env, text=True)
        if "go1.26.12 " not in version:
            raise RuntimeError(
                f"Exact delivery experiment requires Go 1.26.12. Found {version}"
            )
        target = SRC / ("_regzip.exe" if os.name == "nt" else "_regzip")
        subprocess.run(
            [
                go,
                "build",
                "-buildvcs=false",
                "-trimpath",
                "-ldflags",
                "-s -w",
                "-o",
                str(target),
                str(ROOT / "tools" / "regzip.go"),
            ],
            cwd=ROOT,
            env=env,
            check=True,
        )
        print("Built", target.name, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--zig",
        action="store_true",
        help="use the ziglang Python package instead of cc",
    )
    p.add_argument(
        "--gzip",
        action="store_true",
        help="build the optional Go 1.26.12 gzip re-encoder",
    )
    a = p.parse_args()
    build(a.zig, a.gzip)

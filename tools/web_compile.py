"""Build the offline engines with ziglang 0.14.1, Go 1.26.12 and Go 1.27.5."""

import argparse
import hashlib
import os
import subprocess
import sys
from pathlib import Path

from build_compat import altered
from web_deps import OUT, ROOT, ZLIB, ZSTD, fetch


def build(offline=False, only="both"):
    fetch(offline=offline)
    env = os.environ.copy()
    env.update(
        ZIG_GLOBAL_CACHE_DIR=str(ROOT / "build/zig-global"),
        ZIG_LOCAL_CACHE_DIR=str(ROOT / "build/zig-local"),
    )
    if only in ("both", "c"):
        z = OUT / ZSTD / "lib"
        lib = OUT / ZLIB
        zsrc = [
            p
            for d in ("common", "compress", "decompress")
            for p in sorted((z / d).glob("*.c"))
            if p.stem not in ("threading", "pool", "zstdmt_compress")
        ]
        lsrc = [
            altered() if k == "deflate" else lib / (k + ".c")
            for k in [
                "adler32",
                "crc32",
                "deflate",
                "inffast",
                "inflate",
                "inftrees",
                "trees",
                "zutil",
            ]
        ]
        inputs = [
            ROOT / "src/rinexpress/codec.c",
            ROOT / "web/engine.c",
            ROOT / "tools/compat_writer.c",
            *zsrc,
            *lsrc,
        ]
        exports = (
            "malloc",
            "free",
            "transform",
            "workspace_size",
            "codec_version",
            "layout_pack",
            "layout_open",
            "layout_cap",
            "gz_unpack",
            "gz_deflate",
            "gz_deflate128",
            "rx_deflate",
            "checksum",
        )
        cmd = [
            sys.executable,
            "-m",
            "ziglang",
            "cc",
            "-target",
            "wasm32-wasi",
            "-mexec-model=reactor",
            "-O3",
            "-std=c11",
            "-DZSTD_DISABLE_ASM",
            "-DNDEBUG",
            "-DZSTD_LEGACY_SUPPORT=0",
            "-DZSTD_LIB_COMPRESSION=1",
            "-I" + str(z),
            "-I" + str(lib),
            "-Wl,-z,stack-size=2097152",
            "-Wl,--max-memory=805306368",
            "-Wl,--strip-all",
            "-Wl,--export-memory",
            *["-Wl,--export=" + k for k in exports],
        ]
        subprocess.run(
            [*cmd, *map(str, inputs), "-o", str(OUT / "engine.wasm")],
            env=env,
            cwd=ROOT,
            check=True,
        )
    for tag, expect in [("", "1.26.12"), ("27", "1.27.5")]:
        if only not in ("both", "go" + tag):
            continue
        env.pop("GOROOT", None)
        go = env.get("GO" + tag, "go")
        env.update(
            GOTOOLCHAIN="local",
            GOENV="off",
            GOPROXY="off",
            CGO_ENABLED="0",
            GOTELEMETRY="off",
            GOCACHE=str(ROOT / "build/go-cache"),
            GOMAXPROCS="2",
            GOOS="js",
            GOARCH="wasm",
        )
        if "go" + expect + " " not in subprocess.check_output(
            [go, "version"], env=env, text=True
        ):
            raise RuntimeError("Requires Go " + expect)
        gopath = Path(
            subprocess.check_output([go, "env", "GOROOT"], env=env, text=True).strip()
        )
        subprocess.run(
            [
                go,
                "build",
                "-buildvcs=false",
                "-trimpath",
                "-ldflags",
                "-s -w",
                "-o",
                str(OUT / ("deflate" + tag + ".wasm")),
                str(ROOT / "web/deflate_js.go"),
            ],
            env=env,
            cwd=ROOT,
            check=True,
        )
        for src, target in [
            ("lib/wasm/wasm_exec.js", "wasm_exec.js"),
            ("LICENSE", "COPYING-go.txt"),
        ]:
            data = (gopath / src).read_bytes()
            if tag and (OUT / target).exists() and (OUT / target).read_bytes() != data:
                raise RuntimeError("Go runtime support files differ")
            (OUT / target).write_bytes(data)
    for name in ("engine.wasm", "deflate.wasm", "deflate27.wasm", "wasm_exec.js"):
        if (OUT / name).exists():
            b = (OUT / name).read_bytes()
            print(name, len(b), hashlib.sha256(b).hexdigest(), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--offline", action="store_true")
    p.add_argument("--only", choices=("both", "c", "go", "go27"), default="both")
    a = p.parse_args()
    build(a.offline, a.only)

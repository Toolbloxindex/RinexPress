"""Build the two optional historical gzip encoders in isolated, pinned Go modules."""

from __future__ import annotations

import argparse
import hashlib
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build"
CFG = ROOT / "tools/writers"
SRC = ROOT / "src/rinexpress"
LIBS = [
    ("go.mod", "1.17.11", "_parallel", "gzipParallel", "parallel"),
    ("writers20.mod", "1.20.4", "_kp20", "gzipK20", "kp20"),
]


def run(offline=False, platform="native", web=False):
    for out in ["go", "go-cache", "go-tmp", "web"]:
        (OUT / out).mkdir(exist_ok=True, parents=True)
    env = os.environ.copy()
    for key in ["GOARCH", "GOOS", "GOFLAGS", "GOROOT"]:
        env.pop(key, None)
    env.update(
        GOENV="off",
        GOTOOLCHAIN="local",
        GO111MODULE="on",
        GOWORK="off",
        GOPROXY="off" if offline else "https://proxy.golang.org",
        CGO_ENABLED="0",
        GOTELEMETRY="off",
        GOMODCACHE=str(OUT / "go/pkg/mod"),
        GOCACHE=str(OUT / "go-cache"),
        GOMAXPROCS="2",
        GOPATH=str(OUT / "go"),
        GOTMPDIR=str(OUT / "go-tmp"),
    )
    go = env.get("GO27", "go")
    if "go1.27.5 " not in subprocess.check_output([go, "version"], env=env, text=True):
        raise RuntimeError("Set GO27 to Go 1.27.5")
    for mod, ver, stem, key, wasm in LIBS:
        files = [CFG / mod, (CFG / mod).with_suffix(".sum")]
        before = [p.read_bytes() for p in files]
        opt = "-modfile=" + mod
        if not offline:
            subprocess.run(
                [
                    go,
                    "mod",
                    "download",
                    opt,
                    "github.com/klauspost/compress@v" + ver,
                    "github.com/klauspost/pgzip@v1.2.6",
                ],
                cwd=CFG,
                env=env,
                check=True,
            )
        local = dict(env, GOPROXY="off")
        subprocess.run([go, "mod", "verify", opt], cwd=CFG, env=local, check=True)
        if platform == "linux":
            local.update(GOOS="linux", GOARCH="amd64", GOAMD64="v1")
        suffix = ".exe" if os.name == "nt" and platform == "native" else ""
        binaries = [(SRC / (stem + suffix), local, "-s -w")]
        if web:
            we = dict(local, GOOS="js", GOARCH="wasm")
            binaries.append(
                (OUT / "web" / (wasm + ".wasm"), we, "-s -w -X main.export=" + key)
            )
        for target, config, flags in binaries:
            subprocess.run(
                [
                    go,
                    "build",
                    "-mod=readonly",
                    opt,
                    "-buildvcs=false",
                    "-trimpath",
                    "-ldflags",
                    flags,
                    "-o",
                    str(target),
                    ".",
                ],
                cwd=CFG,
                env=config,
                check=True,
            )
            data = target.read_bytes()
            print(target.name, len(data), hashlib.sha256(data).hexdigest(), flush=True)
        if before != [p.read_bytes() for p in files]:
            raise ValueError("Pinned Go module inputs changed")
        base = OUT / "go/pkg/mod/github.com/klauspost"
        for lib, version in [("compress", ver), ("pgzip", "1.2.6")]:
            name = lib + "@v" + version
            text = (base / name / "LICENSE").read_bytes()
            (OUT / "web" / ("COPYING-" + name + ".txt")).write_bytes(text)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--offline",
        action="store_true",
        help="Require both pinned modules to be present in build/go",
    )
    p.add_argument("--web", action="store_true", help="Also compile browser writers")
    p.add_argument("--platform", choices=("native", "linux"), default="native")
    a = p.parse_args()
    run(a.offline, a.platform, a.web)

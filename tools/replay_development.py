"""Fetch only the six named development inputs, then check exact output and size."""

import argparse
import gzip
import hashlib
import json
import os
import statistics
import subprocess
import sys
from pathlib import Path

from public_https import open_public as urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from rinexpress import core

STUDY = ROOT / "studies" / "development"


def read(name):
    return json.loads((STUDY / name).read_text(encoding="utf-8"))


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def replay(options):
    directory = options.cache
    directory.mkdir(exist_ok=True, parents=True)
    helper = core.FILE / ("_regzip.exe" if os.name == "nt" else "_regzip")
    reductions = []
    for src, ref in zip(read("inputs.json"), read("scores.json"), strict=True):
        url = src["url"]
        require(
            url.startswith("https://igs.bkg.bund.de/root_ftp/IGS/obs/2025/100/"),
            "unexpected URL",
        )
        name = url.split("/")[-1]
        path = directory / name
        if not path.exists():
            if options.offline:
                raise FileNotFoundError(path)
            with urlopen(url, timeout=60) as r:
                z = r.read(src["delivered_gzip"] + 1)
        else:
            z = path.read_bytes()
        require(
            hashlib.sha256(z).hexdigest() == src["source_sha256"],
            "download changed " + name,
        )
        if not path.exists():
            path.write_bytes(z)
        raw = gzip.decompress(z)
        require(
            hashlib.sha256(raw).hexdigest() == src["crx_sha256"],
            "payload changed " + name,
        )
        for k, r in ref["variants"].items():
            if k != "full" and not options.ablate:
                continue
            encoded = core.pack(raw, r["mode"])
            require(core.unpack(encoded) == raw, "decode mismatch " + name)
            require(len(encoded) == r["size"], "size mismatch " + name + " " + k)
        if helper.exists():
            rebuilt = subprocess.run(
                [helper], input=raw, stdout=subprocess.PIPE, timeout=60, check=True
            ).stdout
            require(z == rebuilt, "gzip recreation mismatch " + name)
        gain = 1 - ref["variants"]["full"]["size"] / ref["best"]
        reductions.append(gain)
        print(name[:9], f"{gain:.2%} smaller than best recorded comparator", flush=True)
    print(
        f"{len(reductions)} exact CRX round trips. Median size saving {statistics.median(reductions):.2%}."
    )
    print(
        "Gzip recreation verified"
        if helper.exists()
        else "Optional gzip recreation skipped"
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache", type=Path, default=ROOT / "cache" / "crx")
    p.add_argument("--offline", action="store_true")
    p.add_argument("--ablate", action="store_true")
    replay(p.parse_args())

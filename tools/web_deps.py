"""Fetch the pinned upstream release archives required for the local web build.

The browser artifact does not fetch files. Its deterministic build inputs live under build/web.
"""

import argparse
import hashlib
import io
import tarfile
from pathlib import Path

from public_https import open_public

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build" / "web"
ZSTD = "zstd-1.5.7"
ZLIB = "zlib-1.3.2"
SOURCE = {
    ZSTD: (
        "https://github.com/facebook/zstd/releases/download/v1.5.7/zstd-1.5.7.tar.gz",
        "eb33e51f49a15e023950cd7825ca74a4a2b43db8354825ac24fc1b7ee09e6fa3",
    ),
    ZLIB: (
        "https://zlib.net/fossils/zlib-1.3.2.tar.gz",
        "bb329a0a2cd0274d05519d61c667c062e06990d72e125ee2dfa8de64f0119d16",
    ),
}


def fetch(offline=False, only=None):
    OUT.mkdir(exist_ok=True, parents=True)
    for name, (url, digest) in SOURCE.items():
        if only is not None and name != only:
            continue
        p = OUT / (name + ".tar.gz")
        if not p.exists() and not offline:
            with open_public(url, timeout=60) as response:
                raw = response.read(5 * 1024 * 1024)
        else:
            raw = p.read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError(f"{name} release digest mismatch")
        if not p.exists():
            p.write_bytes(raw)
        count = 0
        with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as t:
            for m in t:
                if not m.isfile():
                    continue
                f = Path(m.name)
                keep = f.name == "LICENSE" and len(f.parts) == 2
                if f.suffix in (".c", ".h"):
                    if name == ZLIB and len(f.parts) == 2:
                        keep = True
                    if (
                        name == ZSTD
                        and f.parts[1] == "lib"
                        and (
                            len(f.parts) == 3
                            or f.parts[2] in ("common", "compress", "decompress")
                        )
                    ):
                        keep = True
                if not keep:
                    continue
                dst = (OUT / f).resolve()
                if not dst.is_relative_to((OUT / name).resolve()) or ".." in f.parts:
                    raise ValueError("Unexpected release layout")
                dst.parent.mkdir(exist_ok=True, parents=True)
                payload = t.extractfile(m).read()
                if not dst.is_file() or dst.read_bytes() != payload:
                    dst.write_bytes(payload)
                count += 1
        print(name, len(raw), digest, count, "build files")
        if count < 9 or not (OUT / name / "LICENSE").exists():
            raise ValueError("Missing build inputs or license")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--offline", action="store_true")
    fetch(p.parse_args().offline)

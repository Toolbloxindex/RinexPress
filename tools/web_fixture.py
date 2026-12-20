"""Produce a local artificial file and independent Python reference."""

import gzip
import subprocess
import sys
from pathlib import Path

from fixture import synthetic

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build/web"
sys.path.insert(0, str(ROOT / "src"))
from rinexpress import archive


def make():
    OUT.mkdir(exist_ok=True, parents=True)
    data = synthetic()
    blob = archive.encode(data)
    if archive.decode(blob) != data:
        raise ValueError("Synthetic example failed")
    (OUT / "sample.crx").write_bytes(data)
    (OUT / "sample.rxp").write_bytes(blob)
    long = synthetic(700, 10)
    header = bytes.fromhex("1f8b0800010203040003")
    source = archive._gzip(header, archive._deflate128(long), long)
    frame = archive.encode(source, gzip128=True)
    if frame[4] != 8 or archive.decode(frame) != source:
        raise ValueError("128 KiB dictionary sample failed")
    (OUT / "dictionary.gz").write_bytes(source)
    (OUT / "dictionary.rxp").write_bytes(frame)
    for level in (1, 6, 9):
        z = gzip.compress(data, compresslevel=level, mtime=0)
        (OUT / f"sample-{level}.gz").write_bytes(z)
        (OUT / f"sample-{level}.rxp").write_bytes(archive.encode(z))
    for kind, helper, args in [(2, archive.HELPER, []), (4, archive.HELPER27, ["5"])]:
        if not helper.is_file():
            continue
        z = subprocess.check_output([helper, *args], input=data)
        if kind == 4:
            z = z[:4] + b"\x00\x09\x6e\x88" + z[8:]
        encoded = archive.encode(z)
        if encoded[4] != kind or archive.decode(encoded) != z:
            raise ValueError("Go sample failed")
        (OUT / f"go-{kind}.gz").write_bytes(z)
        (OUT / f"go-{kind}.rxp").write_bytes(encoded)
    if archive.CLASSIC.is_file():
        long = data * 8
        header = bytes.fromhex("1f8b0800000000000003")
        gz = archive._gzip(header, archive._classic(long, 6), long)
        frame = archive.encode(gz)
        if frame[4] != 5 or archive.decode(frame) != gz:
            raise ValueError("Classic sample failed")
        (OUT / "classic.gz").write_bytes(gz)
        (OUT / "classic.rxp").write_bytes(frame)
    print("Synthetic self-test bytes", len(data), len(blob))


if __name__ == "__main__":
    make()

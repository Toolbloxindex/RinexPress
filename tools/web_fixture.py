"""Produce a local artificial file and independent Python reference."""

import gzip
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
    for level in (1, 6, 9):
        z = gzip.compress(data, compresslevel=level, mtime=0)
        (OUT / f"sample-{level}.gz").write_bytes(z)
        (OUT / f"sample-{level}.rxp").write_bytes(archive.encode(z))
    print("Synthetic self-test bytes", len(data), len(blob))


if __name__ == "__main__":
    make()

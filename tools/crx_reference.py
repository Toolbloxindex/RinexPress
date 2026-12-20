"""Build the independent CRX2RNX 4.1.0 utility for the optional format audit."""

import argparse
import hashlib
import io
import subprocess
import tarfile
from pathlib import Path

from public_https import open_public

PACKAGE = "https://files.pythonhosted.org/packages/21/85/1e4cab748ce31784fdd6fdbd1be103b3a43566162246f77a0a65f5e6be9c/hatanaka-2.8.1.tar.gz"
PACKAGE_HASH = "96c1abdcf7bb3bc010da8314db38b3f458120b254f866652f20ac1c929846907"
C_FILE = "hatanaka-2.8.1/rnxcmp/source/crx2rnx.c"
C_HASH = "9ef167d41f2ecdbb3a97cb4fc592f1b15f59aae88db0dc6f9a143f69afe79d32"
TARGET = Path(__file__).resolve().parents[1] / "build/diagnostics"


def verify(data, expected):
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("Reference checksum mismatch")


def build(archive=None):
    TARGET.mkdir(exist_ok=True, parents=True)
    if archive:
        data = archive.read_bytes()
    else:
        with open_public(PACKAGE, timeout=60) as response:
            data = response.read(1000001)
    verify(data, PACKAGE_HASH)
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as t:
        source = t.extractfile(C_FILE).read(500000)
    verify(source, C_HASH)
    c = TARGET / "crx2rnx.c"
    c.write_bytes(source)
    subprocess.run(
        ["cc", "-O2", "-Wall", "-o", str(TARGET / "crx2rnx"), str(c)], check=True
    )
    print("Built CRX2RNX 4.1.0 from pinned package", C_HASH)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive", type=Path, help="Local copy of hatanaka-2.8.1.tar.gz")
    build(p.parse_args().archive)

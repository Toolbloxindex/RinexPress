"""Read the pinned classic-only profile with a separately installed GNU gzip.

For this reproducibility trial only. Run from a locally trusted tools folder
with a locally trusted base library. Never run a command received with data.
"""

import argparse
import gzip
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

SYSTEM_GZIP = Path("/usr/bin/gzip")
GZIP_PIN = "2ba6fd35db5f0b5561e56b97124a08b067464b795e8e08278367f23dc539d549"
COPY_PIN = "e90f89bdfdff07c8723f2fe6c514389e9a5312e76811f1848fb12cdcba61bdb1"


def check(ok, label):
    if not ok:
        raise ValueError(label)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def installed():
    check(digest(SYSTEM_GZIP.read_bytes()) == GZIP_PIN, "Unexpected system gzip")
    version = subprocess.check_output(
        [str(SYSTEM_GZIP), "--version"], env={"LC_ALL": "C"}, timeout=10
    )
    check(version.splitlines()[0] == b"gzip 1.14", "GNU gzip version")
    return GZIP_PIN


def classic(archive, blob):
    frame = archive._parse(blob)
    check(
        frame.kind == archive.CLASSIC_GZIP and frame.level == 6,
        "Expected classic recipe",
    )
    raw = archive.decode(blob, payload_only=True)
    made = subprocess.run(
        [str(SYSTEM_GZIP), "-n", "-6", "-c"],
        input=raw,
        env={"LC_ALL": "C"},
        check=True,
        stdout=subprocess.PIPE,
        timeout=120,
    ).stdout
    check(made[:8] == b"\x1f\x8b\x08\x00" + bytes(4), "Unexpected GNU header")
    source = frame.header + made[10:]
    check(
        len(source) == frame.size and hashlib.sha256(source).digest() == frame.digest,
        "GNU source mismatch",
    )
    check(gzip.decompress(source) == raw, "GNU payload mismatch")
    return source


def main(args):
    check(
        sys.version_info[:2] >= (3, 14) and sys.flags.isolated and sys.flags.no_site,
        "Expected isolated Python 3.14+",
    )
    os.umask(0o077)
    installed()
    here = Path(__file__).resolve().parent
    library = args.library.resolve(strict=True)
    source = args.input.resolve(strict=True)
    for folder in (here, library):
        check(
            not folder.is_relative_to(source) and not source.is_relative_to(folder),
            "Use independent trusted software",
        )
    check(
        digest((here / "native_copy.py").read_bytes()) == COPY_PIN,
        "Copy command identity",
    )
    sys.path[:0] = [str(here), str(library)]
    import native_copy

    from rinexpress import archive

    check(Path(archive.__file__).resolve().is_relative_to(library), "Untrusted codec")
    check(archive.core._stdlib and archive.core.MODEL == 129, "Unexpected base library")

    class Reader:
        inspect = staticmethod(archive.inspect)

        @staticmethod
        def decode(blob):
            if archive.inspect(blob)["recipe"] == "gzip-classic-32k":
                return classic(archive, blob)
            return archive.decode(blob)

    return native_copy.restore(source, args.output, args.pin, Reader)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--library", required=True, type=Path)
    p.add_argument("input", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--pin", required=True)
    print(json.dumps(main(p.parse_args()), allow_nan=False))

"""Local command line for the experimental RinexPress archive format."""

import argparse
import json
import os
import sys
import tempfile
import time
from pathlib import Path

from . import __version__, archive, core


def read_limited(path: Path, limit: int) -> bytes:
    if not path.is_file():
        raise ValueError("Expected a regular input file")
    if path.stat().st_size > limit:
        raise ValueError("Input exceeds the size limit")
    with path.open("rb") as f:
        raw = f.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("Input exceeds the size limit")
    return raw


def save(path: Path, data: bytes):
    """Publish a verified file atomically with no clobbering or embedded filenames."""
    if path.exists() or path.is_symlink():
        raise FileExistsError("Output already exists. Choose a new name.")
    with tempfile.NamedTemporaryFile(
        dir=path.parent, delete=False, prefix=".rxp-", suffix=".part"
    ) as f:
        temp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            f.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        # Windows rename and POSIX link both fail on an existing destination.
        if os.name == "nt":
            os.rename(temp, path)
        else:
            os.link(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def parser():
    p = argparse.ArgumentParser(
        prog="rxp",
        description="Archive or verify one Compact RINEX observation file locally.",
    )
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="operation", required=True)
    for name, description in (
        (
            "pack",
            "Archive the original file and check every restored byte before writing.",
        ),
        ("unpack", "Restore the file under an explicit new name."),
        ("inspect", "Check the archive framing and show its recorded metadata."),
        ("verify", "Restore in memory and verify size and digest."),
    ):
        q = sub.add_parser(name, help=description, description=description)
        q.add_argument("input", type=Path)
        if name in ("pack", "unpack"):
            q.add_argument(
                "-o",
                "--output",
                type=Path,
                required=True,
                help="The output must not already exist.",
            )
            q.add_argument(
                "--payload-only",
                action="store_true",
                help="Use only the unwrapped CRX text. Discards the gzip envelope.",
            )
        if name == "pack":
            q.add_argument(
                "--gzip128",
                action="store_true",
                help="Try the experimental 128 KiB writer. Both ends must support recipe 8.",
            )
        if name == "verify":
            q.add_argument(
                "--against",
                type=Path,
                help="Additionally compare with an independent original file.",
            )
        q.add_argument(
            "--json", action="store_true", help="Print a machine-readable record."
        )
    return p


def run(a):
    t = time.perf_counter()
    op = a.operation
    if op == "pack":
        source = read_limited(a.input, archive.MAX_FILE)
        if a.gzip128 and a.payload_only:
            raise ValueError("The 128 KiB writer requires an exact original archive")
        blob = archive.encode(source, payload_only=a.payload_only, gzip128=a.gzip128)
        expected = (
            archive._inflate(source)
            if a.payload_only and source.startswith(archive.GZIP_MAGIC)
            else source
        )
        if archive.decode(blob) != expected:
            raise archive.ArchiveError("Verification failed before writing")
        report = archive.inspect(blob)
        save(a.output, blob)
        report.update(verified=True, payload_only=a.payload_only)
    else:
        blob = read_limited(a.input, archive.MAX_ARCHIVE)
        report = archive.inspect(blob)
        if op == "unpack":
            result = archive.decode(blob, payload_only=a.payload_only)
            save(a.output, result)
            report.update(
                verified=True,
                payload_only=a.payload_only,
                output_bytes=len(result),
                output_sha256=core.digest(result).hex(),
            )
        if op == "verify":
            content = archive.decode(blob)
            report["verified"] = True
            if a.against:
                if content != read_limited(a.against, archive.MAX_FILE):
                    raise archive.ArchiveError("Original differs from decoded bytes")
                report.update(original_compared=True)
    report.update(operation=op, seconds=round(time.perf_counter() - t, 6))
    return report


def main(argv=None):
    a = parser().parse_args(argv)
    try:
        r = run(a)
    except (OSError, ValueError, RuntimeError, core.zs.ZstdError) as e:
        print(f"rxp error: {e}", file=sys.stderr)
        return 2
    if a.json:
        print(json.dumps(r, sort_keys=True))
        return 0
    print(
        f"{r['format']}   {r['recipe']}   {r['original_bytes']:,} original bytes   {r['archive_bytes']:,} archived bytes"
    )
    if r["saving_fraction"] is not None:
        print(f"Space saved  {r['saving_fraction']:.2%}")
    print(f"SHA-256  {r.get('output_sha256', r['original_sha256'])}")
    if r.get("payload_only"):
        print("Verified CRX payload only. Gzip envelope excluded.")
    elif r.get("original_compared"):
        print("Byte-for-byte match with the supplied original.")
    elif r.get("verified"):
        print("Verified the restored file.")
    else:
        print("Checked the container. Use verify to decode and check the content.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

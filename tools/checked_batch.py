"""Prepare or restore a local RinexPress-copy-1 packet in a new directory.

Use trusted folders. Keep the originals. The default copies only original files.
Both endpoints must opt into compressed data with a verified receiver profile.
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import native_copy as packet

PROFILES = ("raw", "v05", "v06-128")


def installed_codec():
    sys.path.insert(0, str(ROOT / "src"))
    from rinexpress import archive

    packet.need(
        Path(archive.__file__).resolve() == ROOT / "src/rinexpress/archive.py"
        and archive.core.MODEL == 129
        and archive.DICTIONARY_GZIP == 8,
        "Expected the trusted local v0.6 candidate",
    )
    return archive


def approved(codec, recipe, allow128):
    return codec is not None and any(
        name == recipe and 0 <= kind <= (8 if allow128 else 7)
        for kind, name in codec.NAMES.items()
    )


def choose(data, codec, writer, allow128):
    """Only return a smaller archive after a complete original-byte comparison."""
    if codec is None or not data.startswith(codec.GZIP_MAGIC):
        return data, None, {"selection": "raw" if codec is None else "non_gzip"}
    # Keep every selected gzip recipe inside the companion browser's CRX limit.
    # ISIZE can only veto an attempt. A single valid member and full ordinary
    # decode are still mandatory. The native ceiling is below 2**32 bytes.
    if len(data) >= 18 and int.from_bytes(data[-4:], "little") > packet.MAX:
        return data, None, {"selection": "receiver_limit"}
    if writer:
        result = writer.pack(data)
        return (
            result.body,
            result.recipe if result.packed else None,
            {
                **result.evidence,
                "encoding_ns": result.encoding_ns,
                "verification_ns": result.verification_ns,
            },
        )
    start = time.perf_counter_ns()
    blob = codec.encode(data, mode=129, gzip128=allow128)
    encoded = time.perf_counter_ns()
    packet.need(codec.decode(blob) == data, "Sender verification failed")
    detail = {
        "selection": "ordinary",
        "encoding_ns": encoded - start,
        "verification_ns": time.perf_counter_ns() - encoded,
    }
    if len(blob) < len(data):
        return blob, codec.inspect(blob)["recipe"], detail
    return data, None, detail


def prepare(source, dest, codec, allow128, hint, details):
    start = time.perf_counter()
    writer = None
    if hint:
        from dispatch_codec import CheckedPacker

        writer = CheckedPacker(codec, "hinted", gzip128=allow128)
    names = sorted(p.name for p in source.iterdir())
    packet.unique(names)
    packet.new_output(source, dest)
    rows, trace = [], []
    for i, name in enumerate(names):
        data = packet.read(source / name, packet.MAX)
        saved, recipe, info = choose(data, codec, writer, allow128)
        if recipe is not None:
            packet.need(
                len(saved) < len(data) and approved(codec, recipe, allow128),
                "Unapproved archive",
            )
        else:
            packet.need(saved == data, "Changed original")
        packet.need(packet.read(source / name, packet.MAX) == data, "Source changed")
        kind = "rxp" if recipe is not None else "original"
        packet.write(dest / packet.obj(i, kind), saved)
        rows.append(
            {
                "name": name,
                "kind": kind,
                "bytes": len(data),
                "sha256": packet.sha(data),
                "stored": len(saved),
                "objectSHA256": packet.sha(saved),
                "recipe": recipe,
            }
        )
        if details:
            trace.append({"name": name, "recipe": recipe, **info})
    packet.need(sorted(p.name for p in source.iterdir()) == names, "Directory changed")
    index = (
        json.dumps(
            {"format": packet.FORM, "records": rows},
            separators=(",", ":"),
            allow_nan=False,
        )
        + "\n"
    ).encode("ascii")
    packet.need(len(index) <= packet.MAX_INDEX, "Index too large")
    digest = packet.sha(index)
    packet.write(dest / "index.json", index)
    packet.write(dest / "index.sha256", (digest + "\n").encode("ascii"))
    checked, _, overhead = packet.index_of(dest, digest)
    packet.need(checked == rows, "Written index differs")
    report = packet.result("prepare", rows, digest, overhead, start)
    if details:
        report["details"] = trace
    return report


def run(action, source, dest, *, peer="raw", pin=None, hint=False, details=False):
    packet.need(peer in PROFILES, "Unknown receiver profile")
    packet.need(action in ("prepare", "restore"), "Unknown command")
    packet.need(action == "prepare" or not (hint or details), "Sender options only")
    packet.need(
        not hint or peer != "raw", "Establish receiver support before using a hint"
    )
    packet.need((action == "restore") == (pin is not None), "Use --pin only on restore")
    packet.ordinary(source)
    packet.need(not source.is_junction(), "Choose an ordinary source directory")
    for tree in (ROOT / "src", ROOT / "tools"):
        for folder in (source.resolve(), dest.resolve()):
            packet.need(
                not tree.is_relative_to(folder) and not folder.is_relative_to(tree),
                "Separate trusted code and data",
            )
    codec = installed_codec() if peer != "raw" else None
    allow128 = peer == "v06-128"
    if action == "prepare":
        result = prepare(source, dest, codec, allow128, hint, details)
    else:
        rows, _, _ = packet.index_of(source, pin)
        for row in rows:
            if row["kind"] == "rxp":
                packet.need(
                    approved(codec, row["recipe"], allow128),
                    "Packet requires a compatible receiver profile",
                )
        result = packet.restore(source, dest, pin, codec)
    # index.sha256 is already inside packetBytes. Count the independently
    # delivered 64 ASCII characters once more against bare source bytes.
    return {
        **result,
        "peer": peer,
        "pinBytesExtra": 64,
        "netSavedBytesWithPin": result["savedBytes"] - 64,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "restore"))
    parser.add_argument("source", type=Path)
    parser.add_argument("dest", type=Path)
    parser.add_argument(
        "--peer",
        choices=PROFILES,
        default="raw",
        help="Agreed receiver capabilities, default raw",
    )
    parser.add_argument(
        "--pin", help="Independent SHA-256 index digest, required on restore"
    )
    parser.add_argument(
        "--hint",
        action="store_true",
        help="Try the previous verified writer during prepare",
    )
    parser.add_argument(
        "--details", action="store_true", help="Add per-file sender evidence to stdout"
    )
    args = parser.parse_args()
    if sys.version_info < (3, 12) or not sys.flags.isolated:
        parser.error("Use a trusted Python 3.12+ with -I for isolated imports")
    os.umask(0o077)
    try:
        report = run(**vars(args))
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        ImportError,
        AttributeError,
        RuntimeError,
    ) as error:
        parser.exit(
            2,
            f"Copy failed. Keep the originals. Any new output is incomplete.\n{error}\n",
        )
    print(json.dumps(report, allow_nan=False))


if __name__ == "__main__":
    main()

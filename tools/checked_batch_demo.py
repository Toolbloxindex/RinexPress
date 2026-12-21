"""Run seven artificial inputs through fresh local CLI processes in a new folder.

This is an interoperability and accounting example on an already installed host.
No site data, network transfers, package installation or change to codec defaults.
"""

import argparse
import hashlib
import io
import json
import os
import subprocess
import sys
import time
import zipfile
import zlib
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CASES = (
    ("direct", "raw", False),
    ("ordinary", "v06-128", False),
    ("hinted", "v06-128", True),
    ("legacy", "v05", True),
)
CLI = ROOT / "tools/checked_batch.py"


def need(ok, what):
    if not ok:
        raise ValueError(what)


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def series(directory, archive):
    from fixture import synthetic

    directory.mkdir()
    head = bytes.fromhex("1f8b0800010203040003")
    result = []
    for i, recipe in enumerate(["128k"] * 3 + ["zlib6"] * 2 + ["level0", "crx"]):
        raw = synthetic(700, 10, 135 + i)
        data = raw
        if recipe != "crx":
            body = (
                archive._deflate128(raw)
                if i < 3
                else archive._deflate(raw, 6 if i < 5 else 0)
            )
            data = archive._gzip(head, body, raw)
        name = f"R{i}-{recipe}.crx" + ("" if recipe == "crx" else ".gz")
        (directory / name).write_bytes(data)
        result.append({"name": name, "bytes": len(data), "sha256": digest(data)})
    return result


def inventory(codec):
    """Count a trusted full software inventory once. This inert ZIP never runs."""
    files = [
        CLI,
        ROOT / "tools/native_copy.py",
        ROOT / "tools/dispatch_codec.py",
        ROOT / "src/rinexpress/__init__.py",
        Path(codec.__file__),
        Path(codec.core.__file__),
        codec.core.FILE / ("_native.dll" if os.name == "nt" else "_native.so"),
        codec.CLASSIC,
        codec.HELPER,
        codec.HELPER27,
        codec.PARALLEL,
        codec.KP20,
    ]
    rows = []
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        for path in files:
            name = path.relative_to(ROOT).as_posix()
            data = path.read_bytes()
            rows.append({"name": name, "bytes": len(data), "sha256": digest(data)})
            archive.writestr(zipfile.ZipInfo(name), data, zipfile.ZIP_DEFLATED, 9)
    blob = buf.getvalue()
    return {"files": rows, "zipBytes": len(blob), "sha256": digest(blob)}


def invoke(*args):
    command = [sys.executable, "-I"]
    if sys.flags.no_site:
        command.append("-S")
    start = time.perf_counter_ns()
    run = subprocess.run([*command, CLI, *args], check=True, stdout=subprocess.PIPE)
    elapsed = time.perf_counter_ns() - start
    return {**json.loads(run.stdout), "process_ns": elapsed}


def snapshot(directory):
    return {p.name: digest(p.read_bytes()) for p in directory.iterdir()}


def demo(folder):
    sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools")]
    from rinexpress import archive

    folder.mkdir(mode=0o700)
    original = folder / "originals"
    sources = series(original, archive)
    report = {
        "utc": datetime.now(UTC).isoformat(),
        "platform": sys.platform,
        "python": sys.version.split()[0],
        "no_site": bool(sys.flags.no_site),
        "zlib": zlib.ZLIB_RUNTIME_VERSION,
        "zstd": getattr(archive.core.zs, "ZSTD_VERSION", None)
        or archive.core.zs.zstd_version_info,
        "tool_sha256": digest(Path(__file__).read_bytes()),
        "trusted_inventory": inventory(archive),
        "sources": sources,
        "runs": {},
    }
    expected = {s["name"]: s["sha256"] for s in sources}
    for key, peer, hint in CASES:
        packet, restored = folder / key, folder / (key + "-restored")
        options = ["--peer", peer] if peer != "raw" else []
        send = invoke(
            "prepare",
            original,
            packet,
            *options,
            *(["--hint"] if hint else []),
            "--details",
        )
        receive = invoke(
            "restore", packet, restored, *options, "--pin", send["indexSHA256"]
        )
        need(snapshot(original) == expected == snapshot(restored), "Content changed")
        need(
            send["packetBytes"] == sum(f.stat().st_size for f in packet.iterdir()),
            "Packet size differs",
        )
        records = json.loads((packet / "index.json").read_bytes())["records"]
        report["runs"][key] = {
            "send": send,
            "receive": receive,
            "object_bytes": [r["stored"] for r in records],
            "recovered_sha256": snapshot(restored),
        }
    need(
        snapshot(folder / "ordinary") == snapshot(folder / "hinted"),
        "Different packets",
    )
    verify(report)
    with (folder / "receipt.json").open("x", encoding="utf-8", newline="\n") as out:
        json.dump(report, out, indent=2, allow_nan=False)
        out.write("\n")
    return report


def verify(report):
    expected = {s["name"]: s["sha256"] for s in report["sources"]}
    raw = [s["bytes"] for s in report["sources"]]
    need(len(expected) == len(raw) == 7, "Wrong number of fixtures")
    bundle = report["trusted_inventory"]
    need(len(bundle["files"]) == 12 and bundle["zipBytes"] > 0, "Inventory mismatch")
    for key, peer, _ in CASES:
        trial = report["runs"][key]
        need(trial["recovered_sha256"] == expected, "Source digest mismatch")
        saved = trial["object_bytes"]
        flags = [b < a for a, b in zip(raw, saved, strict=True)]
        need(all(0 < b <= a for a, b in zip(raw, saved, strict=True)), "Size limit")
        expected_flags = [peer == "v06-128"] * 3 + [peer != "raw"] * 2 + [False] * 2
        need(flags == expected_flags, "Profile mismatch")
        tx, rx = trial["send"], trial["receive"]
        for side in (tx, rx):
            need(
                side["peer"] == peer
                and side["files"] == 7
                and side["indexSHA256"] == tx["indexSHA256"]
                and side["process_ns"] > 0
                and side["sourceBytes"] == sum(raw)
                and side["packetBytes"] == sum(saved) + side["metadataBytes"]
                and side["metadataBytes"] == tx["metadataBytes"]
                and side["packed"] == sum(flags)
                and side["originals"] == 7 - sum(flags)
                and side["savedBytes"] == sum(raw) - side["packetBytes"]
                and side["pinBytesExtra"] == 64
                and side["netSavedBytesWithPin"] == side["savedBytes"] - 64,
                "Accounting mismatch",
            )
        need([d["name"] for d in tx["details"]] == list(expected), "Wrong file order")
    runs = report["runs"]
    hinted = runs["hinted"]["send"]
    need(
        hinted["indexSHA256"] == runs["ordinary"]["send"]["indexSHA256"],
        "Index mismatch",
    )
    need(
        [d["selection"] for d in hinted["details"]]
        == ["cold", "hint", "hint", "fallback", "hint", "fallback", "non_gzip"],
        "Hint path mismatch",
    )
    need(
        [i for i, d in enumerate(hinted["details"]) if d.get("rejected")] == [3, 5],
        "Rejection mismatch",
    )
    return {
        key: {
            "net_saved_bytes": row["send"]["netSavedBytesWithPin"],
            "prepare_s": round(row["send"]["process_ns"] / 1e9, 4),
            "restore_s": round(row["receive"]["process_ns"] / 1e9, 4),
        }
        for key, row in runs.items()
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "path", type=Path, help="New directory, or receipt JSON with --check"
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Offline receipt checks, no binaries required",
    )
    args = parser.parse_args()
    if args.check:
        result = json.loads(args.path.read_bytes())
    else:
        need(
            sys.flags.isolated and sys.version_info >= (3, 12),
            "Use Python 3.12+ with -I",
        )
        result = demo(args.path.resolve())
    print(json.dumps(verify(result), indent=2))

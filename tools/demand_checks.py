"""Artificial mixed-packet tests for each independently pinned receiver profile."""

import copy
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from demand_package import (
    BRIDGE,
    SOFTWARE,
    inventory,
    local_archive,
    planned_mask,
)
from demand_package import verify as check_package
from fixture import synthetic
from native_copy import obj
from native_gzip import classic, installed
from native_link import ROOT, elapsed_cpu, invoke
from native_pacing import require, sha, store, verify
from receiver_checks import examples
from receiver_choice import ALL, BIT, inspect_packet, install_trusted

CHECKS = ROOT / "build/demand-controls.json"
BUILDER = ROOT / "tools/demand_package.py"


def package(packet, pin, dest, gnu=False):
    """Call the standalone sender and re-read all outputs as inert bytes."""
    command = [
        sys.executable,
        "-I",
        "-S",
        "-B",
        str(BUILDER),
        str(packet),
        str(dest),
        "--pin",
        pin,
    ]
    if gnu:
        command.append("--gnu")
    report = json.loads(subprocess.check_output(command, cwd=ROOT, timeout=240))
    names = SOFTWARE if gnu else SOFTWARE[:2]
    require({p.name for p in dest.iterdir()} == set(names), "Software objects")
    data = {name: (dest / name).read_bytes() for name in names}
    require(
        {k: sha(v) for k, v in data.items()} == report["files"],
        "Software output changed",
    )
    require(report["indexSHA256"] == pin and report["gnu"] == gnu, "Wrong package")
    return data, report


def restore_gnu(library, packet, dest, pin):
    command = [
        sys.executable,
        "-I",
        "-S",
        "-B",
        str(BRIDGE),
        "--library",
        str(library),
        str(packet),
        str(dest),
        "--pin",
        pin,
    ]
    return json.loads(subprocess.check_output(command, cwd=ROOT, timeout=240))


def install(where, mask, profile, catalog):
    check_package(profile, mask, catalog)
    return install_trusted(where, mask, ({mask: profile}, catalog))


def artificial(folder, cases):
    folder.mkdir()
    rows = []
    identities = {}
    for i, (label, src, blob) in enumerate(cases):
        record = {
            "name": f"test{i:02d}.crx.gz",
            "kind": "rxp",
            "bytes": len(src),
            "sha256": sha(src),
            "stored": len(blob),
            "objectSHA256": sha(blob),
            "recipe": label,
        }
        identities[record["name"]] = record["sha256"]
        rows.append(record)
        (folder / obj(i, "rxp")).write_bytes(blob)
    data = json.dumps({"format": "RinexPress-copy-1", "records": rows}).encode()
    digest = sha(data)
    (folder / "index.json").write_bytes(data)
    (folder / "index.sha256").write_text(digest + "\n", encoding="ascii")
    return digest, identities


def expect(error, call):
    try:
        call()
    except ValueError as exc:
        require(str(exc) == error, "Unexpected rejection")
        return error
    raise AssertionError("Invalid input accepted")


def test_gnu(root, archive, catalog, raw):
    binary = installed()
    header = bytes.fromhex("1f8b080879bfa2330003") + b"synthetic-original.crx\0"
    member = archive._gzip(header, archive._classic(raw, 6), raw)
    inner = archive.core.pack(raw, mode=129)
    blob = archive._frame(archive.CLASSIC_GZIP, 6, header, inner, member)
    packet = root / "classic"
    pin, identities = artificial(packet, [("gzip-classic-32k", member, blob)])
    data, report = package(packet, pin, root / "gnu-sender", True)
    require(report["mask"] == 0 and report["required"] == 1, "Incorrect GNU base")
    library = install(root / "gnu-local", 0, data["receiver.zip"], catalog)
    result = restore_gnu(library, packet, root / "gnu-restored", pin)
    require(result["indexSHA256"] == pin, "GNU identity")
    verify(root / "gnu-restored", identities)
    require(classic(archive, blob) == member, "GNU retained header")
    incorrect = member[:-1] + bytes([member[-1] ^ 1])
    wrong = archive._frame(archive.CLASSIC_GZIP, 6, header, inner, incorrect)
    failure = expect("GNU source mismatch", lambda: classic(archive, wrong))
    return {
        "gzip": binary,
        "original": sha(member),
        "crx": sha(raw),
        "mask": report["mask"],
        "software_bytes": report["bytes"],
        "header_bytes": len(header),
        "rejected": failure,
        "verified": True,
    }


def run():
    require(not CHECKS.exists(), "Use an empty controls path")
    started, cpu = time.monotonic(), elapsed_cpu()
    full = local_archive()
    catalog = inventory()
    raw = synthetic(epochs=240, satellites=4)
    members = list(examples(full, raw))
    records = []
    with tempfile.TemporaryDirectory(prefix="ondemand-controls-") as tmp:
        base = Path(tmp)
        for mask in range(ALL + 1):
            t, c = time.monotonic(), elapsed_cpu()
            chosen = [
                case
                for case in members
                if case[0] == "gzip-zlib" or BIT[case[0]] & mask
            ]
            packet = base / f"sample-{mask}"
            pin, identities = artificial(packet, chosen)
            data, report = package(packet, pin, base / f"sender-{mask}")
            require(
                report["mask"] == mask == report["required"]
                and report["bytes"] == catalog[str(mask)]["with_command_bytes"],
                "Unexpected mask or size",
            )
            local = install(base / f"local-{mask}", mask, data["receiver.zip"], catalog)
            target = base / f"out-{mask}"
            rec = invoke(local, "restore", packet, target, pin)
            require(
                rec["indexSHA256"] == pin and rec["files"] == 1 + mask.bit_count(),
                "Restoration",
            )
            verify(target, identities)
            records.append(
                {
                    "mask": mask,
                    "sha256": report["receiverSHA256"],
                    "software_bytes": report["bytes"],
                    "recipes": report["recipes"],
                    "files": rec["files"],
                    "verified": True,
                    "wall_s": time.monotonic() - t,
                    "cpu_s": elapsed_cpu() - c,
                }
            )
            if mask % 4 == 3:
                print("Verified", mask + 1, "profile mixtures", flush=True)
        changed = copy.deepcopy(catalog)
        changed[str(ALL)]["sha256"] = "0" * 64
        failures = [
            expect(
                "Profile identity",
                lambda: check_package(data["receiver.zip"], ALL, changed),
            ),
            expect(
                "Incorrect pinned index", lambda: inspect_packet(packet, "0" * 64, full)
            ),
            expect(
                "Only the installed classic substitution is supported",
                lambda: planned_mask(ALL, True),
            ),
            expect("Invalid writer mask", lambda: planned_mask(ALL + 1, False)),
        ]
        other = base / "extra"
        extra_pin, _ = artificial(other, members[:1])
        (other / "unknown").write_bytes(b"unexpected member")
        failures.append(
            expect("Unexpected object", lambda: inspect_packet(other, extra_pin, full))
        )
        src = packet / obj(0, "rxp")
        src.write_bytes(src.read_bytes()[:-1] + bytes([src.read_bytes()[-1] ^ 1]))
        failures.append(
            expect("Object hash", lambda: inspect_packet(packet, pin, full))
        )
        try:
            gnu = test_gnu(base, full, catalog, raw)
        except (ValueError, OSError, subprocess.SubprocessError) as err:
            gnu = {"verified": False, "error": type(err).__name__}
    result = {
        "masks": records,
        "rejected": failures,
        "gnu": gnu,
        "cpu_s": elapsed_cpu() - cpu,
        "wall_s": time.monotonic() - started,
    }
    store(CHECKS, result)
    print("All 32 selector combinations verified, GNU", gnu["verified"])

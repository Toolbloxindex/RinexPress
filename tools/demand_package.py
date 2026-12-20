"""Build the single historical receiver profile needed for a verified packet.

Use only the original local Linux build. The output is for byte accounting
and validation. Keep code separate from data and never install from a packet.
"""

import argparse
import copy
import io
import json
import os
import sys
import zipfile
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from native_copy import new_output, write
from native_link import ENGINE, ROOT, TOOL, TOOL_HASH, trusted
from native_pacing import require, sha
from receiver_choice import ALL, BIT, inspect_packet, members
from relay_package import BUNDLE, MEMBERS, SOURCE

CATALOG = ROOT / "studies/receiver/environment.json"
CATALOG_PIN = "6ab0db98d7b7d484be1964e1952110851df03d5c9817a23d40052a03775cacb1"
BRIDGE = ROOT / "tools/native_gzip.py"
BRIDGE_PIN = "c8e3a50139a4364323b1f9746050105b486a8c91c1a040e93262d1fdd8e0a37b"
SOFTWARE = ("receiver.zip", "native_copy.py", "native_gzip.py")


def inventory():
    data = CATALOG.read_bytes()
    require(sha(data) == CATALOG_PIN, "Catalog identity")
    obj = json.loads(data)
    require(obj["engine"] == ENGINE and obj["command"] == TOOL_HASH, "Catalog version")
    return obj["catalog"]


def verify(profile, mask, catalog):
    record = catalog[str(mask)]
    require(
        members(mask) == record["members"]
        and sha(profile) == record["sha256"]
        and len(profile) == record["zip_bytes"],
        "Profile identity",
    )


def subset(mask, catalog):
    """Rebuild this profile from pinned members only, preserving ZIP metadata."""
    receipt = trusted()
    choices = members(mask)
    original = BUNDLE.read_bytes()
    require(sha(original) == ENGINE, "Full ZIP identity")
    target = io.BytesIO()
    with (
        zipfile.ZipFile(io.BytesIO(original)) as src,
        zipfile.ZipFile(target, "w") as dst,
    ):
        require(
            src.namelist() == ["rinexpress/" + name for name in MEMBERS],
            "Original members",
        )
        for name in choices:
            item = src.getinfo("rinexpress/" + name)
            value = src.read(item)
            require(sha(value) == receipt["files"][name]["sha256"], "Member pin")
            dst.writestr(
                copy.copy(item),
                value,
                compress_type=zipfile.ZIP_DEFLATED,
                compresslevel=9,
            )
    result = target.getvalue()
    verify(result, mask, catalog)
    return result


def planned_mask(labels_mask, gnu):
    members(labels_mask)
    if gnu:
        require(
            labels_mask == BIT["gzip-classic-32k"],
            "Only the installed classic substitution is supported",
        )
        return 0
    return labels_mask


def software(profile, gnu=False):
    command = TOOL.read_bytes()
    require(sha(command) == TOOL_HASH, "Command pin")
    files = {"receiver.zip": profile, "native_copy.py": command}
    if gnu:
        bridge = BRIDGE.read_bytes()
        require(sha(bridge) == BRIDGE_PIN, "Bridge pin")
        files["native_gzip.py"] = bridge
    return files


def full():
    profile = BUNDLE.read_bytes()
    require(sha(profile) == ENGINE, "Full ZIP identity")
    return software(profile)


def local_archive():
    trusted()
    sys.path.insert(0, str(ROOT / "src"))
    from rinexpress import archive

    require(
        Path(archive.__file__).resolve().parent == SOURCE, "Expected trusted library"
    )
    return archive


def build(packet, pin, dest, gnu=False):
    require(
        sys.platform == "linux" and sys.version_info[:2] >= (3, 14),
        "Use Linux Python 3.14+ with the measured native build",
    )
    os.umask(0o077)
    for folder in (SOURCE, TOOL.parent, BUNDLE.parent):
        require(
            not packet.resolve().is_relative_to(folder)
            and not folder.is_relative_to(packet.resolve())
            and not dest.resolve().is_relative_to(folder),
            "Separate packet, build inputs and trusted code",
        )
    archive = local_archive()
    catalog = inventory()
    needed, labels = inspect_packet(packet, pin, archive)
    mask = planned_mask(needed, gnu)
    profile = subset(mask, catalog)
    files = software(profile, gnu)
    new_output(packet, dest)
    for name, value in files.items():
        write(dest / name, value)
    return {
        "recipes": labels,
        "required": needed,
        "mask": mask,
        "gnu": gnu,
        "members": members(mask),
        "indexSHA256": pin,
        "receiverSHA256": sha(profile),
        "bytes": sum(len(b) for b in files.values()),
        "files": {k: sha(v) for k, v in files.items()},
        "fullBytes": catalog[str(ALL)]["with_command_bytes"],
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("packet", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--pin", required=True)
    p.add_argument(
        "--gnu",
        action="store_true",
        help="Charge the fixed GNU gzip bridge instead of the classic helper",
    )
    args = p.parse_args()
    require(sys.flags.isolated and sys.flags.no_site, "Run with python3 -I -S -B")
    try:
        print(
            json.dumps(
                build(args.packet, args.pin, args.output, args.gnu), allow_nan=False
            )
        )
    except (ValueError, OSError, KeyError, TypeError, ImportError) as error:
        p.error(str(error))

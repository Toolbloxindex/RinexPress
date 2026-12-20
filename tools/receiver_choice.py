"""Build trusted Linux decoder variants from the same pinned local software.

No packet supplies executable names or paths. No received code is installed.
Only the five-bit mask inferred from already verified recipe labels varies.
"""

import copy
import io
import zipfile

from native_copy import MAX, index_of, obj, read
from native_link import ENGINE, TOOL, trusted
from native_pacing import require, sha
from relay_package import BUNDLE, MEMBERS, PROGRAMS

FAMILIES = {
    "gzip-classic-32k": "_classic.so",
    "gzip-go-1.26.12": "_regzip",
    "gzip-go-1.27.5": "_regzip27",
    "gzip-parallel-1m": "_parallel",
    "gzip-kp-1.20.4": "_kp20",
}
BIT = {k: 1 << i for i, k in enumerate(FAMILIES)}
BUILTIN = ("compact-rinex", "gzip-zlib", "stored")
ALL = (1 << len(FAMILIES)) - 1


def mask_for(recipes):
    result = 0
    for name in recipes:
        if name in BUILTIN:
            continue
        require(name in BIT, "Unknown writer family")
        result |= BIT[name]
    return result


def members(mask):
    require(type(mask) is int and 0 <= mask <= ALL, "Invalid writer mask")
    optional = {name for recipe, name in FAMILIES.items() if mask & BIT[recipe]}
    return [k for k in MEMBERS if k in optional or k not in FAMILIES.values()]


def inspect_packet(packet, index_sha256, archive):
    rows, _, _ = index_of(packet, index_sha256)
    labels = set()
    for i, r in enumerate(rows):
        value = read(packet / obj(i, r["kind"]), MAX)
        require(sha(value) == r["objectSHA256"], "Object hash")
        if r["kind"] == "rxp":
            info = archive.inspect(value)
            require(info["recipe"] == r["recipe"], "Object recipe")
            require(
                info["original_bytes"] == r["bytes"]
                and info["original_sha256"] == r["sha256"],
                "Object identity",
            )
            labels.add(info["recipe"])
    return mask_for(labels), sorted(labels)


def catalog():
    """Enumerate all subsets from trusted files and require exact full recovery."""
    receipt = trusted()
    raw = BUNDLE.read_bytes()
    require(sha(raw) == ENGINE, "Software pin")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        records = {a.filename: (a, z.read(a)) for a in z.infolist()}
    require(list(records) == ["rinexpress/" + k for k in MEMBERS], "Software inventory")
    for k in MEMBERS:
        require(
            sha(records["rinexpress/" + k][1]) == receipt["files"][k]["sha256"],
            "Member pin",
        )
    variants, summary = {}, {}
    for mask in range(ALL + 1):
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w") as package:
            for name in members(mask):
                info, value = records["rinexpress/" + name]
                package.writestr(
                    copy.copy(info),
                    value,
                    compress_type=zipfile.ZIP_DEFLATED,
                    compresslevel=9,
                )
        blob = output.getvalue()
        variants[mask] = blob
        summary[str(mask)] = {
            "zip_bytes": len(blob),
            "with_command_bytes": len(blob) + TOOL.stat().st_size,
            "sha256": sha(blob),
            "members": members(mask),
        }
    require(variants[ALL] == raw, "The complete package changed")
    return variants, summary


def install_trusted(destination, mask, inventory):
    """Expand only a prebuilt local variant whose every file matches the pinned full ZIP."""
    variants, expected = inventory
    blob = variants[mask]
    require(sha(blob) == expected[str(mask)]["sha256"], "Local software changed")
    receipt = trusted()
    destination.mkdir(mode=0o700)
    library = destination / "rinexpress"
    library.mkdir(mode=0o700)
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        require(
            z.namelist() == ["rinexpress/" + k for k in members(mask)],
            "Unexpected member",
        )
        for name in members(mask):
            content = z.read("rinexpress/" + name)
            require(sha(content) == receipt["files"][name]["sha256"], "Software member")
            out = library / name
            with out.open("xb") as f:
                f.write(content)
            if name in PROGRAMS:
                out.chmod(0o700)
            require(out.read_bytes() == content, "Local library read-back")
    return destination

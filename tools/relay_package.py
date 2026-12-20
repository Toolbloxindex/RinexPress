"""Create a reproducible local Linux receiver and validate every extracted member.

For measurement only. A compatible runtime and system libraries must already exist.
The binary bundle is retained in the ignored build directory and is not distributed.
"""

import importlib
import importlib.util
import io
import json
import sys
import tempfile
import zipfile
from pathlib import Path

from fetch import ROOT, sha, write
from relay_select import require

SOURCE = ROOT / "src/rinexpress"
FOLDER = ROOT / "build/relay-native"
BUNDLE = FOLDER / "receiver.zip"
RECEIPT = FOLDER / "receiver.json"
PROGRAMS = ("_regzip", "_regzip27", "_parallel", "_kp20")
MEMBERS = (
    "__init__.py",
    "__main__.py",
    "archive.py",
    "core.py",
    "_native.so",
    "_classic.so",
    *PROGRAMS,
)


def assemble():
    body = io.BytesIO()
    files = {}
    with zipfile.ZipFile(body, "w") as archive:
        for name in MEMBERS:
            item = zipfile.ZipInfo(
                "rinexpress/" + name, date_time=(1980, 1, 1, 0, 0, 0)
            )
            item.create_system = 3
            item.external_attr = (0o100755 if name in PROGRAMS else 0o100644) << 16
            data = (SOURCE / name).read_bytes()
            files[name] = {"sha256": sha(data), "bytes": len(data)}
            archive.writestr(
                item, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9
            )
    blob = body.getvalue()
    return blob, {"sha256": sha(blob), "bytes": len(blob), "files": files}


def verified():
    details = json.loads(RECEIPT.read_bytes())
    require(
        sha(BUNDLE.read_bytes()) == details["sha256"]
        and BUNDLE.stat().st_size == details["bytes"],
        "Bundle changed",
    )
    require(list(details["files"]) == list(MEMBERS), "Unexpected member set")
    for name in MEMBERS:
        require(
            details["files"][name]["sha256"] == sha((SOURCE / name).read_bytes()),
            "Source changed",
        )
    return details


def unpack(dest, expected, alias):
    # Every name is locally fixed. Import only the pinned code in this trial.
    blob = BUNDLE.read_bytes()
    require(sha(blob) == expected["sha256"], "Package digest")
    package = dest / "rinexpress"
    package.mkdir()
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        require(
            archive.namelist() == ["rinexpress/" + name for name in MEMBERS],
            "Unexpected path",
        )
        for name in MEMBERS:
            data = archive.read("rinexpress/" + name)
            require(sha(data) == expected["files"][name]["sha256"], "Member digest")
            path = package / name
            path.write_bytes(data)
            if name in PROGRAMS:
                path.chmod(0o755)
            require(
                sha(path.read_bytes()) == expected["files"][name]["sha256"],
                "Extraction changed",
            )
    require(alias not in sys.modules, "Package alias already used")
    spec = importlib.util.spec_from_file_location(
        alias, package / "__init__.py", submodule_search_locations=[str(package)]
    )
    mod = importlib.util.module_from_spec(spec)
    sys.modules[alias] = mod
    spec.loader.exec_module(mod)
    receiver = importlib.import_module(alias + ".archive")
    require(
        Path(receiver.__file__).resolve().is_relative_to(dest)
        and receiver.core.MODEL == 129,
        "Receiver path",
    )
    receiver.core.library()
    return receiver


def build():
    require(
        sys.platform == "linux" and sys.version_info[:2] == (3, 14),
        "Use CPython 3.14 on Linux",
    )
    FOLDER.mkdir(exist_ok=True, parents=True)
    data, details = assemble()
    BUNDLE.write_bytes(data)
    write(RECEIPT, details)
    verified()
    with tempfile.TemporaryDirectory(prefix="relay-verify-") as tmp:
        codec = unpack(Path(tmp), details, "relay_synthetic")
        raw = b"Test receiver packaging\n" * 900
        require(codec.decode(codec.encode(raw)) == raw, "Receiver smoke")
    print("Verified", len(MEMBERS), "members", len(data), "bytes", sha(data))


if __name__ == "__main__":
    build()

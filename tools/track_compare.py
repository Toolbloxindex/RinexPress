"""Run the registered natural-order trial with an isolated pre-130 encoder."""

import argparse
import importlib
import json
import subprocess
import sys
from pathlib import Path

from fetch import ROOT, sha
from rival_compare import launch, smoke
from track_fetch import audit, study
from track_select import OUT, require

BEFORE = ROOT / "build/pre130/legacy"
SOURCE = {
    "__init__.py": "d1a6ef271d53fe9516804d50be9f6b36b844172e1880e979c92a74b7480373c0",
    "core.py": "8cf6a7b01cc978d19d4002495642bf44e1edb1db0916fc3474e722dff3b54e8a",
    "archive.py": "fc5c90204513f2c16b5a5a231b10809a51f50cdc55d36e5d906b9361ae1a84fd",
    "codec.c": "e431f01f0907c7396f47ffc93bfe21bb5722eec9dbf2899d1ce37bef0c34288d",
}
ORIGINAL = "98bf1fba68baf18f46838ff19d723c416d8070cd"


def build(older=None):
    BEFORE.mkdir(exist_ok=True, parents=True)
    for name, pin in SOURCE.items():
        local = "src/rinexpress/" + name
        if older:
            raw = (older / local).read_bytes()
        else:
            raw = subprocess.check_output(
                ["git", "-C", str(ROOT), "show", ORIGINAL + ":" + local]
            )
        raw = raw.replace(b"\r\n", b"\n")
        require(sha(raw) == pin, "Unexpected legacy code")
        (BEFORE / name).write_bytes(raw)
    subprocess.run(
        [
            "cc",
            "-std=c99",
            "-O3",
            "-march=native",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-fPIC",
            "-shared",
            str(BEFORE / "codec.c"),
            "-o",
            str(BEFORE / "_native.so"),
        ],
        check=True,
    )
    print("Pre-130 binary", sha((BEFORE / "_native.so").read_bytes()))


def legacy():
    for name, pin in SOURCE.items():
        require(sha((BEFORE / name).read_bytes()) == pin, "Changed pre-130 code")
    sys.path.insert(0, str(BEFORE.parent))
    old = importlib.import_module("legacy.archive")
    require(
        Path(old.__file__).resolve().is_relative_to(BEFORE)
        and old.core.NATIVE_VERSION == 3
        and old.core.MODEL == 129,
        "Legacy import",
    )
    old.core.library()
    return old


def main(args):
    if args.prepare:
        build(args.legacy_source)
        legacy()
        return
    if args.smoke:
        return smoke(legacy=legacy)
    rows = json.loads((OUT / "inputs.json").read_bytes())
    audit(rows, check_files=True)
    loader = study()
    queue = [(r["id"], r, loader.path(r), False) for r in rows if "problem" not in r]
    artifacts = {
        file.name: sha(file.read_bytes())
        for file in (
            OUT / "inputs.json",
            OUT / "selection.json",
            OUT / "plan.json",
            Path(__file__),
            ROOT / "tools/track_select.py",
            ROOT / "tools/track_fetch.py",
        )
    }
    artifacts["legacy"] = SOURCE | {
        "_native.so": sha((BEFORE / "_native.so").read_bytes()),
        "commit": ORIGINAL,
    }
    launch("tracks", queue, args.jobs, 4, artifacts, legacy=legacy)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--prepare", action="store_true", help="Compile the pre-130 text encoder"
    )
    p.add_argument(
        "--legacy-source",
        type=Path,
        help="Local directory at the original 98bf1fb commit",
    )
    p.add_argument("--smoke", action="store_true")
    p.add_argument("--jobs", type=int, default=2)
    main(p.parse_args())

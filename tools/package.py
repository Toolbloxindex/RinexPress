"""Assemble the main branch, offline application and pinned study history."""

import argparse
import hashlib
import io
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "build" / "web"
REF = "refs/heads/main"
STUDY_REFS = {
    "refs/heads/evidence-checked": "7e6f23996bf0510865b7abb7d21b090ce761acef",
    "refs/heads/evidence-dispatch": "99d1bd6fee5640c0502da03ecffae7de0c308604",
    "refs/heads/evidence-quarter": "41319289e3e503e6fe3f21aa5e9c57d5af7a2cea",
    "refs/heads/evidence-demand": "5ca61fcc72f6fcafd9b35ff5ec13f92b38e5d19c",
    "refs/heads/evidence-high-rate": "adae69628e411377386fa851026b6b908b9b7b90",
    "refs/heads/evidence-natural": "ef7c0d5156e6c712068f67a6ed01b1bcb13b29e6",
}


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def collect():
    commit = git("rev-parse", REF).strip()
    if git("rev-parse", "HEAD").strip() != commit:
        raise ValueError("Build from main or its exact revision")
    if git("status", "--porcelain", "--untracked-files=no").strip():
        raise ValueError("Commit or remove tracked edits before packaging")
    subprocess.run(
        [
            sys.executable,
            "-B",
            "tools/verify_evidence.py",
            "--node",
            "--demo",
            WEB / "RinexPress.html",
        ],
        cwd=ROOT,
        check=True,
    )
    files = {}
    raw = git("archive", "--format=zip", commit.decode("ascii"))
    with zipfile.ZipFile(io.BytesIO(raw)) as tree:
        for record in tree.infolist():
            if record.is_dir():
                continue
            if (record.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError(record.filename)
            files[record.filename] = tree.read(record)
    for name in ("sample.crx", "sample-6.rxp", "dictionary.gz", "dictionary.rxp"):
        files["build/web/" + name] = (WEB / name).read_bytes()
    files["RinexPress.html"] = (WEB / "RinexPress.html").read_bytes()
    files["REVISION"] = commit + b"\n"
    for name, revision in STUDY_REFS.items():
        if git("rev-parse", name).decode("ascii").strip() != revision:
            raise RuntimeError(
                f"Pin study branch {name} at {revision} before packaging"
            )
    files["History.bundle"] = git(
        "-c", "pack.threads=1", "bundle", "create", "-", REF, *STUDY_REFS
    )
    if git("rev-parse", REF).strip() != commit:
        raise RuntimeError("Branch moved during export")
    files["MANIFEST.sha256"] = "".join(
        f"{sha(content)}  {name}\n" for name, content in sorted(files.items())
    ).encode("utf-8")
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    out = args.out.resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.suffix.lower() != ".zip":
        parser.error("Use a .zip destination")
    files = collect()
    with tempfile.TemporaryDirectory(dir=out.parent) as folder:
        tmp = Path(folder) / "stage.zip"
        with zipfile.ZipFile(tmp, "w") as archive:
            for name, content in sorted(files.items()):
                entry = zipfile.ZipInfo("RinexPress/" + name)
                entry.create_system = 3
                entry.external_attr = 0o100644 << 16
                archive.writestr(
                    entry, content, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9
                )
        with zipfile.ZipFile(tmp) as archive:
            if archive.testzip() is not None:
                raise RuntimeError("Incomplete package")
        os.replace(tmp, out)
    print(out.name, out.stat().st_size, sha(out.read_bytes()))


if __name__ == "__main__":
    main()

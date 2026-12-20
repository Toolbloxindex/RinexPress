"""Inspect only failed reference encodings. Keep amended baselines out of the locked test."""

import argparse
import gzip
import json
import re
import subprocess
import tempfile
from pathlib import Path

from compare import (
    REFERENCES,
    SECONDARY,
    check,
    expire,
    generic,
    measure,
    signal,
    specialist,
    timed,
)
from fetch import OUT, ROOT, path, sha, write
from normalize import expand


def run(item, processed, profile_only=False):
    data = path(item).read_bytes()
    check(
        sha(data) == item["source_sha256"] == processed["input_sha256"],
        "Incorrect source bytes",
    )
    raw = gzip.decompress(data)
    outcome = {
        "id": item["id"],
        "site": item["site"],
        "cohort": item["cohort"],
        "source_sha256": item["source_sha256"],
    }
    with tempfile.TemporaryDirectory() as working:
        d = Path(working)
        src = d / "incoming.crx"
        src.write_bytes(raw)
        p = subprocess.run(
            [str(REFERENCES / "rnx2srnx"), str(src), str(d / "trial.srnx")],
            check=False,
            capture_output=True,
            timeout=119,
        )
        m = re.search(
            rb"bad satellite id[^\n]{1,65}\(([GRECSIJB][ 0-9][0-9])\)", p.stderr
        )
        outcome["cause"] = "satellite_id" if m else "other"
        outcome["example"] = m[1].decode("ascii") if m else None
        outcome["status"] = p.returncode
        try:
            (body, counts), t = timed(lambda: expand(raw))
        except ValueError as exc:
            outcome["normalization_issue"] = str(exc)
            return outcome
        outcome["conversion"] = counts
        outcome["conversion_time"] = t
        if profile_only:
            return outcome
        normal = d / "expanded.rnx"
        normal.write_bytes(body)
        results = outcome["methods"] = {}
        results["srnx"], _ = specialist(REFERENCES, d, normal, "default")
        results["scan"], coded = specialist(REFERENCES, d, normal, "scan")
        if coded is not None:
            b = coded.read_bytes()
            for k in SECONDARY:
                results["scan_" + k] = measure(coded, b, d, *generic(k))
        outcome["pairable"] = all(r["verified"] for r in results.values())
    return outcome


def main(profile):
    signal.signal(signal.SIGALRM, expire)
    dest = ROOT / "cache" / ("probe-issues" if profile else "alternative-issues")
    dest.mkdir(exist_ok=True, parents=True)
    study = ROOT / "cache/scores-transfer"
    for r in json.loads((OUT / "inputs.json").read_bytes()):
        name = f"{r['id']:03d}.json"
        p = study / name
        if not p.exists() or (dest / name).exists():
            continue
        row = json.loads(p.read_bytes())
        if row["paired"]:
            continue
        outcome = run(r, row, profile)
        write(dest / name, outcome)
        print(
            r["site"],
            outcome.get("example"),
            outcome.get("conversion", {}).get("normalized"),
            outcome.get("normalization_issue", ""),
            outcome.get("pairable", ""),
            flush=True,
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--profile-only", action="store_true")
    main(p.parse_args().profile_only)

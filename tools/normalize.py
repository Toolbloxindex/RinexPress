"""Independent CRX2RNX conversion plus a narrow satellite-identifier normalization.

Never used to score the registered raw-CRX comparison. No source files are edited.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

from crx_reference import TARGET
from fetch import sha

SAT = re.compile(rb"^[GRECJSI][ 0-9][0-9]")


def normalize(expanded):
    """Normalize a one-digit PRN only inside a counted RINEX 3/4 observation block."""
    head, found, body = expanded.partition(b"END OF HEADER")
    if not found or not head.lstrip().startswith((b"3.", b"4.")):
        raise ValueError("Unsupported RINEX header")
    suffix, nl, body = body.partition(b"\n")
    if not nl:
        raise ValueError("Missing header line ending")
    lines = body.splitlines(keepends=True)
    total = epochs = adjusted = events = 0
    expected = 0
    obs = False
    names = set()
    for j, line in enumerate(lines):
        if not expected:
            if not line.strip():
                continue
            if line[:1] != b">" or len(line) < 35:
                raise ValueError("Expected epoch record")
            flag = int(line[31:32])
            if flag not in (0, 1, 2, 3, 4, 5, 6):
                raise ValueError("Unrecognized epoch flag")
            expected = int(line[32:35])
            if expected < 0:
                raise ValueError("Negative epoch count")
            obs = flag in (0, 1, 6)
            epochs += int(obs)
            events += int(not obs)
            names = set()
            continue
        expected -= 1
        if not obs:
            continue
        if not SAT.match(line):
            raise ValueError("Unexpected observation line")
        if line[1:2] == b" ":
            line = line[:1] + b"0" + line[2:]
            lines[j] = line
            adjusted += 1
        if line[:3] in names:
            raise ValueError("Duplicate satellite inside epoch")
        names.add(line[:3])
        total += 1
    if expected or not epochs:
        raise ValueError("Incomplete observation epoch")
    result = head + found + suffix + nl + b"".join(lines)
    return result, {
        "epochs": epochs,
        "events": events,
        "satellite_lines": total,
        "normalized": adjusted,
        "original_rinex_sha256": sha(expanded),
        "normalized_rinex_sha256": sha(result),
    }


def expand(raw, program=TARGET / "crx2rnx"):
    p = subprocess.run(
        [str(Path(program).resolve())],
        check=False,
        input=raw,
        capture_output=True,
        timeout=119,
    )
    if p.returncode != 0:
        raise ValueError(f"CRX2RNX exit {p.returncode}")
    body, counts = normalize(p.stdout)
    counts["diagnostic_bytes"] = len(p.stderr)
    return body, counts

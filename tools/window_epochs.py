"""Audit the end of each original quarter using independent RINEX expansion."""

import argparse
import gzip
import json
import re
import subprocess
import time
from datetime import datetime
from pathlib import Path

from crx_reference import TARGET
from fetch import ROOT, sha, write
from fixture import synthetic
from normalize import expand
from relay_fetch import audit, study
from relay_select import OUT as TRIAL
from relay_select import require

OUT = ROOT / "studies/window"
TICKS = 10_000_000


def timestamp(line, start):
    year, month, day, hour, minute, seconds = line[1:30].split()
    before = datetime(*map(int, (year, month, day, hour, minute)))
    delta = (before - start).days * 86400 + (before - start).seconds
    m = re.fullmatch(rb"([0-9]{1,2})\.([0-9]{1,7})", seconds)
    if m is None or int(m[1]) >= 60:
        raise ValueError("Unrecognized fractional seconds")
    return (delta + int(m[1])) * TICKS + int(m[2].ljust(7, b"0"))


def observation_bounds(expanded, date, slot):
    """Use event flags 0 and 1 with satellites. Skip events and cycle slips."""
    start = datetime.strptime(date + slot, "%Y%j%H%M")
    head, found, text = expanded.partition(b"END OF HEADER")
    if not found or not head.lstrip().startswith((b"3.", b"4.")):
        raise ValueError("RINEX header")
    _, nl, body = text.partition(b"\n")
    if not nl:
        raise ValueError("Truncated header")
    times = []
    remaining = 0
    for line in body.splitlines():
        if remaining:
            remaining -= 1
            continue
        if not line.strip():
            continue
        if line[:1] != b">" or len(line) < 35:
            raise ValueError("Missing epoch")
        flag = int(line[31:32])
        remaining = int(line[32:35])
        if flag not in range(7) or remaining < 0:
            raise ValueError("Unrecognized flag or count")
        if flag not in (0, 1) or remaining == 0:
            continue
        offset = timestamp(line, start)
        if not 0 <= offset < 900 * TICKS:
            return {"issue": "outside_slot"}
        if times and offset <= times[-1]:
            return {"issue": "nonmonotone"}
        times.append(offset)
    if remaining:
        raise ValueError("Truncated final epoch")
    if not times:
        return {"issue": "no_observations"}
    return {
        "count": len(times),
        "first_ticks": times[0],
        "last_ticks": times[-1],
        "complete_grid": times == list(range(0, 900 * TICKS, TICKS)),
    }


def check_source(row, src):
    blob = src.read_bytes()
    require(sha(blob) == row["source_sha256"], "Original changed")
    raw = gzip.decompress(blob)
    require(sha(raw) == row["crx_sha256"], "Original CRX changed")
    result = {k: row[k] for k in ("id", "source_sha256", "crx_sha256")}
    try:
        body, stats = expand(raw)
    except (ValueError, subprocess.TimeoutExpired) as e:
        return result | {"issue": "expansion_" + type(e).__name__}
    result["expansion"] = stats
    try:
        return result | observation_bounds(body, row["group"], row["slot"])
    except (ValueError, OverflowError) as e:
        return result | {"issue": "timestamp_" + type(e).__name__}


def smoke():
    data = synthetic(epochs=30, satellites=4).replace(b"     3.0", b"3.0     ", 1)
    expanded, _ = expand(data)
    expected = {
        "count": 30,
        "first_ticks": 0,
        "last_ticks": 870 * TICKS,
        "complete_grid": False,
    }
    require(
        observation_bounds(expanded, "2026004", "0000") == expected,
        "Wrong synthetic observations",
    )
    print("Verified 30 artificial epochs with a 30-second closing delay.")


def main(dest):
    from compare import cpu

    meta = json.loads((TRIAL / "host.json").read_bytes())
    binary = sha((TARGET / "crx2rnx").read_bytes())
    require(meta["artifacts"]["crx2rnx"] == binary, "Different converter")
    entries = json.loads((TRIAL / "inputs.json").read_bytes())
    audit(entries)
    rows = [r for r in entries if r["role"] == "main"]
    loader = study()
    require(len(rows) == 512, "Incomplete quarter-hours")
    require(not dest.exists(), "Use a new receipt path")
    started, c = time.monotonic(), cpu()
    stamps = []
    for r in rows:
        stamps.append(check_source(r, loader.path(r)))
        if len(stamps) % 64 == 0:
            print(len(stamps), "checked", flush=True)
    stats = {
        "converter_sha256": binary,
        "host_fingerprint": meta["fingerprint"],
        "ticks_per_second": TICKS,
        "observations": stamps,
        "cpu_s": cpu() - c,
        "wall_s": time.monotonic() - started,
    }
    write(dest, stats)
    print("Wrote independent epoch checks. CPU", stats["cpu_s"], "s.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT / "epochs.json")
    p.add_argument("--smoke", action="store_true")
    args = p.parse_args()
    if args.smoke:
        smoke()
    else:
        main(args.out)

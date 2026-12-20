"""Local paired ablation on the initial archive only. No inputs from replication."""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import sys
import time
from pathlib import Path
from statistics import median

from fixture import synthetic

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from rinexpress import archive, core


def sha(b):
    return hashlib.sha256(b).hexdigest()


def require(x):
    if not x:
        raise ValueError("Ablation identity check failed")


def trial(raw, i, modes=(127, 128)):
    row = {}
    for mode in modes if i % 2 == 0 else modes[::-1]:
        info = {}
        before = time.process_time()
        blob = archive.encode(raw, mode=mode, stats=info)
        mid = time.process_time()
        back = archive.decode(blob)
        after = time.process_time()
        require(back == raw)
        suffix = str(mode)
        row["bytes" + suffix] = len(blob)
        row["archive_sha256_" + suffix] = sha(blob)
        row["encode_cpu_" + suffix] = mid - before
        row["decode_cpu_" + suffix] = after - mid
        row["zero_calls_" + suffix] = info["profile"][4 + 3 * 9]
        row["suffix_" + suffix] = info["suffix"]
        row["symbols_" + suffix] = info["symbols"]
        row["layout_" + suffix] = info["layout"]
    row["gain"] = 1 - row["bytes" + str(modes[1])] / row["bytes" + str(modes[0])]
    return row


def zero_rows(raw):
    lines = raw.splitlines(keepends=True)
    count = 0
    for i, record in enumerate(lines):
        parts = record.rstrip(b"\n").split(b" ")
        if len(parts) not in (8, 9) or not all(
            field.removeprefix(b"3&").lstrip(b"-").isdigit() for field in parts[:8]
        ):
            continue
        count += 1
        for k in range(4):
            parts[k] = b"3&0" if parts[k].startswith(b"3&") else b"0"
        lines[i] = b" ".join(parts) + b"\n"
    require(count == 4 * 240)
    return b"".join(lines)


def save(path, data):
    path.write_bytes((json.dumps(data, indent=2, allow_nan=False) + "\n").encode())


def main(a):
    t0 = time.monotonic()
    a.out.mkdir(exist_ok=True, parents=True)
    inputs = json.loads((a.study / "inputs.json").read_bytes())[:96]
    require(len(inputs) == 96 and all(r["cohort"] == "BKG-daily" for r in inputs))
    measurements = [
        json.loads(line)
        for line in (a.study / "measurements.jsonl").read_bytes().splitlines()[:96]
    ]
    rng = synthetic()
    control = trial(rng, 0)
    padded = trial(zero_rows(rng), 1)
    require(
        control["bytes127"] == control["bytes128"]
        and control["zero_calls_128"] == 0
        and padded["zero_calls_128"] > 0
    )
    save(a.out / "controls.json", {"complete": control, "artificial_zeros": padded})
    print(
        "Artificial zero tracks",
        padded["gain"],
        "complete tracks",
        control["gain"],
        flush=True,
    )
    sites = []
    for r, m in zip(inputs, measurements, strict=True):
        require(r["source_sha256"] == m["input_sha256"] and r["id"] == m["id"])
        z = (a.cache / r["url"].split("/")[-1]).read_bytes()
        require(sha(z) == r["source_sha256"])
        x = gzip.decompress(z)
        require(sha(x) == r["crx_sha256"])
        row = {k: r[k] for k in ("id", "site", "group", "receiver")}
        row.update(trial(x, r["id"]))
        del z, x
        row["reference"] = (
            min(
                [r["published_bytes"]]
                + [
                    v["size"]
                    for k, v in m["methods"].items()
                    if k
                    not in (
                        "rxp",
                        "delivery",
                        "basic",
                        "no_common",
                        "no_linear",
                        "no_layout",
                    )
                    and v["verified"]
                ]
            )
            if m["paired"]
            else None
        )
        row["previous_bytes"] = m["methods"]["rxp"]["size"]
        row["same_frame"] = (
            m["methods"]["rxp"]["rxp_sha256"] == row["archive_sha256_127"]
        )
        sites.append(row)
        if len(sites) % 8 == 0:
            stream = io.StringIO(newline="")
            w = csv.DictWriter(stream, fieldnames=list(row), lineterminator="\n")
            w.writeheader()
            w.writerows(sites)
            (a.out / "by_site.csv").write_bytes(stream.getvalue().encode())
            print(
                len(sites),
                "verified",
                round(time.monotonic() - t0, 2),
                "seconds",
                flush=True,
            )
    targets = {"LICC", "GOP6"}
    chosen = [q for q in sites if q["site"] in targets]
    remaining = [q for q in sites if q["site"] not in targets]
    require(len(chosen) == 2 and len(remaining) == 94)
    delta = sum(q["bytes127"] - q["bytes128"] for q in remaining)
    worst = min(remaining, key=lambda q: q["gain"])
    out = {
        "n": len(sites),
        "targets": {
            q["site"]: [q["bytes127"], q["bytes128"], q["reference"], q["gain"]]
            for q in chosen
        },
        "other_saved": delta,
        "other_larger": [q["site"] for q in remaining if q["gain"] < 0],
        "other_improved": [q["site"] for q in remaining if q["gain"] > 0],
        "other_worst": [worst["site"], worst["gain"]],
        "other_median_gain": median(q["gain"] for q in remaining),
        "previously_identical": sum(q["same_frame"] for q in sites),
        "median_cpu_ratio": median(
            q["encode_cpu_128"] / q["encode_cpu_127"] for q in sites
        ),
        "total_cpu_s": sum(
            q[op + "_cpu_" + mode]
            for op in ("encode", "decode")
            for mode in ("127", "128")
            for q in sites
        ),
        "wall_s": time.monotonic() - t0,
        "codec_src_sha256": sha((core.FILE / "codec.c").read_bytes()),
        "pass": min(q["gain"] for q in chosen) >= 0.15
        and delta >= 0
        and worst["gain"] >= -0.01
        and padded["gain"] > 0,
    }
    save(a.out / "summary.json", out)
    print(out, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache", type=Path, default=ROOT / "cache/transfer")
    p.add_argument("--study", type=Path, default=ROOT / "studies/transfer")
    p.add_argument("--out", type=Path, default=ROOT / "build/sparse-zero")
    main(p.parse_args())

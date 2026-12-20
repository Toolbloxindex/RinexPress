"""Space-padded satellite ID ablation, post-study cases and controls."""

import argparse
import csv
import gzip
import io
import json
import time
from pathlib import Path
from statistics import median

from zero_dev import ROOT, require, save, sha, synthetic, trial


def run(a):
    t0 = time.monotonic()
    a.out.mkdir(exist_ok=True, parents=True)
    inputs = json.loads((a.study / "inputs.json").read_bytes())
    require(len(inputs) == 156 and inputs[0]["cohort"] == "BKG-daily")
    targets = {"GOP7", "JPRE", "LCK4", "MSSA", "DRDN", "GOPE"}
    matched = synthetic()
    spaced = matched.replace(b"G01G02G03G04", b"G 1G 2G 3G 4")
    require(spaced != matched)
    control = trial(matched, 0, (128, 129))
    padded = trial(spaced, 1, (128, 129))
    require(control["bytes128"] == control["bytes129"])
    save(a.out / "controls.json", {"ordinary": control, "padded": padded})
    print("Ordinary", control["gain"], "space-padded", padded["gain"], flush=True)
    data = []
    for r in inputs:
        z = (a.cache / r["url"].split("/")[-1]).read_bytes()
        require(sha(z) == r["source_sha256"])
        x = gzip.decompress(z)
        require(sha(x) == r["crx_sha256"])
        row = {k: r[k] for k in ("id", "site", "group", "receiver")}
        row.update(trial(x, r["id"], (128, 129)))
        del z, x
        is_case = r["site"] in targets
        row.update(is_case=is_case, reference=None, v_vs_reference=None)
        if is_case:
            diag = json.loads((a.issues / f"{r['id']:03d}.json").read_bytes())
            require(
                diag["source_sha256"] == r["source_sha256"]
                and diag["pairable"]
                and diag["conversion"]["normalized"] > 0
            )
            ref = min(v["size"] for v in diag["methods"].values() if v["verified"])
            row["reference"] = ref
            row["v_vs_reference"] = 1 - row["bytes129"] / ref
        data.append(row)
        if len(data) % 8 == 0 or len(data) == 156:
            stream = io.StringIO(newline="")
            w = csv.DictWriter(stream, fieldnames=list(row), lineterminator="\n")
            w.writeheader()
            w.writerows(data)
            (a.out / "by_site.csv").write_bytes(stream.getvalue().encode())
            print(
                len(data),
                "verified",
                round(time.monotonic() - t0, 2),
                "seconds",
                flush=True,
            )
    affected = [r for r in data if r["is_case"]]
    others = [r for r in data if not r["is_case"]]
    require(len(affected) == 6 and len(others) == 150)
    reduction = median(r["gain"] for r in affected)
    wins = sum(r["v_vs_reference"] > 0 for r in affected)
    saved = sum(r["bytes128"] - r["bytes129"] for r in others)
    summary = {
        "n": len(data),
        "targets": {
            r["site"]: [
                r["bytes128"],
                r["bytes129"],
                r["reference"],
                r["v_vs_reference"],
            ]
            for r in affected
        },
        "median_reduction": reduction,
        "wins": wins,
        "other_saved": saved,
        "other_changed": [r["site"] for r in others if r["gain"] != 0],
        "total_cpu_s": sum(
            r[op + "_cpu_" + mode]
            for op in ("encode", "decode")
            for mode in ("128", "129")
            for r in data
        ),
        "wall_s": time.monotonic() - t0,
        "codec_src_sha256": sha((ROOT / "src/rinexpress/codec.c").read_bytes()),
        "pass": reduction >= 0.2
        and wins >= 4
        and saved >= 0
        and min(r["gain"] for r in affected) > 0,
    }
    save(a.out / "summary.json", summary)
    print(summary, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache", type=Path, default=ROOT / "cache/transfer")
    p.add_argument("--study", type=Path, default=ROOT / "studies/transfer")
    p.add_argument("--issues", type=Path, default=ROOT / "cache/alternative-issues")
    p.add_argument("--out", type=Path, default=ROOT / "build/space-ids")
    run(p.parse_args())

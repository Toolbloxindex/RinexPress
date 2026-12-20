"""Post hoc reference diagnostic. No recalculation of any registered score."""

import argparse
import gzip
import json
import re
import subprocess
import tempfile
import time
from collections import Counter
from pathlib import Path

from crx_reference import TARGET
from fetch import ROOT, sha, write
from history_select import OUT
from normalize import expand
from replication_analysis import demand

BIN = ROOT / "build/reference"
VALUE = re.compile(
    rb"^\s+(\S+):\s+([-0-9]+)\(lli='([^']+)',ssi='([^']+)'\) vs "
    rb"([-0-9]+)\(lli='([^']+)',ssi='([^']+)'\)"
)


def describe(lines):
    categories, signals = Counter(), Counter()
    for line in lines:
        match = VALUE.match(line)
        if match:
            name, a, l1, s1, b, l2, s2 = match.groups()
            signals[name.decode("ascii", "replace")] += 1
            if a != b:
                categories["changed_number"] += 1
                if b"0" in (a, b):
                    categories["zero_on_one_side"] += 1
            if l1 != l2:
                categories["changed_lli"] += 1
            if s1 != s2:
                categories["changed_ssi"] += 1
            continue
        if b"obs differ" in line:
            categories["observation_groups"] += 1
        elif b"clock_offset" in line:
            categories["clock"] += 1
        elif b"only in file" in line:
            categories["presence"] += 1
        else:
            categories["other"] += 1
    return {"lines": len(lines), "features": dict(categories), "signals": dict(signals)}


def run(folder, command, *args):
    response = subprocess.run(
        [str(BIN / command), *args],
        cwd=folder,
        capture_output=True,
        timeout=120,
        check=False,
    )
    result = {
        "status": response.returncode,
        "error_lines": len(response.stderr.splitlines()),
    }
    if command == "rnxcmp":
        result.update(describe(response.stdout.splitlines()))
    else:
        demand(response.returncode == 0, "Encoder or decoder refused reference replay")
    return result


def compare(row):
    source = (ROOT / "cache/history" / row["url"].rsplit("/", 1)[1]).read_bytes()
    plain = gzip.decompress(source)
    demand(
        sha(source) == row["source_sha256"] and sha(plain) == row["crx_sha256"],
        "Source identity",
    )
    expanded, counts = expand(plain)
    with tempfile.TemporaryDirectory(prefix="history-diagnostic-") as tmp:
        folder = Path(tmp)
        (folder / "original.crx").write_bytes(plain)
        (folder / "expanded.rnx").write_bytes(expanded)
        result = {
            "site": row["site"],
            "id": row["id"],
            "original_sha256": sha(source),
            "conversion": counts,
            "original_vs_expanded": run(
                folder, "rnxcmp", "--full", "original.crx", "expanded.rnx"
            ),
        }
        for tag in ("original.crx", "expanded.rnx"):
            coded = tag + ".srnx"
            restored = tag + ".decoded.rnx"
            result[tag] = {
                "encode": run(folder, "rnx2srnx", tag, coded),
                "decode": run(folder, "srnx2rnx", coded, restored),
                "self": run(folder, "rnxcmp", "--full", tag, tag),
                "vs_encoded": run(folder, "rnxcmp", "--full", tag, coded),
                "vs_restored": run(folder, "rnxcmp", "--full", tag, restored),
            }
    return result


def main(args):
    from compare import cpu

    t0, c0 = time.perf_counter(), cpu()
    inputs = json.loads((OUT / "inputs.json").read_bytes())
    original = {
        r["site"]: r
        for r in map(json.loads, (OUT / "measurements.jsonl").read_bytes().splitlines())
    }
    case = next(r for r in inputs if r["site"] == "NRMD")
    control = next(
        r
        for r in inputs
        if r["group"] == case["group"] and original[r["site"]]["paired"]
    )
    host = json.loads((OUT / "host.json").read_bytes())
    for name in ("rnx2srnx", "srnx2rnx", "rnxcmp", "crx2rnx"):
        folder = TARGET if name == "crx2rnx" else BIN
        demand(sha((folder / name).read_bytes()) == host["artifacts"][name], "Binary")
    rows = [compare(r) for r in (case, control)]
    demand(not args.out.exists(), "Use a fresh output")
    write(
        args.out,
        {
            "post_hoc": True,
            "cases": rows,
            "cpu_s": cpu() - c0,
            "wall_s": time.perf_counter() - t0,
        },
    )
    for r in rows:
        print(r["site"], r["original.crx"]["vs_encoded"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT / "dissent.json")
    main(p.parse_args())

"""Separate, post hoc duplicate-label diagnosis of the sole unpaired reference.

The diagnostic copy of the expanded header is artificial. It never replaces
the original, is never scored, and carries no claim about signal semantics.
"""

import argparse
import gzip
import json
import re
import tempfile
import time
from collections import Counter
from decimal import Decimal
from pathlib import Path

from fetch import ROOT, sha, write
from history_dissent import BIN, OUT, run
from normalize import expand
from replication_analysis import demand


def labels(text):
    codes = {}
    system = None
    for line in text.split(b"END OF HEADER", 1)[0].splitlines():
        if line[60:].startswith(b"SYS / # / OBS TYPES"):
            if line[:1].strip():
                system = line[:1].decode("ascii")
                codes[system] = []
            if system:
                codes[system].extend(line[7:60].decode("ascii").split())
    return codes


def unique_aliases(body):
    header, separator, data = body.partition(b"END OF HEADER")
    before = labels(body)["J"]
    after = before.copy()
    lines = header.splitlines(keepends=True)
    for k in ("C1C", "L1C", "S1C"):
        demand(
            before.count(k) == 2 and k[:2] + "S" not in before, "Expected duplicates"
        )
        idx = len(before) - 1 - before[::-1].index(k)
        after[idx] = k[:2] + "S"
    start = next(
        i
        for i, line in enumerate(lines)
        if line[:1] == b"J" and line[60:].startswith(b"SYS / # / OBS TYPES")
    )
    for n, (a, b) in enumerate(zip(before, after, strict=True)):
        if a != b:
            i, j = start + n // 13, 7 + 4 * (n % 13)
            line = lines[i]
            demand(line[j : j + 3] == a.encode(), "Unexpected layout")
            lines[i] = line[:j] + b.encode() + line[j + 3 :]
    result = b"".join(lines) + separator + data
    demand(labels(result)["J"] == after, "Relabeling changed structure")
    demand(
        sum(a != b for a, b in zip(body, result, strict=True)) == 3, "Unexpected edits"
    )
    return result


def value(slot):
    number = slot[:14].strip()
    return (Decimal(number.decode("ascii")) if number else None, slot[14:])


def selected_fields(body, numeric=False):
    names = labels(body).get("J", [])
    slots = [j for j, k in enumerate(names) if re.fullmatch(r"[CLS]1[CS]", k)]
    records = {}
    epoch = None
    for line in body.split(b"END OF HEADER", 1)[1].splitlines()[1:]:
        if line.startswith(b">"):
            epoch = tuple(line[1:30].split()) if line[31:32] in (b"0", b"1") else None
            if epoch and numeric:
                # Expanded and decoded text can pad dates and times differently.
                epoch = tuple(Decimal(part.decode("ascii")) for part in epoch)
        elif epoch and re.fullmatch(rb"J[0-9]{2}", line[:3]):
            key = epoch, line[:3]
            demand(key not in records, "Repeated satellite in epoch")
            padded = line[3:].ljust(16 * len(names), b" ")
            records[key] = tuple(value(padded[16 * j : 16 * (j + 1)]) for j in slots)
    return [names[k] for k in slots], records


def verify_fields(body, result, numeric=False):
    names, source = selected_fields(body, numeric)
    after, restored = selected_fields(result, numeric)
    common = set(source) & set(restored)
    report = {
        "source_names": names,
        "decoded_names": after,
        "source_satellite_epochs": len(source),
        "restored_satellite_epochs": len(restored),
        "common_satellite_epochs": len(common),
    }
    if after != names:
        return report
    report["different_per_position"] = [
        sum(source[k][j] != restored[k][j] for k in common) for j in range(len(names))
    ]
    report["nonempty_per_position"] = [
        sum(source[k][j][0] is not None for k in source) for j in range(len(names))
    ]
    return report


def diagnose(folder, body, tag, numeric):
    text = tag + ".rnx"
    coded = tag + ".srnx"
    decoded = tag + "-decoded.rnx"
    (folder / text).write_bytes(body)
    run(folder, "rnx2srnx", text, coded)
    run(folder, "srnx2rnx", coded, decoded)
    return {
        "source_rinex_sha256": sha(body),
        "self": run(folder, "rnxcmp", "--full", text, text),
        "vs_coded": run(folder, "rnxcmp", "--full", text, coded),
        "vs_decoded": run(folder, "rnxcmp", "--full", text, decoded),
        "ordered_slots": verify_fields(body, (folder / decoded).read_bytes(), numeric),
    }


def main(dest, numeric=False):
    from compare import cpu

    begin, c = time.perf_counter(), cpu()
    inputs = json.loads((OUT / "inputs.json").read_bytes())
    host = json.loads((OUT / "host.json").read_bytes())
    for name in ("rnx2srnx", "srnx2rnx", "rnxcmp"):
        demand(sha((BIN / name).read_bytes()) == host["artifacts"][name], "Binary")
    duplicates = {}
    candidate = None
    for r in inputs:
        source = ROOT / "cache/history" / r["url"].rsplit("/", 1)[1]
        with gzip.open(source, "rb") as f:
            prefix = f.read(128_000)
        demand(b"END OF HEADER" in prefix, "Short header read")
        for constellation, codes in labels(prefix).items():
            repeat = {k: v for k, v in Counter(codes).items() if v > 1}
            if repeat:
                duplicates.setdefault(r["site"], {})[constellation] = repeat
        if r["site"] == "NRMD":
            data = source.read_bytes()
            demand(sha(data) == r["source_sha256"], "Unexpected source")
            candidate, _ = expand(gzip.decompress(data))
    with tempfile.TemporaryDirectory(prefix="duplicate-diagnostic-") as tmp:
        folder = Path(tmp)
        original = diagnose(folder, candidate, "original", numeric)
        artificial = diagnose(folder, unique_aliases(candidate), "unique", numeric)
    result = {
        "post_hoc": True,
        "site": "NRMD",
        "headers": len(inputs),
        "repeated_labels": duplicates,
        "expanded": original,
        "artificial_unique": artificial,
        "cpu_s": cpu() - c,
        "wall_s": time.perf_counter() - begin,
    }
    if numeric:
        result["timestamp_comparison"] = "numeric"
    demand(not dest.exists(), "Use a fresh destination")
    write(dest, result)
    print("Headers with duplicates", len(duplicates))
    for group in (original, artificial):
        print(group["vs_coded"]["status"], group["ordered_slots"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT / "duplicates.json")
    p.add_argument("--numeric", action="store_true")
    args = p.parse_args()
    main(args.out, args.numeric)

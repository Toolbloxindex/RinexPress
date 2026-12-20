"""Cross-read actual Windows mode 130 archives on the precommitted track subset."""

import argparse
import gzip
import json
import sys
import time
from pathlib import Path

from fetch import ROOT, sha, write
from rival_stats import read_records
from track_select import OUT, require

DEST = ROOT / "build/exchange-tracks"
SCORES = ROOT / "cache/scores-tracks"


def picks(inputs):
    selected = {}
    for row in inputs:
        if row["exposure"] == "temporal":
            key = ("temporal", row["site"])
        elif row["category"] in ("ordinary", "mixed"):
            key = (row["category"], row["cohort"])
        else:
            continue
        selected.setdefault(key, row["id"])
    return list(selected.values())


def expected(inputs, entries):
    by_id = {r["id"]: r for r in entries}
    output = []
    for i in picks(inputs):
        row = inputs[i]
        require(row["id"] == i and "problem" not in row, "Missing exchange case")
        item = {k: row[k] for k in ("id", "site", "source_sha256", "crx_sha256")}
        for name in ("arc_delivery", "arc"):
            m = by_id[i]["methods"][name]
            item[name] = m["sha256"]
            item[name + "_bytes"] = m["size"]
        output.append(item)
    return output


def main(args):
    sys.path.insert(0, str(ROOT / "src"))
    from rinexpress import archive

    inputs = json.loads((OUT / "inputs.json").read_bytes())
    _, entries = read_records(
        args.scores, "tracks", [r["id"] for r in inputs if "problem" not in r]
    )
    cases = expected(inputs, entries)
    DEST.mkdir(exist_ok=True, parents=True)
    t, c = time.monotonic(), time.process_time()
    for rec in cases:
        row = inputs[rec["id"]]
        data = (ROOT / "cache/tracks" / row["url"].rsplit("/", 1)[1]).read_bytes()
        raw = gzip.decompress(data)
        require(
            sha(data) == rec["source_sha256"] and sha(raw) == rec["crx_sha256"],
            "Source mismatch",
        )
        for tag, value in (("arc_delivery", data), ("arc", raw)):
            path = DEST / f"{rec['id']:03d}-{tag}.rxp"
            if args.restore:
                blob = path.read_bytes()
                require(
                    blob == archive.encode(value, mode=130), "Regeneration mismatch"
                )
            else:
                blob = archive.encode(value, mode=130)
                path.write_bytes(blob)
            require(
                sha(blob) == rec[tag] and len(blob) == rec[tag + "_bytes"],
                "Archive mismatch",
            )
            require(
                archive.decode(blob) == value
                and archive.decode(blob, payload_only=True) == raw,
                "Decode mismatch",
            )
        print("Verified", rec["id"], rec["site"], flush=True)
    result = {
        "platform": sys.platform,
        "restored": args.restore,
        "records": cases,
        "seconds": time.monotonic() - t,
        "cpu_s": time.process_time() - c,
    }
    write(DEST / ("restore.json" if args.restore else "generate.json"), result)
    print(len(cases), "pairs", result["seconds"], "wall s")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--scores", type=Path, default=SCORES)
    p.add_argument("--restore", action="store_true")
    main(p.parse_args())

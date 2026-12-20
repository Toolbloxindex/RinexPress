"""Check and summarize the optional v0.2 timing repeat. Reads existing measurements."""

import argparse
import json
from statistics import median

from fetch import OUT, ROOT, write

DEST = OUT / "timing"
KEYS = ("rxp", "delivery", "srnx", "scan")


def check(ok):
    if not ok:
        raise ValueError("Timing receipts disagree with main study")


def summarize(items, prior):
    paired = [r for r in items if r["paired"]]
    result = {
        "sites": len(items),
        "paired": len(paired),
        "total_worker_s": sum(r["total_wall_s"] for r in items),
    }
    inputs = json.loads((OUT / "inputs.json").read_bytes())
    for k in KEYS:
        for stage in ("encode", "decode"):
            stamp = [r["methods"][k][stage] for r in paired]
            before = [prior[r["id"]]["methods"][k][stage] for r in paired]
            crx = [inputs[r["id"]]["crx_bytes"] for r in paired]
            result[k + "_" + stage] = {
                "median_cpu_s": median(t["cpu_s"] for t in stamp),
                "median_wall_s": median(t["wall_s"] for t in stamp),
                "median_wall_MBps_crx": median(
                    1e-6 * n / t["wall_s"] for n, t in zip(crx, stamp, strict=True)
                ),
                "median_repeated_cpu_ratio": median(
                    y["cpu_s"] / x["cpu_s"] for x, y in zip(before, stamp, strict=True)
                ),
                "median_repeated_wall_ratio": median(
                    y["wall_s"] / x["wall_s"]
                    for x, y in zip(before, stamp, strict=True)
                ),
            }
    return result


def main(save):
    data = ROOT / "cache/scores-timing" if save else DEST
    primary = json.loads((OUT / "host.json").read_bytes())
    host = json.loads((data / "host.json").read_bytes())
    check(
        host["mode"] == "timing"
        and host["jobs"] == 1
        and host["artifacts"] == primary["artifacts"]
    )
    old = [
        json.loads(line)
        for line in (OUT / "measurements.jsonl").read_bytes().splitlines()
    ]
    expected = [i for i in range(96) if i % 8 in (0, 5)]
    if save:
        entries = [
            json.loads((data / f"{idx:03d}.json").read_bytes()) for idx in expected
        ]
    else:
        entries = [
            json.loads(line)
            for line in (data / "measurements.jsonl").read_bytes().splitlines()
        ]
    check([r["id"] for r in entries] == expected)
    for r in entries:
        x = old[r["id"]]
        check(r["fingerprint"] == host["fingerprint"])
        for field in ("site", "input_sha256", "paired"):
            check(r[field] == x[field])
        for k in KEYS:
            for field in ("size", "verified", "rxp_sha256", "recipe"):
                check(r["methods"][k].get(field) == x["methods"][k].get(field))
    stats = summarize(entries, old)
    if save:
        DEST.mkdir(exist_ok=True, parents=True)
        write(DEST / "host.json", host)
        write(DEST / "summary.json", stats)
        receipts = "".join(
            json.dumps(r, separators=(",", ":"), allow_nan=False) + "\n"
            for r in entries
        )
        (DEST / "measurements.jsonl").write_bytes(receipts.encode())
    else:
        check(stats == json.loads((DEST / "summary.json").read_bytes()))
    print(
        "Identical RXP digests, reference sizes and verification statuses on",
        len(entries),
        "stations",
    )
    print("Paired", stats["paired"], "records")
    for k in ["rxp_encode", "rxp_decode", "scan_encode", "scan_decode"]:
        print(
            k,
            round(stats[k]["median_cpu_s"], 3),
            "s CPU",
            round(stats[k]["median_wall_MBps_crx"], 2),
            "MB/s wall",
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--save", action="store_true")
    main(p.parse_args().save)

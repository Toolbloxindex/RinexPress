"""Recompute the post-study sensitivity check without changing the registered results."""

import argparse
import csv
import json
from statistics import median

from fetch import OUT, ROOT, write

DEST = OUT / "compatibility"


def check(ok):
    if not ok:
        raise ValueError("Inconsistent supplementary record")


def collect():
    sources = {
        "normalization": ROOT / "cache/alternative-issues",
        "loader": ROOT / "cache/edge-reference",
    }
    result = {
        "loader_build": json.loads((sources["loader"] / "loader.json").read_bytes())
    }
    for key, source in sources.items():
        result[key] = [
            json.loads(p.read_bytes())
            for p in sorted(source.glob("[0-9][0-9][0-9].json"))
        ]
    return result


def estimate(receipts):
    inputs = json.loads((OUT / "inputs.json").read_bytes())
    original = [
        json.loads(line)
        for line in (OUT / "measurements.jsonl").read_bytes().splitlines()
    ]
    with (OUT / "by_site.csv").open("r", encoding="utf-8", newline="") as stream:
        table = list(csv.DictReader(stream))
    outcome = {"amended": [], "control": []}
    check(len(table) == len(inputs) == len(original) == 156)
    unpaired = {r["site"] for r in table if r["paired"] == "False"}
    check(unpaired == {r["site"] for r in receipts["normalization"]})
    for key in ("normalization", "loader"):
        for r in receipts[key]:
            j = r["id"]
            check(r["site"] == inputs[j]["site"])
            check(
                r["source_sha256" if key == "normalization" else "input_sha256"]
                == inputs[j]["source_sha256"]
            )
            if not r["pairable"]:
                continue
            methods = r["methods"]
            for name in ("srnx", "scan"):
                rec = methods[name]
                check(rec["verified"])
                check(
                    all(
                        rec[k]["status"] == 0
                        for k in ("encoder", "decoder", "compare", "compare_restored")
                    )
                )
            if r.get("originally_paired", False):
                check(
                    original[j]["paired"]
                    and all(
                        methods[k]["size"] == original[j]["methods"][k]["size"]
                        for k in ("srnx", "scan")
                    )
                )
                outcome["control"].append(r["site"])
                continue
            check(not original[j]["paired"] and not table[j]["gain"])
            check(len(methods) == 6 and all(v["verified"] for v in methods.values()))
            if key == "normalization":
                check(r["conversion"]["normalized"] > 0)
            else:
                check(any(n % 13 == 0 for n in r["counts"].values()))
            row = table[j]
            best = min(
                [int(row["generic_bytes"])] + [v["size"] for v in methods.values()]
            )
            n = int(row["rxp_bytes"])
            row["gain"] = (best - n) / best
            row["best_bytes"] = best
            outcome["amended"].append(
                {
                    "site": r["site"],
                    "technique": key,
                    "rxp": n,
                    "best": best,
                    "gain": row["gain"],
                }
            )
    check(len(outcome["control"]) == 3 and len(outcome["amended"]) == len(unpaired))
    for k in ("BKG-daily", "BKG-1Hz"):
        g = [row for row in table if row["cohort"] == k]
        values = [float(r["gain"]) for r in g]
        own = sum(int(r["rxp_bytes"]) for r in g)
        ref = sum(int(r["best_bytes"]) for r in g)
        outcome[k] = {
            "all": len(values),
            "wins": sum(x > 0 for x in values),
            "median_gain": median(values),
            "total_payload": own,
            "total_comparison": ref,
            "gross_gain": (ref - own) / ref,
        }
    return outcome


def main(save):
    receipts = collect() if save else json.loads((DEST / "receipts.json").read_bytes())
    result = estimate(receipts)
    if save:
        DEST.mkdir(exist_ok=True, parents=True)
        write(DEST / "receipts.json", receipts)
        write(DEST / "summary.json", result)
    else:
        check(result == json.loads((DEST / "summary.json").read_bytes()))
    for k in ("BKG-daily", "BKG-1Hz"):
        print(k, result[k])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--save", action="store_true")
    main(p.parse_args().save)

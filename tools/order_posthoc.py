"""Descriptive decomposition after opening the 144-site mixed-order pilot."""

import argparse
import csv
import json

from fetch import write
from order_analysis import FOLDER, TARGETS, WEST, require, summarize


def describe():
    s = summarize(FOLDER)
    require(s == json.loads((FOLDER / "summary.json").read_bytes()), "Pilot changed")
    native = json.loads((FOLDER / "native.json").read_bytes())["records"]
    with (WEST / "by_site.csv").open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    out = {}
    out["windows_cpu"] = {
        tag: {
            stage: sum(r["methods"][tag][stage]["cpu_s"] for r in native)
            for stage in ("encode", "decode")
        }
        for tag in ("old", "new")
    }
    out["target_bytes"] = {
        tag: {
            k: sum(r["methods"][tag][k] for r in native if r["site"] in TARGETS)
            for k in ("bytes", "symbols", "suffix", "layout")
        }
        for tag in ("old", "new")
    }
    for label, subset in (
        ("all", rows),
        ("ERGNSS", [r for r in rows if r["cohort"] == "ERGNSS"]),
    ):
        old = sum(int(r["delivery_bytes"]) for r in subset)
        baseline = sum(int(r["best_bytes"]) for r in subset)
        published = sum(int(r["published_bytes"]) for r in subset)
        proposed, text, wins = 0, 0, 0
        for r in subset:
            actual = native[int(r["id"])]
            require(r["site"] == actual["site"], "Unexpected order")
            methods = actual["methods"]
            if r["site"] in TARGETS:
                require(
                    s["targets"][r["site"]]["minimum"] == int(r["best_bytes"]),
                    "Different rival",
                )
                proposed += methods["delivery"]["bytes"]
            else:
                proposed += int(r["delivery_bytes"])
            text += methods["new"]["bytes"]
            wins += methods["new"]["bytes"] < int(r["best_bytes"])
        out[label] = {
            "count": len(subset),
            "old_delivery": old,
            "original_downloads": published,
            "minimum": baseline,
            "measured_text": text,
            "text_wins": wins,
            "measured_text_gain": 1 - text / baseline,
            "hybrid_delivery": proposed,
            "hybrid_delta": old - proposed,
            "hybrid_gross_gain": 1 - proposed / published,
            "hybrid_vs_minimum": 1 - proposed / baseline,
        }
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    path = FOLDER / "posthoc.json"
    values = describe()
    if p.parse_args().check:
        require(json.loads(path.read_bytes()) == values, "Post hoc projection changed")
        print("Checked the descriptive breakdown and hybrid delivery projection.")
    else:
        write(path, values)
        print(json.dumps(values, indent=2))

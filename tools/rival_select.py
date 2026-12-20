"""Choose the stronger-comparator panel solely from frozen input manifests."""

import argparse
import json
from collections import defaultdict

from fetch import ROOT, write

OUT = ROOT / "studies/rivals"
STRESS = {"JOUR", "ETOI", "SPAB", "SMDV", "TALV"}


def require(ok, label):
    if not ok:
        raise ValueError(label)


def manifests():
    return {
        label: json.loads((ROOT / "studies" / label / "inputs.json").read_bytes())
        for label in ("west", "history")
    }


def select():
    per_date = {}
    per_service = defaultdict(list)
    stress = []
    for label, inputs in manifests().items():
        require(len(inputs) == {"west": 144, "history": 292}[label], label)
        for i, row in enumerate(inputs):
            require(row["id"] == i, "IDs changed")
            k = row["group"]
            if k not in per_date:
                per_date[k] = (label, row)
                per_service[row["cohort"]].append(k)
            else:
                first = per_date[k]
                require(
                    first[0] == label and first[1]["cohort"] == row["cohort"],
                    "Ambiguous date",
                )
            if label == "west" and row["site"] in STRESS:
                stress.append((label, row))
    require(len(per_date) == 96 and len(per_service) == 8, "Unexpected date count")
    deep = {k for days in per_service.values() for k in sorted(days)[:3]}
    require(
        len(deep) == 24 and {r["site"] for _, r in stress} == STRESS, "Panel changed"
    )
    panel = []
    for i, (label, row) in enumerate([*per_date.values(), *stress]):
        panel.append(
            {
                "index": i,
                "study": label,
                "deep": i >= 96 or row["group"] in deep,
                "stress": i >= 96,
                **{
                    k: row[k]
                    for k in (
                        "id",
                        "cohort",
                        "site",
                        "group",
                        "source_sha256",
                        "crx_sha256",
                    )
                },
            }
        )
    for name in ("source_sha256", "crx_sha256", "site"):
        require(len({r[name] for r in panel}) == len(panel) == 101, "Repeated " + name)
    return panel


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    panel = select()
    path = OUT / "selection.json"
    if p.parse_args().check:
        require(json.loads(path.read_bytes()) == panel, "Selection changed")
    else:
        write(path, panel)
    print(
        "Selected 96 dates including 24 deeper comparisons, plus five stress records."
    )

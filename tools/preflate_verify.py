"""Recompute the Preflate selection, envelope totals and helper-loss drill offline."""

import csv
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

STUDIES = Path(__file__).resolve().parents[1] / "studies"
BASE = STUDIES / "preflate"
INDEX = "d2aea3cb62474a4a3c41893bdea68bd9a9c598b03ca7d95686ca8fdae1fc184e"
LIMITS = {
    "primary": 68,
    "west-stored": 5,
    "transfer-BKG-daily": 4,
    "transfer-BKG-1Hz": 2,
    "transfer-NSGI-daily": 4,
    "transfer-IGN-hourly": 2,
    "gzip-go-1.26.12": 6,
    "gzip-go-1.27.5": 6,
    "gzip-classic-32k": 6,
    "gzip-zlib": 6,
}


def sha(b):
    return hashlib.sha256(b).hexdigest()


def read(name, base=BASE):
    return json.loads((base / (name + ".json")).read_bytes())


def rows(name, base=BASE):
    return [
        json.loads(b) for b in (base / (name + ".jsonl")).read_bytes().splitlines() if b
    ]


def files():
    assert sha((BASE / "CHECKSUMS.json").read_bytes()) == INDEX
    for name, digest in read("CHECKSUMS").items():
        assert Path(name).name == name and sha((BASE / name).read_bytes()) == digest, (
            name
        )
    for r in read("lock"):
        assert sha((BASE / r["Path"]).read_bytes()) == r["Hash"].lower()
    host = read("host")["files"]
    for name in ("panel.json", "test.py"):
        assert sha((BASE / name).read_bytes()) == host[name]
    build = (BASE / "build.log.txt").read_text(encoding="utf8")
    for name, digest in host.items():
        if name.startswith("engine/"):
            assert (digest + "  " + name) in build
    assert (
        sha((STUDIES.parent / "src/rinexpress/core.py").read_bytes())
        == host["engine/core.py"]
    )


def sources():
    candidates = []
    measurements = {}
    for study in ("replication", "west", "transfer"):
        folder = STUDIES / study
        trials = {r["id"]: r for r in rows("measurements", folder)}
        for src in read("inputs", folder):
            r = trials[src["id"]]
            assert src["source_sha256"] == r["input_sha256"]
            methods = r["methods"]
            writer = methods["delivery"]["recipe"]
            label = (
                writer
                if writer != "stored"
                else {
                    "replication": "primary",
                    "west": "west-stored",
                    "transfer": "transfer-" + src["cohort"],
                }[study]
            )
            h = src["source_sha256"]
            candidates.append(
                {
                    "study": study,
                    "site": src["site"],
                    "id": src["id"],
                    "label": label,
                    "cohort": src["cohort"],
                    "date": src["group"],
                    "sha256": h,
                    "rank": sha(("preflate-v1/" + h).encode("ascii")),
                }
            )
            measurements[study, src["id"]] = (src, methods)
    candidates.sort(key=lambda r: r["rank"])
    panel = []
    for label, n in LIMITS.items():
        selected = [
            x
            for x in candidates
            if x["label"] == label
            and (label != "gzip-go-1.26.12" or x["study"] == "replication")
        ][:n]
        assert len(selected) == n
        panel.extend(selected)
    assert sorted(panel, key=lambda r: r["rank"]) == read("panel")
    assert len({r["site"] for r in panel}) == len(panel) == 109
    return panel, measurements


def aggregate(panel, measurements):
    data = {}
    for trial, methods in [("fast", ("hybrid", "zstd9")), ("high", ("zstd19",))]:
        records = rows(trial)
        by = {r["site"]: r for r in records}
        assert len(by) == len(records) == 109
        for claim in panel:
            site = claim["site"]
            r = by[site]
            assert not r.get("error") and all(r[k] == v for k, v in claim.items())
            source, m = measurements[r["study"], r["id"]]
            d = m["delivery"]
            assert r["prior"] == d["size"] and r["writer"] == d["recipe"]
            assert r["prior_encode"] == d["encode"]["cpu_s"]
            assert r["prior_decode"] == d["decode"]["cpu_s"]
            assert (
                r["source"] == source["published_bytes"]
                and r["raw"] == source["crx_bytes"]
            )
            assert r["header"] >= 10 and r["correction"] >= 0
            assert re.fullmatch("[a-f0-9]{64}", r["corr_sha"])
            assert r["best_generic"] == min(
                m[k]["size"] for k in ("gzip9", "xz6", "zstd9", "zstd19", "brotli9")
            )
            if r["writer"] == "stored":
                assert r["prior"] == r["source"] + 88
            if site in data:
                assert all(
                    data[site][k] == r[k]
                    for k in (
                        "source",
                        "raw",
                        "header",
                        "correction",
                        "corr_sha",
                        "mode",
                        "writer",
                    )
                )
            else:
                data[site] = r.copy()
            for method in methods:
                z = r[method]
                assert (
                    z["exact"]
                    and z["encode_cpu"] > r["split_cpu"] > 0
                    and z["decode_cpu"] > 0
                )
                assert (
                    z["bytes"] == 88 + r["header"] + 8 + r["correction"] + z["payload"]
                )
                assert re.fullmatch("[a-f0-9]{64}", z["archive_digest"])
                old = m["rxp"]["size"] - 88 if method == "hybrid" else m[method]["size"]
                assert z["payload"] == z["historical_payload"] == old
                data[site][method] = z
    with (BASE / "by_site.csv").open(encoding="utf8", newline="") as f:
        summary = list(csv.DictReader(f))
    assert len(summary) == len({r["site"] for r in summary}) == 109
    for row in summary:
        r = data[row["site"]]
        for k, v in row.items():
            b, _, field = k.partition("_")
            target = r[k] if k in r else r[b][field]
            if isinstance(target, float):
                assert float(v) == target
            else:
                assert v == str(target)
    primary = [r for r in data.values() if r["label"] == "primary"]
    assert len(primary) == 68 and all(r["cohort"] == "BKG" for r in primary)
    assert sum(r["source"] for r in primary) == 267499113
    assert sum(r["correction"] for r in primary) == 37543634
    for method, expected in {
        "zstd9": (287556370, 267438270, 0),
        "zstd19": (262287078, 261072415, 16),
        "hybrid": (155529169, 155529169, 67),
    }.items():
        raw = sum(r[method]["bytes"] for r in primary)
        capped = sum(min(r[method]["bytes"], r["source"] + 88) for r in primary)
        wins = sum(r[method]["bytes"] * 100 <= r["source"] * 95 for r in primary)
        assert (raw, capped, wins) == expected
        print(f"{method}  {capped:,} capped bytes  {wins}/68 save at least 5%")
    matched = [r for r in data.values() if r["writer"] != "stored"]
    assert len(matched) == 24 and set(
        Counter(r["writer"] for r in matched).values()
    ) == {6}
    assert sum(r["prior"] for r in matched) == 36087927
    assert sum(r["hybrid"]["bytes"] for r in matched) == 40590389
    ratio = sum(
        r["hybrid"]["encode_cpu"] + r["hybrid"]["decode_cpu"] for r in matched
    ) / sum(r["prior_encode"] + r["prior_decode"] for r in matched)
    assert round(ratio, 2) == 3.52


def outage(panel, measurements):
    expected = {(s, idx) for s, idx in measurements if s == "west"}
    expected.update(
        (x["study"], x["id"])
        for x in panel
        if x["study"] == "replication" and x["label"].startswith("gzip-")
    )
    recovery = rows("recovery")
    assert len(recovery) == len(expected) == 162
    assert {(x["study"], x["id"]) for x in recovery} == expected
    for rec in recovery:
        src, m = measurements[rec["study"], rec["id"]]
        d = m["delivery"]
        assert not rec.get("error") and rec["text"] == "exact"
        assert rec["site"] == src["site"] and rec["writer"] == d["recipe"]
        assert rec["native"] == "exact" or (
            rec["native"] == "rejected" and rec["reason"]
        )
        assert rec["archive_sha256"] == d["rxp_sha256"]
        assert (
            rec["source"] == src["published_bytes"] and rec["crx"] == src["crx_bytes"]
        )
        assert (
            rec["source_sha256"] == src["source_sha256"]
            and rec["crx_sha256"] == src["crx_sha256"]
        )
        if rec["writer"] != "stored":
            for k in ("gnu", "zlib"):
                assert re.fullmatch("[a-f0-9]{64}", rec[k + "_sha256"])
                assert rec[k] == (
                    "exact"
                    if rec[k + "_sha256"] == src["source_sha256"]
                    else "mismatch"
                )

    def recovered(r):
        return r["native"] == "exact" or r.get("gnu") == "exact"

    assert sum(r["native"] == "exact" for r in recovery) == 11
    assert (
        sum(
            r.get("gnu") == "exact" and r["writer"] == "gzip-classic-32k"
            for r in recovery
        )
        == 139
    )
    assert sum(recovered(r) for r in recovery) == 150
    assert sum(recovered(r) and r["study"] == "west" for r in recovery) == 144
    assert all(r["writer"].startswith("gzip-go-") for r in recovery if not recovered(r))
    print(
        "PASS  327 exact trials recorded, 162 CRX recoveries, 150 exact originals with native or GNU"
    )


def main():
    if not __debug__:
        raise SystemExit("Run the verifier without -O")
    files()
    panel, historical = sources()
    aggregate(panel, historical)
    outage(panel, historical)


if __name__ == "__main__":
    main()

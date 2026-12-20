"""Post hoc diagnosis of all five stored v0.4 European files. No raw bytes exported."""

import gzip
import json
import re
import sys
import time
from collections import Counter

from fetch import ROOT, sha, write

sys.path.insert(0, str(ROOT / "src"))
from rinexpress import archive, core


def diagnose(row, original):
    p = ROOT / "cache/west" / row["url"].rsplit("/", 1)[1]
    source = p.read_bytes()
    raw = gzip.decompress(source)
    if sha(source) != row["source_sha256"] or sha(raw) != row["crx_sha256"]:
        raise ValueError("Source mismatch")
    methods = original["methods"]
    stats = {}
    payload = archive.encode(raw, mode=129, stats=stats)
    delivered = archive.encode(source, mode=129)
    if not (
        sha(payload) == methods["rxp"]["rxp_sha256"]
        and sha(delivered) == methods["delivery"]["rxp_sha256"]
        and archive.decode(payload) == raw
        and archive.decode(delivered) == source
        and archive.decode(delivered, payload_only=True) == raw
    ):
        raise ValueError("Mismatch with the original Linux run")
    header = archive._header(source)
    kind, level = archive._recipe(source, raw, header)
    candidate_size = len(header) + len(payload)
    if kind != archive.STORED and candidate_size < len(delivered):
        raise ValueError("Smaller verified candidate was incorrectly stored")
    body = raw.split(b"END OF HEADER", 1)[1]
    tokens = Counter(re.findall(rb"(?<!\S)(\d)&-?\d", body))
    return {
        "id": row["id"],
        "site": row["site"],
        "source_bytes": len(source),
        "raw_bytes": len(raw),
        "archive_bytes": len(delivered),
        "text_bytes": len(payload),
        "text_sha256": sha(payload),
        "archive_sha256": sha(delivered),
        "recipe": archive.NAMES[kind],
        "level": level,
        "candidate_bytes": candidate_size if kind != archive.STORED else None,
        "layout": stats["layout"],
        "symbols": stats["symbols"],
        "suffix": stats["suffix"],
        "reset_tokens": {k.decode(): v for k, v in sorted(tokens.items())},
    }


def main():
    if core.MODEL != 129 or archive.CLASSIC_GZIP != 5:
        raise ValueError("Use the original v0.4 build")
    folder = ROOT / "studies/west"
    inputs = json.loads((folder / "inputs.json").read_bytes())
    records = (folder / "measurements.jsonl").read_bytes().splitlines()
    begin, cpu = time.monotonic(), time.process_time()
    results = []
    for row, blob in zip(inputs, records, strict=True):
        original = json.loads(blob)
        if original["methods"]["delivery"]["recipe"] == "stored":
            results.append(diagnose(row, original))
            print(results[-1]["site"], results[-1]["recipe"])
    out = {
        "platform": sys.platform,
        "seconds": time.monotonic() - begin,
        "cpu_s": time.process_time() - cpu,
        "records": results,
    }
    (ROOT / "build").mkdir(exist_ok=True)
    write(ROOT / "build/west-literals.json", out)


if __name__ == "__main__":
    main()

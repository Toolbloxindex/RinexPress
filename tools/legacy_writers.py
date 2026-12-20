"""Writer probe for the 60 nonprimary archives in the original transfer study."""

import collections
import gzip
import hashlib
import json
import os
import resource
import subprocess
import sys
import time
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = Path(os.environ.get("RXP_PROJECT", ROOT)).resolve()
OUT = ROOT / "build/legacy-gzip"
OUT.mkdir(exist_ok=True, parents=True)
sys.path.insert(0, str(APP / "src"))
from rinexpress.archive import _header

GO26 = Path(os.environ.get("GZIP26", APP / "src/rinexpress/_regzip"))
GO27 = Path(os.environ.get("GZIP27", APP / "src/rinexpress/_regzip27"))
ENV = dict(os.environ, GOMAXPROCS="1")


def sha(b):
    return hashlib.sha256(b).hexdigest()


def execute(cmd, data):
    r = subprocess.run(
        cmd, input=data, capture_output=True, env=ENV, check=True, timeout=119
    )
    return r.stdout[len(_header(r.stdout)) : -8]


def local(payload, level, mem):
    z = zlib.compressobj(level, zlib.DEFLATED, -15, mem)
    return z.compress(payload) + z.flush()


def trial(src, raw, header):
    expected = src[len(header) : -8]

    def match(test):
        candidate = (
            header
            + test
            + zlib.crc32(raw).to_bytes(4, "little")
            + len(raw).to_bytes(4, "little")
        )
        if candidate != src:
            return False
        mutated = src[:-1] + bytes([src[-1] ^ 1])
        assert candidate != mutated and gzip.decompress(candidate) == raw
        return True

    def ztest(level, mem):
        prefix = raw[:262144]
        sub = local(prefix, level, mem)
        if len(raw) == len(prefix):
            return match(sub)
        if len(sub) >= 2048 and sub[:1024] != expected[:1024]:
            return False
        return match(local(raw, level, mem))

    for label, cmd in [("go26", [str(GO26)]), ("go27-5", [str(GO27), "5"])]:
        if match(execute(cmd, raw)):
            assert match(execute(cmd, raw))
            return label
    for level in (1, 6, 9):
        if ztest(level, 8):
            return f"zlib8-{level}"
    for level in (6, 1):
        if match(execute(["gzip", "-n", f"-{level}", "-c"], raw)):
            return f"gzip-{level}"
    for mem in (9, 8, 7):
        for level in range(1, 10):
            if ztest(level, mem):
                return f"zlib{mem}-{level}"
    return "stored"


def cpu():
    c = resource.getrusage(resource.RUSAGE_CHILDREN)
    return time.process_time() + c.ru_utime + c.ru_stime


def main():
    before = time.monotonic()
    base = cpu()
    p = APP / "studies/transfer"
    data = json.loads((p / "inputs.json").read_bytes())[96:]
    prior = [
        json.loads(line)
        for line in (p / "measurements.jsonl").read_bytes().splitlines()[96:]
    ]
    assert len(data) == len(prior) == 60
    result = []
    for r, m in zip(data, prior, strict=True):
        src = (APP / "cache/transfer" / r["url"].split("/")[-1]).read_bytes()
        raw = gzip.decompress(src)
        header = _header(src)
        assert (
            sha(src) == r["source_sha256"] == m["input_sha256"]
            and sha(raw) == r["crx_sha256"]
        )
        assert m["methods"]["delivery"]["recipe"] == "stored"
        label = trial(src, raw, header)
        est = m["methods"]["rxp"]["size"] + len(header)
        result.append(
            {
                "site": r["site"],
                "id": r["id"],
                "cohort": r["cohort"],
                "original": len(src),
                "stored": len(src) + 88,
                "projected": min(est, len(src) + 88)
                if label != "stored"
                else len(src) + 88,
                "recipe": label,
                "header_length": len(header),
                "match": label != "stored",
            }
        )
        if len(result) % 8 == 0:
            print(
                len(result),
                "profiled",
                round(time.monotonic() - before, 2),
                "s",
                flush=True,
            )
    stats = {}
    for cohort in ["NSGI-daily", "IGN-hourly", "BKG-1Hz", "NSGI+IGN"]:
        sub = [
            r
            for r in result
            if (
                r["cohort"] != "BKG-1Hz"
                if cohort == "NSGI+IGN"
                else r["cohort"] == cohort
            )
        ]
        covered = collections.Counter(r["recipe"] for r in sub if r["match"])
        popular = {k for k, _ in covered.most_common(2)}
        volume = sum(r["original"] for r in sub)
        total = sum(
            r["projected"] if r["recipe"] in popular else r["stored"] for r in sub
        )
        stats[cohort] = {
            "recipes": dict(covered),
            "covered2": sum(covered[k] for k in popular),
            "n": len(sub),
            "source": volume,
            "two_mode_volume": total,
            "gain": 1 - total / volume,
        }
        print(cohort, stats[cohort])
    g = stats["NSGI+IGN"]
    d = {
        "pass": g["covered2"] >= 0.8 * 32 and g["gain"] >= 0.25,
        "gzip": subprocess.check_output(["gzip", "--version"], text=True).splitlines()[
            0
        ],
        "zlib": zlib.ZLIB_RUNTIME_VERSION,
        "cpu_s": cpu() - base,
        "wall_s": time.monotonic() - before,
        "cohorts": stats,
        "records": result,
    }
    (OUT / "summary.json").write_bytes(
        (json.dumps(d, indent=2, allow_nan=False) + "\n").encode()
    )
    print(d["pass"], d["gzip"], d["zlib"], "CPU", d["cpu_s"], "wall", d["wall_s"])


if __name__ == "__main__":
    main()

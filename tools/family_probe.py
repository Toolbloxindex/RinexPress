"""Explore the same examples using pinned klauspost packages."""

import json
import os
import subprocess
import sys
from pathlib import Path

from header_probe import ROOT, candidate, sample, write


def writer(b, path, source, level, size):
    command = [str(path), source, str(level), str(size)]
    return subprocess.run(
        command,
        input=b,
        capture_output=True,
        env=dict(os.environ, GOMAXPROCS="1"),
        check=True,
        timeout=119,
    ).stdout[10:-8]


def main(cache, binary):
    rows = json.loads((ROOT / "studies/replication/inputs.json").read_bytes())
    probes = json.loads((ROOT / "build/probes.json").read_bytes())
    for probe in probes[1:]:
        r = rows[probe["id"]]
        raw, t, h = sample(cache, r)
        print(r["site"], h.hex(), t[-5:].hex(), len(t))
        probe["more"] = {}
        for source in ["gzip", "pgzip"]:
            for level in [-1, 1, 2, 3, 4, 5, 6, 7, 8, 9]:
                key = f"{source}_{level}"
                data = candidate(
                    lambda b, source=source, level=level: writer(
                        b, binary, source, level, 1 << 20
                    ),
                    raw,
                    t,
                )
                probe["more"][key] = data
                if data["first_difference"] > 4:
                    print(key, data)
    write(ROOT / ("build/" + binary.stem + "-probe.json"), probes)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))

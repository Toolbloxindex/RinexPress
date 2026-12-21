"""Independent schedule audit over entirely synthetic cases, without reading study data."""

import csv
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from early_analysis import calculate
from early_compare import ROUTES, digest, replay

from tests.test_early import fixture


@unittest.skipUnless(shutil.which("node"), "Node required for the independent reader")
class Audit(unittest.TestCase):
    def test_artificial_panel(self):
        raw, original, timeline = fixture()
        recipes = {name: replay(original, raw, timeline, name) for name in ROUTES}
        # Explicit artificial costs. Windows process CPU resolution can exceed
        # the time taken by a single small fixture. Real timing uses Linux.
        for data in recipes.values():
            data["receiver_ns"] = 20_000_000
            for block in data["jobs"]:
                block["sender_ns"] = 30_000_000
        common = {
            "published_bytes": len(original),
            "crx_bytes": len(raw),
            "receiver": "FAKE",
            "slot": "0000",
            "source_sha256": digest(original),
            "crx_sha256": digest(raw),
            "source": "S",
            "exposure": "fresh",
        }
        clock = {
            "count": 30,
            "first_ticks": 0,
            "last_ticks": timeline[2][-1],
            "complete_grid": False,
        }
        sec = {"cpu_s": 0.1}
        assumed = {
            "delivery": {"size": 200000, "encode": sec, "verify": sec, "decode": sec}
        }
        assignments, results = [], []
        for i in range(528):
            item = common | {
                "id": i,
                "group": "2026352" if i % 2 else "2026353",
                "site": f"S{i // 48:03d}",
            }
            prior = item | {"clock": clock, "methods": assumed}
            assignments.append((item, prior))
            record = {
                "id": i,
                "cpu_ns": 2000,
                "elapsed_ns": 2000,
                "header_bytes": timeline[0],
                "epochs": 30,
                "first_ticks": 0,
                "last_ticks": clock["last_ticks"],
            }
            if i % 70 == 0:
                record.update(routes={}, clock_error="artificial missing case")
            else:
                record.update(routes=recipes)
            results.append(record)
        summary, windows = calculate(assignments, results)
        self.assertTrue(summary["coverage"])
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            work = folder / "studies/early"
            work.mkdir(parents=True)
            older = folder / "studies/quarter"
            older.mkdir()
            scripts = folder / "tools"
            scripts.mkdir()
            program = scripts / "early_audit.cjs"
            shutil.copyfile(ROOT / "tools" / program.name, program)
            (older / "inputs.json").write_bytes(
                json.dumps([r for r, p in assignments]).encode()
            )
            (older / "measurements.jsonl").write_bytes(
                b"".join(json.dumps(p).encode() + b"\n" for r, p in assignments)
            )
            evidence = b"".join(json.dumps(r).encode() + b"\n" for r in results)
            (work / "measurements.jsonl").write_bytes(evidence)
            (work / "environment.json").write_bytes(b"{}")
            summary.update(
                measurements_sha256=digest(evidence), environment_sha256=digest(b"{}")
            )
            (work / "summary.json").write_bytes(json.dumps(summary).encode())
            with (work / "windows.csv").open("w", newline="", encoding="utf-8") as file:
                writer = csv.DictWriter(
                    file, fieldnames=list(windows[0]), lineterminator="\n"
                )
                writer.writeheader()
                writer.writerows(windows)
            subprocess.run(["node", str(program)], check=True)

"""Artificial clocks and aggregate gates for the independent network."""

import copy
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from australia_model import (
    batch,
    batch_gate,
    bootstrap,
    lag_report,
    offset,
    shifted,
    summarize,
    supplement,
    support,
)
from quarter_model import assess

from tests.test_quarter import example


def fake(i):
    day = i // 32 + 1
    row = example(i) | {"group": f"2026{day:03d}", "site": str(i // 4), "source": "S"}
    stamp = {"id": i, "last_modified": f"2026-01-{day:02d}T00:20:00.000Z"}
    return supplement(row, stamp)


class TestAustraliaModel(unittest.TestCase):
    @unittest.skipUnless(
        shutil.which("node"), "The independent arithmetic requires Node"
    )
    def test_independent_interval(self):
        rows, scores = [], []
        for i in range(256):
            r = fake(i)
            p = (i * 17 % 51 + 10) * 10000
            r["delivery_bytes"] = p
            if i % 43 == 0:
                r.update(age_s=None)
            if i % 65 == 0:
                r.update(acquired=False, age_s=None)
            rows.append(r)
            method = {
                "size": p,
                "encode": {"cpu_s": 0.1},
                "verify": {"cpu_s": 0.1},
                "decode": {"cpu_s": 0.1},
            }
            scores.append(
                {
                    "id": i,
                    "site": r["site"],
                    "group": r["group"],
                    "clock": (
                        {"issue": "test"}
                        if r["age_s"] is None
                        else {"last_ticks": 8990000000}
                    ),
                    "published_bytes": 800000,
                    "methods": {"delivery": method},
                }
                if r["acquired"]
                else None
            )
        report = summarize(rows)
        audit = Path(__file__).resolve().parents[1] / "tools" / "australia_audit.cjs"
        subprocess.run(
            ["node", str(audit), "--synthetic"],
            input=json.dumps([rows, scores, report]).encode(),
            check=True,
        )

    def test_offsets(self):
        for lag in (-1, 0, 1):
            stamp = (
                f"2026-01-01T00:15:{lag:02d}.000Z"
                if lag >= 0
                else "2026-01-01T00:14:59.000Z"
            )
            self.assertEqual(offset("2026001", "0000", stamp), lag)
        self.assertEqual(offset("2026365", "2345", "2027-01-01T00:00:00.500Z"), 0.5)
        for day, stamp in [
            ("2026366", "2027-01-01T00:15:00Z"),
            ("2026001", "2026-01-01T00:15:00"),
        ]:
            with self.assertRaises(ValueError):
                offset(day, "0000", stamp)
        r = fake(0)
        self.assertEqual(shifted(r, -300)["age_s"], 1)
        self.assertEqual(shifted(r, -350)["age_s"], 1)
        self.assertEqual(shifted(r, 15)["age_s"], 316)
        self.assertEqual(shifted(r | {"age_s": None})["age_s"], None)

    def test_deadlines(self):
        row = fake(0) | {"published_bytes": 1000, "lag_s": 283}
        self.assertEqual(assess(shifted(row), "direct", 8).seconds, 300)
        self.assertTrue(assess(shifted(row), "direct", 8).in_time)
        row["published_bytes"] += 1
        self.assertFalse(assess(shifted(row), "direct", 8).in_time)
        self.assertEqual(lag_report([row], 16)["zero_cost_ceiling"], 1)
        self.assertEqual(lag_report([row], 17)["zero_cost_ceiling"], 0)
        missing = fake(1) | {"acquired": False, "age_s": None}
        self.assertEqual(lag_report([missing], 0)["routes"]["delivery"]["missing"], 1)
        self.assertIsNone(batch([missing]))

    def test_installed(self):
        record = batch([fake(0)])
        self.assertNotIn("cold", record)
        case = record["installed"]["one_off"]
        self.assertEqual(case["transfer_bytes"], 300256)
        self.assertAlmostEqual(case["scenarios"]["1"]["total_s"], 2.702048)
        self.assertLess(case["scenarios"]["20"]["gain"], 0)
        self.assertAlmostEqual(case["cross_Mbps"], 8 * (800000 - 300256) / 300000)
        self.assertEqual(
            batch([fake(0)], "legacy")["installed"]["cached"]["cross_Mbps"], 0
        )
        self.assertEqual(batch([fake(0)], timer="wall"), record)

    def test_thresholds(self):
        record = batch([fake(0)])
        one = record["installed"]["one_off"]["scenarios"]["1"]
        one.update(total_s=9, direct_s=10)
        dates = {i: {"batch": copy.deepcopy(record)} for i in range(8)}
        confidence = {"one_off_1": [0.01, 0.2], "cached_5": [0.1, 0.3]}

        def verdict():
            return batch_gate(record, dates, confidence, True)["decision"]

        self.assertEqual(verdict(), "GO")
        one.update(total_s=9.00001)
        self.assertEqual(verdict(), "STOP")
        one.update(total_s=8.99999)
        self.assertEqual(verdict(), "GO")
        for day in (0, 1):
            dates[day]["batch"]["installed"]["cached"]["scenarios"]["5"]["gain"] = 0
            self.assertEqual(verdict(), "GO" if day == 0 else "STOP")
        self.assertEqual(batch_gate(None, {}, {}, False)["decision"], "INCONCLUSIVE")

    def test_hierarchy(self):
        rows = [fake(i) for i in range(256)]
        report = summarize(rows, draws=25)
        self.assertEqual(report["decision"], "GO")
        self.assertEqual(report["clock_decision"]["decision"], "GO")
        self.assertEqual(report["delayed"]["0"]["zero_cost_ceiling"], 0)
        self.assertEqual(report["interval"]["difference"], [1, 1])
        for i in range(0, 256, 32):
            rows[i]["acquired"] = False
            rows[i]["age_s"] = None
        self.assertTrue(support(rows)["eligible"])
        sample = bootstrap(rows, draws=15)
        self.assertEqual(sample, bootstrap(rows, draws=15))
        rows[1]["acquired"] = False
        self.assertFalse(support(rows)["eligible"])
        rows[0]["site"] = "other"
        with self.assertRaises(ValueError):
            bootstrap(rows, draws=5)

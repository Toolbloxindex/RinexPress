"""Artificial boundary, coverage, exposure and receipt checks."""

import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from quarter_analysis import check_controls, detail
from quarter_model import (
    assess,
    bootstrap,
    coverage,
    decision,
    paired,
    service_gate,
    summarize,
    writer,
)
from window_model import Scenario


def example(i):
    row = {
        "id": i,
        "site": str(i // 48),
        "slot": "0000",
        "group": "day" + str(i % 2),
        "receiver": "simulated",
        "exposure": "fresh",
        "published_bytes": 800000,
        "acquired": True,
        "age_s": 1,
        "complete_grid": True,
        "active_unchanged": False,
    }
    for clock in ("cpu_s", "wall_s"):
        row["gunzip_" + clock] = 0.2
        for label in ("legacy", "delivery", "text"):
            row[label + "_bytes"] = 800088 if label == "legacy" else 300000
            row[label + "_recipe"] = {
                "legacy": "stored",
                "delivery": "gzip-128k",
                "text": "compact-rinex",
            }[label]
            for stage in ("encode", "verify", "decode", "extract"):
                row[label + "_" + stage + "_" + clock] = 0.1
    return row


class TestQuarter(unittest.TestCase):
    def test_exact_budget(self):
        r = example(0) | {"published_bytes": 284000}
        self.assertEqual(assess(r, "direct", 8).seconds, 300)
        self.assertTrue(assess(r, "direct", 8).in_time)
        r["published_bytes"] += 1
        self.assertFalse(assess(r, "direct", 8).in_time)
        self.assertEqual(
            assess(r, "delivery", 8), Scenario(kbps=8).assess(r, "delivery")
        )
        self.assertAlmostEqual(assess(r, "delivery", 8).seconds, 318.124)
        self.assertAlmostEqual(assess(r, "text", 8).seconds, 319.124)
        r["common_bytes"] = 1234
        self.assertAlmostEqual(assess(r, "text", 8).seconds, 320.358)
        self.assertAlmostEqual(assess(r, "direct", 8).seconds, 301.235)
        self.assertIsNone(assess(r, "delivery", 8, delay=289).required_kbps)

    def test_missing_and_invalid(self):
        assigned = {
            "id": 3,
            "site": "A",
            "group": "day",
            "slot": "2245",
            "exposure": "fresh",
            "source": "S",
        }
        missing = detail(assigned | {"problem": "HTTP 404"}, None, "")
        self.assertIsNone(missing["age_s"])
        self.assertFalse(missing["delivery_on_time"])
        with self.assertRaises(ValueError):
            detail(assigned, None, "")
        report = paired([example(0), missing, example(2) | {"age_s": None}])
        self.assertEqual(report["assigned"], 3)
        self.assertEqual(report["missing"], 1)
        self.assertEqual(report["invalid_time"], 1)
        self.assertEqual(report["proposed"], 1)
        self.assertIsNone(report["proposed_95_kbps"])

    def test_writer_boundaries(self):
        samples = [example(i) for i in range(144)]
        case = samples[:16] + samples[48:64] + samples[96:112]
        self.assertEqual(writer(case)["decision"], "GO")
        self.assertEqual(writer(case[:-1])["decision"], "INCONCLUSIVE")
        self.assertEqual(writer(samples[:96])["decision"], "INCONCLUSIVE")
        for r in case[:4]:
            r["delivery_recipe"] = "stored"
            r["delivery_bytes"] = r["legacy_bytes"]
        self.assertEqual(writer(case)["decision"], "GO")
        case[4]["delivery_recipe"] = "stored"
        case[4]["delivery_bytes"] = case[4]["legacy_bytes"]
        self.assertEqual(writer(case)["decision"], "STOP")

    def test_service_thresholds(self):
        result = {"assigned": 100, "proposed": 95, "direct": 75}
        cost = {"original": 100, "delivery": {"bytes": 60}}
        self.assertEqual(service_gate(result, 0.01, cost, True)["decision"], "GO")
        for delta, lower in [
            ({"direct": 76}, 0.01),
            ({"proposed": 94}, 0.01),
            ({}, 0.0),
        ]:
            self.assertEqual(
                service_gate(result | delta, lower, cost, True)["decision"], "STOP"
            )
        cost["delivery"]["bytes"] = 61
        self.assertEqual(service_gate(result, 0.01, cost, True)["decision"], "STOP")
        self.assertEqual(
            service_gate(result, 0.01, cost, False)["decision"], "INCONCLUSIVE"
        )
        for test in ("GO", "STOP", "INCONCLUSIVE"):
            self.assertEqual(decision("GO", test), test)
        self.assertEqual(decision("GO", "GO", physical=False), "INCONCLUSIVE")
        self.assertEqual(decision("GO", "GO", compatible=False), "STOP")

    def test_resample_whole_sites(self):
        records = [example(i) for i in range(528)]
        stats = summarize(records, "fresh", draws=20)
        self.assertEqual(stats["interval"]["difference"], [1, 1])
        self.assertTrue(stats["coverage"]["eligible"])
        self.assertEqual(stats["writer"]["decision"], "GO")
        for r in records[:48]:
            r["acquired"] = False
        self.assertTrue(coverage(records, "fresh")["eligible"])
        records[48]["acquired"] = False
        self.assertFalse(coverage(records, "fresh")["eligible"])
        with self.assertRaises(ValueError):
            bootstrap(records[:-1], 11, 48, draws=4)
        sample = copy.deepcopy(records[48 : 48 + 128])
        for i, r in enumerate(sample):
            r.update(site=str(i // 16), exposure="repeat", acquired=i >= 16)
        self.assertTrue(coverage(sample, "repeat")["eligible"])
        sample[16]["acquired"] = False
        self.assertFalse(coverage(sample, "repeat")["eligible"])

    def test_control_history(self):
        self.assertEqual(check_controls()["triples"], 19)

"""Synthetic gate checks, including independent provider decisions."""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from history_analysis import decision, report, station
from history_select import OUT, choose
from test_west import synthetic


class HistoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sources = choose(json.loads((OUT / "inventory.json").read_bytes()))
        if cls.sources != json.loads((OUT / "selection.json").read_bytes()):
            raise ValueError("Changed station schedule")
        cls.rows = [station(*synthetic(r)) for r in cls.sources]

    def test_artificial_acceptance_and_missing_date(self):
        positive = report(self.rows, 25)
        self.assertTrue(positive["all_gates_met"])
        self.assertEqual(positive["groups"]["BKG"]["sites"], 160)
        missing = report(self.rows[:-5], 25)
        self.assertFalse(missing["all_gates_met"])
        self.assertFalse(missing["sufficient_coverage"])
        self.assertIsNone(missing["acceptance"]["RBMC"]["delivery_pass"])
        self.assertTrue(missing["acceptance"]["BKG"]["delivery_pass"])

    def test_provider_local_failure(self):
        rows = [station(*synthetic(r, True, r["cohort"] == "GA")) for r in self.sources]
        result = report(rows, 25)
        self.assertTrue(result["all_payload_gates_met"])
        self.assertFalse(result["all_gates_met"])
        self.assertFalse(result["acceptance"]["GA"]["delivery_pass"])
        self.assertTrue(result["acceptance"]["RBMC"]["delivery_pass"])
        self.assertEqual(result["groups"]["GA"]["delivery"], 1088 * 72)
        changed = [dict(r, prior="full") if r["cohort"] == "GA" else r for r in rows]
        with self.assertRaises(ValueError):
            report(changed, 5)

    def test_lower_bounds_and_paired_wins(self):
        rows = self.rows.copy()
        rows[0] = station(*synthetic(self.sources[0], False))
        x = report(rows, 15)["groups"]["BKG"]
        self.assertEqual(x["exact_wins"], 159)
        for key, bad in [
            ("ci95_aggregate_delivery", [0.35, 0.8]),
            ("matched", 135),
            ("median_cpu_ratio", 1.01),
            ("exact_wins", 127),
            ("positive_dates", 29),
            ("ci95_median_exact", [0, 0.4]),
        ]:
            self.assertFalse(
                decision(dict(x, **{key: bad}), 154, 40, 30)["delivery_pass"], key
            )
        for key, bad in [
            ("median_direct_gain", 0.099),
            ("median_gain", 0.049),
            ("aggregate_payload_vs_best", 0),
            ("payload_wins", 127),
            ("median_rxp_decode_MBps", 4.99),
        ]:
            answer = decision(dict(x, **{key: bad}), 154, 40, 30)
            self.assertFalse(answer["payload_pass"], key)
            self.assertFalse(answer["delivery_pass"], key)

    def test_strong_stack_and_recipe(self):
        inp, entry = synthetic(self.sources[0])
        entry["methods"]["scan_zstd19"]["size"] = 495
        entry["methods"]["delivery"]["recipe"] = "gzip-parallel-1m"
        x = station(inp, entry)
        self.assertLess(x["exact_vs_best"], 0)
        self.assertLess(x["gain"], 0)
        self.assertEqual(x["best_method"], "scan_zstd19")
        entry["methods"]["delivery"]["recipe"] = "mystery"
        with self.assertRaises(ValueError):
            station(inp, entry)

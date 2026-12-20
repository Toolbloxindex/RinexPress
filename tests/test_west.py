"""Adversarial synthetic tables for the European comparison. No source measurements."""

import json
import unittest

from test_replication import fixture
from west_analysis import report, station
from west_select import OUT, choose


def synthetic(r, paired=True, literal=False):
    inp, entry = fixture(r, paired, literal)
    entry["corrected_reference"] = False
    return inp, entry


class EuropeanTrial(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sources = choose(json.loads((OUT / "inventory.json").read_bytes()))
        if cls.sources != json.loads((OUT / "selection.json").read_bytes()):
            raise ValueError("Station assignment differs")
        cls.rows = [station(*synthetic(r)) for r in cls.sources]

    def test_gate_and_coverage(self):
        positive = report(self.rows, 30)
        self.assertEqual(positive["decision"], "PASS")
        self.assertEqual(report(self.rows[:-6], 30)["decision"], "INCONCLUSIVE")
        rows = [{**r, "cpu_ratio": 1.01} for r in self.rows]
        self.assertFalse(report(rows, 30)["acceptance"]["encoder_cost"])

    def test_failure_is_not_a_win(self):
        rows = self.rows.copy()
        rows[0] = station(*synthetic(self.sources[0], False))
        self.assertEqual(report(rows, 30)["groups"]["all"]["exact_wins"], 143)
        rows = [
            station(*synthetic(r, True, r["cohort"] == "NSGI")) for r in self.sources
        ]
        d = report(rows, 30)
        self.assertEqual(d["decision"], "STOP")
        self.assertFalse(d["acceptance"]["NSGI+IGN_matched"])
        self.assertEqual(d["groups"]["NSGI"]["delivery"], 1088 * 24)

    def test_require_proof_and_credit_cheapest(self):
        inp, entry = synthetic(self.sources[0])
        entry["methods"]["scan_brotli9"]["size"] = 450
        a = station(inp, entry)
        self.assertLess(a["exact_vs_best"], 0)
        self.assertEqual(a["best_method"], "scan_brotli9")
        entry["corrected_reference"] = True
        with self.assertRaises(ValueError):
            station(inp, entry)
        inp, entry = synthetic(self.sources[1], True, True)
        entry["methods"]["delivery"]["size"] = 1000
        with self.assertRaises(ValueError):
            station(inp, entry)

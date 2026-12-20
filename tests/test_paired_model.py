"""Synthetic tests for the registered paired clock and thresholds."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from paired_model import combine, coverage, report, totals
from quarter_model import ROUTES, assess

from tests.test_quarter import example


def sample(i):
    row = example(i)
    row.update(id=i * 2, site=str(i // 24))
    for label in ROUTES:
        row[label + "_on_time"] = assess(row, label).in_time
    return row


def joined(i, n=20000):
    return combine(sample(i), {"id": i * 2 + 1, "pair": i, "published_bytes": n})


class TestPairedClock(unittest.TestCase):
    def test_deadline(self):
        item = joined(0, 4000)
        item["published_bytes"] = 280000
        self.assertEqual(assess(item, "direct", 8).seconds, 300)
        self.assertTrue(assess(item, "direct", 8).in_time)
        item["common_bytes"] += 1
        self.assertFalse(assess(item, "direct", 8).in_time)
        for route in ROUTES:
            self.assertAlmostEqual(
                assess(item, route, 8).seconds
                - assess(item | {"common_bytes": 0}, route, 8).seconds,
                4.001,
            )
        self.assertEqual(totals([item])["original"], 284001)
        self.assertEqual(totals([item])["text"]["bytes"], 304001)

    def test_losses(self):
        n = {"id": 1, "pair": 0, "problem": "HTTP 404"}
        missing = combine(sample(0), n)
        self.assertFalse(missing["acquired"])
        invalid = combine(
            sample(0) | {"age_s": None}, {"id": 1, "pair": 0, "published_bytes": 2000}
        )
        self.assertTrue(invalid["acquired"])
        for case in (missing, invalid):
            for route in ROUTES:
                self.assertFalse(assess(case, route).in_time)
                self.assertIsNone(case[route + "_seconds"])
        self.assertEqual(totals([missing, invalid])["navigation"], 2000)

    def test_outcome(self):
        valid = [joined(i) for i in range(336)]
        self.assertEqual(
            report(valid, primary=True, draws=100)["decision"], "PROMISING"
        )
        larger = [joined(i, 400000) for i in range(336)]
        self.assertEqual(report(larger, primary=True, draws=100)["decision"], "STOP")
        for i in range(24):
            valid[i].update(acquired=False, age_s=None)
        self.assertTrue(coverage(valid)["eligible"])
        self.assertEqual(report(valid, primary=True, draws=100)["decision"], "STOP")
        valid[24].update(acquired=False, age_s=None)
        valid[25].update(acquired=False, age_s=None)
        self.assertTrue(coverage(valid)["eligible"])
        valid[26].update(acquired=False, age_s=None)
        self.assertEqual(
            report(valid, primary=True, draws=100)["decision"], "INCONCLUSIVE"
        )

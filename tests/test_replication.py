from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from replication_analysis import DIRECT, GENERIC, STACKED, flatten, intervals, report
from replication_select import OUT, choose


def fixture(row, paired=True, literal=False):
    inp = {
        **row,
        "published_bytes": 1000,
        "crx_bytes": 3000,
        "source_sha256": "a" * 64,
        "receiver": "TRIMBLE SYNTHETIC",
        "rinex": "3.04",
    }
    t = {"wall_s": 0.0005, "cpu_s": 0.0004}
    details = {
        k: {"status": 0, "warnings": 0}
        for k in ("encoder", "decoder", "compare", "compare_restored")
    }
    template = {"encode": t, "decode": t, "verified": True}
    m = {key: {**template, "size": 800} for key in GENERIC}
    for key in DIRECT:
        m[key] = {**template, **details, "size": 650, "verified": paired}
    if paired:
        for key in STACKED:
            m[key] = {**template, "size": 610}
    m["rxp"] = {**template, "size": 510}
    m["delivery"] = {
        **template,
        "size": 1088 if literal else 520,
        "recipe": "stored" if literal else "gzip-go-1.27.5",
    }
    entry = {
        "id": inp["id"],
        "site": inp["site"],
        "attempt": 1,
        "input_sha256": inp["source_sha256"],
        "methods": m,
        "paired": paired,
        "reference_input": "original",
        "total_cpu_s": 1,
        "total_wall_s": 2,
    }
    return inp, entry


class Reproduction(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = choose(json.loads((OUT / "inventory.json").read_bytes()))
        if cls.rows != json.loads((OUT / "selection.json").read_bytes()):
            raise ValueError("Selection drifted")

    def test_artificial_pass(self):
        rows = [flatten(*fixture(r)) for r in self.rows]
        ans = report(rows, draws=25)
        self.assertTrue(ans["all_gates_met"])
        self.assertEqual(ans["groups"]["BKG"]["exact_wins"], 144)
        self.assertEqual(ans["groups"]["GA"]["aggregate_delivery_gain"], 0.48)
        self.assertEqual(intervals(rows, "volume", draws=8), [0.48, 0.48])
        self.assertEqual(rows[0]["best_bytes"], 610)

    def test_cannot_drop_literals_or_rejected_comparisons(self):
        rows = [
            flatten(*fixture(r, paired=i >= 10, literal=i < 30))
            for i, r in enumerate(self.rows)
        ]
        ans = report(rows, draws=8)
        self.assertFalse(ans["all_gates_met"])
        self.assertEqual(ans["groups"]["BKG"]["sites"], 144)
        self.assertFalse(ans["sufficient_coverage"])  # entire date lost
        self.assertEqual(ans["groups"]["BKG"]["paired"], 134)
        self.assertEqual(ans["groups"]["BKG"]["exact_wins"], 114)
        self.assertEqual(ans["groups"]["BKG"]["delivery"], 30 * 1088 + 114 * 520)
        rows = [
            flatten(*fixture(r, paired=i % 16 != 0, literal=i % 5 == 1))
            for i, r in enumerate(self.rows)
        ]
        ans = report(rows, draws=8)
        self.assertTrue(ans["sufficient_coverage"])
        self.assertFalse(ans["acceptance"]["archive_recipe"])
        self.assertFalse(ans["acceptance"]["archive_wins_over_all_acquired"])

    def test_false_verification_and_unequal_credit(self):
        inp, entry = fixture(self.rows[0])
        entry["methods"]["srnx_zstd9"]["size"] = 450
        self.assertLess(flatten(inp, entry)["exact_vs_best"], 0)
        entry["methods"]["srnx_zstd9"]["verified"] = False
        with self.assertRaises(ValueError):
            flatten(inp, entry)
        inp, entry = fixture(self.rows[1])
        entry["methods"]["scan"]["compare_restored"]["status"] = 3
        with self.assertRaises(ValueError):
            flatten(inp, entry)
        inp, entry = fixture(self.rows[1])
        entry["methods"]["delivery"]["verified"] = False
        with self.assertRaises(ValueError):
            flatten(inp, entry)


if __name__ == "__main__":
    unittest.main()

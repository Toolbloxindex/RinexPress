"""Coverage, tie, treatment and sequential stack cost controls."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from rival_analysis import decision, shifts
from rival_select import select
from rival_spec import CANDIDATES, DIRECT, best, complete, methods, stages
from rival_stats import describe, pair_stats


def fixture():
    methods_map = {}
    for k in (*methods("deep"), *CANDIDATES):
        m = {
            "verified": True,
            "size": 1000,
            "encode": {"cpu_s": 3, "wall_s": 4},
            "decode": {"cpu_s": 1, "wall_s": 2},
            "extract": {"cpu_s": 0.5, "wall_s": 0.5},
            "recipe": "gzip-classic-32k",
        }
        if k in DIRECT:
            for tag in ("encoder", "decoder", "compare", "compare_restored"):
                m[tag] = {"status": 0}
        methods_map[k] = m
    return {
        "index": 0,
        "methods": methods_map,
        "published_bytes": 1100,
        "reference_input": "converted",
        "corrected_reference": False,
        "conversion_time": {"cpu_s": 0.25, "wall_s": 0.50},
    }


def summary(n):
    stats = {"aggregate": 0.01, "median": 0.05, "wins": 3 * n // 4}
    return {"selected": n, "paired": n, "profiles": {"rxp": {"vs_minimum": stats}}}


class Rivals(unittest.TestCase):
    def test_strata(self):
        panel = select()
        self.assertEqual(len(panel), 101)
        self.assertEqual(len({r["group"] for r in panel[:96]}), 96)
        self.assertEqual(sum(r["deep"] for r in panel), 29)
        self.assertEqual(sum(r["stress"] for r in panel), 5)
        self.assertEqual(len(methods("prior")), 15)
        self.assertEqual(len(methods("orders")), 20)
        self.assertEqual(len(methods("ppmd")), 24)
        self.assertEqual(len(methods("deep")), 36)

    def test_thresholds(self):
        a, b = summary(96), summary(24)
        self.assertEqual(decision(a, b, True)[0], "PROMISING")
        b["paired"] = 23
        b["profiles"]["rxp"]["vs_minimum"]["wins"] = 17
        self.assertEqual(decision(a, b, True)[0], "STOP")
        b["paired"] = 22
        self.assertEqual(decision(a, b, True)[0], "INCONCLUSIVE")
        self.assertEqual(decision(a, summary(24), False)[0], "INCONCLUSIVE")
        a["profiles"]["rxp"]["vs_minimum"]["aggregate"] = 0
        self.assertEqual(decision(a, summary(24), True)[0], "STOP")

    def test_fair_ladder(self):
        r = fixture()
        r["methods"]["rxp"]["size"] = 100
        r["methods"]["all"]["size"] = 900
        r["methods"]["scan_ppmd8"]["size"] = 840
        r["methods"]["srnx_zstd22"]["size"] = 810
        self.assertEqual(
            [best(r, k)[1] for k in ("prior", "orders", "ppmd", "deep")],
            [1000, 900, 840, 810],
        )
        self.assertEqual(shifts([r], "deep")["orders"]["aggregate"], 0.1)
        self.assertEqual(
            describe([r], "ppmd", CANDIDATES)["profiles"]["rxp"]["vs_minimum"]["wins"],
            1,
        )

    def test_failures_excluded(self):
        r = fixture()
        r["methods"]["all_ppmd8"]["verified"] = False
        self.assertTrue(complete(r, "orders"))
        self.assertFalse(complete(r, "ppmd"))
        self.assertEqual(describe([r], "ppmd", CANDIDATES)["paired"], 0)
        with self.assertRaises(ValueError):
            best(r, "ppmd")
        r["methods"]["srnx"]["compare_restored"]["status"] = 1
        with self.assertRaises(ValueError):
            complete(r, "prior")

    def test_preprocessing_stack_and_tie(self):
        r = fixture()
        self.assertEqual(stages(r, "srnx_zstd19", "encode"), 6.25)
        self.assertEqual(stages(r, "srnx_zstd19", "decode"), 2)
        self.assertEqual(stages(r, "rxp", "encode"), 3)
        self.assertEqual(stages(r, "published", "decode"), 0)
        self.assertEqual(pair_stats([(5, 5), (5, 7)])["ties"], 1)
        self.assertEqual(pair_stats([(5, 5), (5, 7)])["wins"], 1)


if __name__ == "__main__":
    unittest.main()

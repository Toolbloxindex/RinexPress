"""Synthetic accounting tests. No network, native libraries or station files required."""

import math
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import analyze as a


def record(i=0, good=True):
    # Integer test sizes, including the archive header. Published = 1000, payload = 2 MB.
    p = {
        "id": i,
        "site": f"{i:04d}",
        "station": f"{i:04d}00XYZ",
        "group": f"2025/{i // 8 + 1:03d}",
        "cohort": a.PRIMARY if i < 96 else a.EXTERNAL,
        "receiver": "MFG One",
        "rinex": "3.05",
        "published_bytes": 1000,
        "crx_bytes": 2000000,
        "source_sha256": "fixture",
    }

    def method(n):
        return {
            "size": n,
            "verified": True,
            "encode": {"wall_s": 0.4, "cpu_s": 0.3},
            "decode": {"wall_s": 0.38, "cpu_s": 0.28},
        }

    m = {k: method(980) for k in (*a.GENERIC, *a.ABLATIONS, *a.STACKED)}
    m.update(
        rxp=method(630),
        delivery={**method(700), "recipe": "test"},
        srnx=method(750),
        scan=method(700),
        scan_xz6=method(665),
        xz6=method(900),
    )
    if not good:
        m["scan"] = {"verified": False, "encode": m["scan"]["encode"]}
        for k in a.STACKED:
            del m[k]
    return p, {
        "id": i,
        "site": p["site"],
        "methods": m,
        "input_sha256": "fixture",
        "total_wall_s": 2.0,
        "paired": good,
    }


def fixture(exclude=()):
    inputs, entries = zip(*(record(i, i not in exclude) for i in range(120)))
    rows = [a.make_row(p, q) for p, q in zip(inputs, entries)]
    return rows, entries


class AccountingTests(unittest.TestCase):
    def test_denominators(self):
        r = a.make_row(*record())
        self.assertEqual((r["best_method"], r["best_bytes"]), ("scan_xz6", 665))
        self.assertEqual(r["direct_bytes"], 700)
        self.assertEqual(r["generic_bytes"], 900)
        self.assertEqual(r["gain"], 35 / 665)
        self.assertEqual(r["direct_gain"], 0.1)
        self.assertEqual(r["encode_MBps"], 5.0)
        self.assertEqual(r["delivery_gain"], 0.30)
        p, q = record()
        p["published_bytes"] = 500
        lower = a.make_row(p, q)
        self.assertEqual(lower["best_method"], "published")
        self.assertLess(lower["gain"], 0)

    def test_bad_pair_cannot_help(self):
        p, q = record(good=False)
        q["methods"]["delivery"].update(size=1088, recipe="literal")
        fail = a.make_row(p, q)
        self.assertIsNone(fail["gain"])
        self.assertIsNone(fail["best_bytes"])
        self.assertEqual(a.summarize([fail])["paired"], 0)
        s = a.summarize([fail, a.make_row(*record(1))])
        self.assertEqual((s["wins"], s["paired"], s["selected_with_data"]), (1, 1, 2))
        self.assertAlmostEqual(s["delivery_aggregate_gain"], (2000 - 1788) / 2000)
        self.assertEqual(s["gross_published"], 2000)
        self.assertEqual(s["paired_sums"]["published_bytes"], 1000)

    def test_record_corruption(self):
        for k in ("delivery", "rxp", "zstd19", "scan_brotli9", "no_common"):
            p, q = record()
            q["methods"][k]["verified"] = False
            with self.assertRaises(ValueError):
                a.make_row(p, q)
        p, q = record()
        q["input_sha256"] = "wrong"
        with self.assertRaises(ValueError):
            a.make_row(p, q)
        for k, bad in (("cpu_s", math.nan), ("wall_s", 0.0)):
            p, q = record()
            q["methods"]["rxp"]["encode"][k] = bad
            with self.assertRaises(ValueError):
                a.make_row(p, q)

    @patch.object(a, "N_BOOT", 50)
    def test_preregistered_thresholds(self):
        r, e = fixture([0, 8, 16, 24, 32, 40, 48, 56, 96, 98, 100, 102])
        report = a.report(r, {}, e)
        self.assertTrue(report["all_gates_met"])
        self.assertEqual(report["positive_days"], 12)
        self.assertEqual(report["cohorts"][a.PRIMARY]["wins"], 88)
        self.assertEqual(report["cohorts"][a.EXTERNAL]["paired"], 20)
        self.assertEqual(
            report["cohorts"][a.PRIMARY]["day_site_median_ci95"], [35 / 665] * 2
        )
        r[0]["delivery_bytes"] += 1
        self.assertFalse(
            a.report(r, {}, e)["acceptance"]["source_savings_including_fallback"]
        )
        r, e = fixture(range(8))
        self.assertFalse(a.report(r, {}, e)["sufficient_pairs"])
        r, e = fixture(range(96, 101))
        self.assertFalse(a.report(r, {}, e)["sufficient_pairs"])
        r, e = fixture(range(120))
        self.assertFalse(a.report(r, {}, e)["all_gates_met"])
        self.assertFalse(a.report([], {}, [])["all_gates_met"])

    def test_tie_is_not_a_win(self):
        p, q = record()
        q["methods"]["rxp"]["size"] = 665
        row = a.make_row(p, q)
        self.assertEqual(a.summarize([row])["wins"], 0)
        self.assertEqual(row["gain"], 0)


if __name__ == "__main__":
    unittest.main()

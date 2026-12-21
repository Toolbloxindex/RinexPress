"""Synthetic files only. Exercise the dispatch contract independently of compression quality."""

import gzip
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from fixture import synthetic
from guard import LIMIT, choose, decide, preflight, reader
from guard_analysis import decide as assess


class Dispatch(unittest.TestCase):
    def setUp(self):
        self.text = synthetic(4, 8)
        self.original = gzip.compress(self.text, mtime=111)
        self.codec = reader()
        self.archive = self.codec._frame(
            self.codec.STORED, 0, b"", self.original, self.original
        )

    def test_orders(self):
        self.assertEqual(preflight(self.original)["category"], "ordinary")
        changed = gzip.compress(self.text.replace(b"3&", b"2&", 16))
        self.assertEqual(preflight(changed)["category"], "mixed")
        self.assertNotEqual(
            preflight(gzip.compress(synthetic(1, 1)))["category"], "mixed"
        )
        self.assertNotEqual(preflight(b"bad")["category"], "mixed")
        self.assertNotEqual(preflight(self.original[:5])["category"], "mixed")
        with self.assertRaises(ValueError):
            preflight(b" " * (LIMIT + 1))

    def test_size(self):
        opts = {"compatible": True, "verified": True}
        for base in (1, 88, 1024, 99999):
            for value in (1, base, base + 1, 777, 1024):
                for overhead in (0, 1, 1024, base):
                    answer = choose(base, value, extra=overhead, **opts)
                    self.assertEqual(
                        answer, "candidate" if value + overhead < base else "original"
                    )
        self.assertEqual(choose(1030, 5, extra=1024, **opts), "candidate")
        self.assertEqual(choose(1029, 5, extra=1024, **opts), "original")
        self.assertEqual(choose(1030, 5, verified=False, compatible=True), "original")
        self.assertEqual(choose(1030, 5, verified=True, compatible=False), "original")
        with self.assertRaises(ValueError):
            choose(33, 5, extra=-1, **opts)

    def test_contract(self):
        for product in ("crx", "original"):
            status = decide(
                self.original, self.archive, product=product, compatible=True
            )
            self.assertEqual(status["send"], "original")
            self.assertEqual(
                status["receiver"], "gunzip" if product == "crx" else "unchanged"
            )
            self.assertTrue(status["candidate_verified"])
            self.assertEqual(status["wire_bytes"], len(self.original))
            with self.assertRaises(ValueError):
                decide(
                    self.original[:-3], self.archive, product=product, compatible=True
                )

    def test_compatibility_and_integrity(self):
        broken = self.archive[:-1] + bytes([self.archive[-1] ^ 1])
        for product in ("crx", "original"):
            status = decide(self.original, broken, product=product)
            self.assertEqual(status["send"], "original")
            self.assertFalse(status["candidate_verified"])
            with self.assertRaises(ValueError):
                decide(self.original, broken, product=product, compatible=True)
            with self.assertRaisesRegex(ValueError, "different bytes"):
                decide(
                    gzip.compress(self.text + b"bad"),
                    self.archive,
                    product=product,
                    compatible=True,
                )

    def test_distinct_headers(self):
        alt = gzip.compress(self.text, mtime=222)
        self.assertTrue(
            decide(alt, self.archive, product="crx", compatible=True)[
                "candidate_verified"
            ]
        )
        with self.assertRaisesRegex(ValueError, "different bytes"):
            decide(alt, self.archive, product="original", compatible=True)

    def test_shortcut_gate(self):
        row = {
            "key": "x",
            "nonshrinking": 1,
            "miss": 0,
            "lost_opportunity": 0,
            "lost_tenth": 0,
            "original": 10,
            "post_check": 10,
            "post_1024": 10,
            "delivery": None,
            "delivery_checked": None,
            "delivery_checked_1024": None,
        }
        self.assertEqual(assess([row] * 2)["verdict"], "INCONCLUSIVE")
        self.assertEqual(
            assess([row] * 9 + [row | {"miss": 1}])["verdict"], "PROMISING"
        )
        self.assertEqual(assess([row] * 8 + [row | {"miss": 1}])["verdict"], "STOP")
        self.assertEqual(
            assess([row] * 8 + [row | {"lost_tenth": 1}])["verdict"], "STOP"
        )
        with self.assertRaises(ValueError):
            assess([row | {"post_1024": 11}])

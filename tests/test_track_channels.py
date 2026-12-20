"""First-epoch diagnostic checks using synthetic labels and orders."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from test_track_screen import fixture
from track_channels import classify, explain, read_labels


class TrackChannels(unittest.TestCase):
    def test_positions(self):
        block = fixture([1, None, 3])
        self.assertEqual(
            explain(block, classify(block)), {"C": {"1": 8}, "S": {"3": 8}}
        )
        block = fixture([0, 2, 3], nl="\r\n")
        self.assertEqual(
            explain(block, classify(block)),
            {"C": {"0": 8}, "L": {"2": 8}, "S": {"3": 8}},
        )
        with self.assertRaises(ValueError):
            explain(block, {**classify(block), "orders": {"3": 8}})

    def test_continuation(self):
        n = b"SYS / # / OBS TYPES"
        first = (b"G   14 " + b" ".join([b"C1C"] * 13)).ljust(60) + n
        last = b"       L1C".ljust(60) + n
        self.assertEqual(
            read_labels(first + b"\r\n" + last)[b"G"], [b"C1C"] * 13 + [b"L1C"]
        )
        for bad in (first, last, first + b"\n" + first):
            with self.assertRaises(ValueError):
                read_labels(bad)

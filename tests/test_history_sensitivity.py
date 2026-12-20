"""Independent arithmetic, timing boundary and failure controls."""

import sys
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from history_sensitivity import (
    BUSY,
    aggregate_intervals,
    attach,
    clock_summary,
    measured,
    omit,
)


def synthetic(site="S1", paired=True):
    row = {
        "id": 0,
        "attempt": 1,
        "site": site,
        "cohort": "S",
        "published_bytes": 1000,
        "delivery_bytes": 550,
        "rxp_bytes": 530,
        "total_cpu_s": 9,
        "total_wall_s": 10,
        "recipe": "gzip-zlib",
        "paired": paired,
        "converted": True,
        "best_bytes": 570,
    }
    entry = {
        "cpu": 2,
        "worker": 0,
        "conversion_time": {"cpu_s": 0.4},
        "methods": {
            "srnx": {"encode": {"cpu_s": 1}, "decode": {"cpu_s": 2}},
            "srnx_zstd19": {
                "encode": {"cpu_s": 1.5},
                "decode": {"cpu_s": 0.5},
                "size": 600,
            },
        },
    }
    for method in ("rxp", "delivery"):
        for stage in ("encode", "decode"):
            row[f"{method}_{stage}_cpu_s"] = 1.25
    if not paired:
        row.update(delivery_bytes=1088, recipe="stored", rxp_bytes=1100)
    return attach(row, entry)


class Diagnostics(unittest.TestCase):
    def test_paired_bootstrap(self):
        a = synthetic() | {"group": "A"}
        b = synthetic("S2") | {"group": "B"}
        bad = synthetic("S3", paired=False) | {"group": "C"}
        ans = aggregate_intervals([a, b, bad], draws=40)
        self.assertEqual(ans["dates"], 2)
        self.assertEqual(ans["ci95"]["delivery_vs_minimum"], [20 / 570] * 2)
        self.assertEqual(ans["ci95"]["text_vs_fixed"], [70 / 600] * 2)
        self.assertIsNone(aggregate_intervals([bad], draws=1))

    def test_paired_and_literal(self):
        ans = measured([synthetic(), synthetic("S2", paired=False)])
        self.assertEqual(ans["keep_original"], 1)
        self.assertEqual(ans["keep_smaller_bytes"], 1550)
        self.assertEqual(ans["all_archive_bytes"], 1638)
        self.assertEqual(ans["text_larger_than_original"], ["S2"])
        self.assertEqual(ans["paired_sums"]["fixed_bytes"], 600)
        self.assertEqual(ans["paired_sums"]["fixed_with_conversion_encode_cpu_s"], 2.9)
        self.assertEqual(ans["delivery_vs_fixed"]["median_decode_cpu_ratio"], 0.5)
        self.assertEqual(ans["rxp_vs_fixed"]["wins"], 1)
        self.assertAlmostEqual(ans["rxp_vs_fixed"]["aggregate"], 70 / 600)
        self.assertAlmostEqual(ans["delivery_vs_fixed"]["vs_minimum"], 20 / 570)
        self.assertNotIn("paired_sums", measured([synthetic(paired=False)]))

    def test_leave_out(self):
        a, b = synthetic(), synthetic("S2")
        b["delivery_bytes"] = 650
        omit_one = omit([a, b], "site", "delivery_bytes")
        self.assertEqual(omit_one["low"]["omitted"], "S1")
        self.assertAlmostEqual(omit_one["high"]["gain"], 20 / 570)
        self.assertIsNone(omit([a, b], "service", "delivery_bytes"))

    def test_timing_boundaries(self):
        start, stop = (int(datetime.fromisoformat(k).timestamp()) for k in BUSY)
        cases = [
            (start - 11, False),
            (start - 10, True),
            (stop - 1, True),
            (stop, False),
        ]
        for t, expected in cases:
            row = synthetic()
            # Avoid needing a complete registered record in this fixture.
            receipt = {"id": 0, "attempts": [[t, 2, 7000]]}
            with patch("history_sensitivity.group_summary", return_value={}):
                timing = clock_summary([row], [receipt])
            self.assertEqual(bool(timing["affected"]), expected)
            receipt["attempts"][0][1] = 4
            with self.assertRaises(ValueError):
                clock_summary([row], [receipt])


if __name__ == "__main__":
    unittest.main()

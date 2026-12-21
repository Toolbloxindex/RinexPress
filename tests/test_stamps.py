"""Artificial clock and byte-identity controls before cached data access."""

import gzip
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from stamp_analysis import decide, detail, elapsed, interval, summarize
from stamp_clock import (
    COMPACT,
    PROGRAM,
    candidates,
    close_epoch,
    headers,
    single_member,
)


def label(tag, date):
    return b"fixture".ljust(40) + date.ljust(20) + tag + b"\n"


def example(rnx=b"20260101 001532 UTC", crx=b"01-Jan-26 02:45", extra=b""):
    raw = (
        label(COMPACT, crx) + label(PROGRAM, rnx) + extra + label(b"END OF HEADER", b"")
    )
    return {
        "key": "quarter/0",
        "cohort": "quarter-fresh",
        "site": "ABCD",
        "date": "2026001",
        "slot": "0000",
        "source": "S",
        "issue": None,
        "earlier": {
            "bytes": 450000,
            "encode_cpu": 0.2,
            "verify_cpu": 0.5,
            "decode_cpu": 0.25,
            "last_ticks": 8990000000,
        },
    } | headers(raw, 0)


def panel(lost=27, missing=0):
    return [
        {
            "key": "quarter/" + str(i),
            "site": str(i % 11),
            "date": "352" if i < 264 else "353",
            "cohort": "quarter-fresh",
            "baseline_s": 200,
            "generation_lag_s": None if i < missing else 200,
            "generation_lower_0_late": int(missing <= i < missing + lost),
        }
        for i in range(528)
    ]


class Clock(unittest.TestCase):
    def test_times(self):
        item = example()
        c = candidates(item, close_epoch("2026001", "0000"))
        self.assertEqual(c, {"generation": (32, 1), "conversion_as_utc": (9000, 60)})
        self.assertEqual(interval(c["generation"]), (30, 35))
        self.assertEqual(interval(c["generation"], 60), (0, 95))
        self.assertEqual(interval(c["conversion_as_utc"]), (8998, 9062))
        self.assertEqual(interval(None), (0, 0))
        self.assertEqual(interval((-3, 1)), (0, 0))
        self.assertNotIn("mtime", c)
        self.assertAlmostEqual(
            elapsed(item["earlier"]), 16 + 450000 * 8 / 16500 + 1024 * 8 / 16500 + 3.75
        )
        self.assertEqual(detail(item)["generation_lower_0_late"], 0)
        self.assertEqual(detail(item)["conversion_as_utc_lower_0_late"], 1)
        self.assertEqual(
            detail(example(b"20260101 001700 UTC"))["generation_lower_0_late"], 1
        )

    def test_bad_date(self):
        for date in (
            b"31-Dec-25 23:59",
            b"20260101 000000 LCL",
            b"20260230 000000 UTC",
            b"20261301 000000 UTC",
            b"20260101 000000 GPS",
            b"20260101 000000",
        ):
            self.assertIsNone(detail(example(rnx=date))["generation_lag_s"])
        self.assertIsNone(
            detail(example(crx=b"10-Bad-26 12:00"))["conversion_as_utc_lag_s"]
        )
        self.assertEqual(
            example(extra=label(PROGRAM, b"20260101 000000 UTC"))["rnx"]["state"],
            "duplicate",
        )

    def test_rollover(self):
        item = example(rnx=b"20270101 000001 UTC")
        item.update(date="2026365", slot="2345", s3="2027-01-01T00:00:08.000Z")
        clock = detail(item)
        self.assertEqual(clock["generation_lag_s"], 1)
        self.assertEqual(clock["modified_lag_s"], 8)

    def test_order_and_comments(self):
        item = example(extra=b"REPROCESSED".ljust(60) + b"COMMENT\n")
        x = detail(item)
        self.assertEqual(x["reprocessing_comments"], 1)
        self.assertEqual(x["generation_to_conversion_as_utc_after_hour"], 1)
        early = detail(example(crx=b"31-Dec-25 21:00"))
        self.assertEqual(early["generation_to_conversion_as_utc_before"], 1)
        summary = summarize([x, early], True)
        self.assertEqual(summary["generation"]["conservative"]["30"], 2)
        self.assertEqual(summary["generation_to_conversion_as_utc"]["after_hour"], 1)
        self.assertEqual(summary["generation_to_conversion_as_utc"]["reversed"], 1)

    def test_bytes(self):
        member = gzip.compress(b"abc", mtime=0)
        self.assertEqual(single_member(member), b"abc")
        for bad in (member + member, member + b"\n", member[:-2]):
            with self.assertRaises(ValueError):
                single_member(bad)
        with self.assertRaises(ValueError):
            single_member(member, limit=2)
        with self.assertRaises(ValueError):
            headers(b"bad", 0)

    def test_gate(self):
        self.assertEqual(decide(panel())["verdict"], "PROMISING")
        self.assertEqual(decide(panel(26))["verdict"], "STOP")
        self.assertEqual(decide(panel(27, 52))["verdict"], "PROMISING")
        self.assertEqual(decide(panel(27, 53))["verdict"], "INCONCLUSIVE")
        with self.assertRaises(ValueError):
            decide(panel()[:-1])

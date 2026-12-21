"""Artificial capacities, source waits and complete statistical support."""

import sys
import unittest
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from cadence_analysis import hourclock, measure_slot
from cadence_inventory import NS, delay_ns, page_values
from cadence_model import (
    CLOSE,
    PRIMARY,
    SEQUENCES,
    Job,
    Object,
    Sample,
    combine,
    gate,
    minimum_rate,
    multiplicities,
    predicted,
    resample,
    schedule,
    simulate,
    tails,
    weighted_finish,
)


def fake():
    observed = [
        Object(
            f"X{i}",
            "S",
            1_000_000,
            100,
            Sample(1_000_000, 400_000 + i * 1000, NS, NS // 4),
        )
        for i in range(8)
    ]
    return [
        *observed,
        Object("Y", "S", 1_000_000, -1, None),
        Object("Z", "R", 1_000_000, 901 * NS, None),
    ]


class TestCadence(unittest.TestCase):
    def test_wire(self):
        full = Job(225000000, 0, 0, 0)
        later = Job(225000001, 0, 0, 0)
        self.assertEqual(simulate([full], PRIMARY)["finish_ns"], CLOSE)
        self.assertGreater(simulate([later], PRIMARY)["finish_ns"], CLOSE)
        self.assertEqual(minimum_rate([full]), 2000)
        self.assertEqual(minimum_rate([later]), 2001)
        self.assertIsNone(minimum_rate([Job(1, 901 * NS, 0, 0)]))
        self.assertEqual(predicted(2, Sample(3, 2, 1, 7)), Sample(2, 2, 1, 5))

    def test_pending_feedback(self):
        series = [Job(1, 0, 10000, 0), Job(1, 0, 0, 0), Job(1, 0, 0, 0)]
        result = simulate(series, 2000)
        self.assertEqual(result["serial_ns"], 22000)
        self.assertEqual(result["ideal_ns"], 12000)
        self.assertEqual(result["finish_ns"], 18000)
        self.assertEqual(simulate([Job(0, 0, 0, 23)], 2000)["finish_ns"], 23)

    def test_clocks(self):
        name = "TEST00AUS_S_20263652345_15M_01S_MO.crx.gz"
        self.assertEqual(delay_ns(name, "2027-01-01T00:00:00Z"), 0)
        self.assertEqual(delay_ns(name, "2026-12-31T23:59:59.500Z"), -NS // 2)
        lagged = schedule(fake(), timing="modified")
        self.assertEqual(lagged[0].release, 0)
        self.assertEqual(lagged[-1].release, 901 * NS)
        self.assertGreater(simulate(lagged, 2000)["finish_ns"], CLOSE)
        with self.assertRaises(ValueError):
            delay_ns(name, "2027-01-01T00:00:00")

    def test_carry(self):
        slot = [
            Object(f"S{i}", "S", 30_000_000, 0, Sample(30_000_000, 15_000_000, NS, NS))
            for i in range(8)
        ]
        hourly = hourclock("test", [slot] * 4)
        raw = next(
            x
            for x in hourly
            if x["route"] == "direct"
            and x["timing"] == "ready"
            and x["kbps"] == PRIMARY
        )
        self.assertEqual(raw["past_hour_s"], 240)
        self.assertFalse(raw["clear"])

    def test_stress(self):
        good = [CLOSE] * 30 + [CLOSE + 1] * 2
        raw = [CLOSE] * 16 + [CLOSE + 1] * 16
        pressure = [4 * CLOSE - 1] * 8
        self.assertEqual(gate(100, 65, raw, good, pressure)["decision"], "PROMISING")
        self.assertEqual(gate(100, 66, raw, good, pressure)["decision"], "STOP")
        pressure[0] = 4 * CLOSE
        self.assertEqual(gate(100, 65, raw, good, pressure)["decision"], "STOP")

    def test_population(self):
        items = fake()
        baseline = schedule(items)
        fallback = schedule(items, "supported")
        self.assertEqual(fallback[-1], Job(1_000_000, 0, 0, 0))
        self.assertEqual(fallback[-2], baseline[-2])
        stressed = schedule(items, "stress")
        self.assertEqual(stressed[0].size, 500256)
        self.assertEqual(stressed[0].prepare, 1250000000)
        projected = weighted_finish(
            [(r.raw, r.measured) for r in items], Sample(1_000_000, 403500, NS, NS // 4)
        )
        self.assertEqual(projected, simulate(baseline, PRIMARY)["finish_ns"])
        histogram, spread = resample([items] * 4)
        self.assertEqual(histogram, Counter({4: SEQUENCES}))
        self.assertEqual(spread[0]["within"], SEQUENCES)
        detail, _, _ = measure_slot("day", "0000", items, spread[0])
        self.assertFalse(detail["zero_cost_with_wait"])
        self.assertEqual(detail["objects_already_late"], 1)
        self.assertEqual(detail["raw_bytes"], 10000000)

    def test_exact(self):
        ways = list(multiplicities())
        self.assertEqual(len(ways), 6435)
        self.assertEqual(sum(m for draw, m in ways), SEQUENCES)
        self.assertEqual(tails(Counter({0: 1, 1: 38, 2: 1}), 40), [0, 1])
        extreme = combine([Counter({4: SEQUENCES})] * 8)
        self.assertEqual(extreme["central"], [32, 32])
        self.assertEqual(int(extreme["denominator"]), 8**64)

    def test_independent_xml(self):
        blob = b"""<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">
        <Prefix>public/highrate/2026/010/02/</Prefix><IsTruncated>false</IsTruncated>
        <KeyCount>1</KeyCount><Contents><Key>public/highrate/2026/010/02/CLCK00AUS_S_20260100200_15M_01S_MO.crx.gz</Key>
        <Size>400</Size><LastModified>2026-01-10T02:17:00.000Z</LastModified></Contents></ListBucketResult>"""
        actual = list(page_values(blob, "2026010", False))
        self.assertEqual(actual[0]["bytes"], 400)
        self.assertEqual(
            delay_ns(actual[0]["filename"], actual[0]["last_modified"]), 120 * NS
        )
        for malformed in [
            b"<!DOCTYPE html>" + blob,
            blob.replace(b"<Size>400", b"<Size>-1"),
            blob.replace(b"<KeyCount>1", b"<KeyCount>0"),
        ]:
            with self.assertRaises(ValueError):
                list(page_values(malformed, "2026010", False))

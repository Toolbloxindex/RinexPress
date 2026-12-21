"""Artificial Compact RINEX epochs, framing, dependency checks and link boundaries."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from early_compare import (
    ROUTES,
    STEP,
    TICKS,
    archive,
    emit,
    epoch_ends,
    jobs,
    receive,
    replay,
)
from early_model import CLOSE, LIMIT, NS, RESERVE, baseline, schedule, wire
from fixture import synthetic

GZ = b"\x1f\x8b\x08\x00\x01\x02\x03\x04\x00\x03"


def fixture():
    # Keep the canonical CRX layout but inflate observation rows for multiple blocks.
    raw = synthetic(30, 30)
    raw = b"".join(
        v + (b" " * 480 if i > 6 and v else b"") + b"\n"
        for i, v in enumerate(raw.splitlines())
    )
    clock = {
        "count": 30,
        "first_ticks": 0,
        "last_ticks": 870 * TICKS,
        "complete_grid": False,
    }
    timeline = epoch_ends(raw, "2026004", "0000", clock)
    return raw, archive._gzip(GZ, archive._deflate128(raw), raw), timeline


def data(size, closed=True, ticks=0, cpu=0):
    return {
        "receiver_ns": 0,
        "jobs": [
            {"wire_bytes": size, "sender_ns": cpu, "close": closed, "ticks": ticks}
        ],
    }


class Early(unittest.TestCase):
    def test_artificial(self):
        raw, original, timeline = fixture()
        self.assertGreater(len(raw), 3 * STEP)
        for mode in ROUTES:
            result = replay(original, raw, timeline, mode)
            jobs_ = result["jobs"]
            self.assertTrue(jobs_[-1]["close"])
            if mode != "body":
                self.assertEqual(
                    len(original) + 1024 + 64 * len(jobs_),
                    sum(j["wire_bytes"] for j in jobs_),
                )
            if mode == "held":
                self.assertNotEqual(jobs_[0]["block"], 0)

    def test_change_in_count(self):
        lines = synthetic(2, 2).splitlines(keepends=True)
        lines[11] = lines[11].rstrip(b"\n").ljust(34) + b"1\n"
        raw = b"".join(lines[:-1])
        clock = {
            "count": 2,
            "first_ticks": 0,
            "last_ticks": 30 * TICKS,
            "complete_grid": False,
        }
        self.assertEqual(epoch_ends(raw, "2026004", "0000", clock)[1][-1], len(raw))
        with self.assertRaises(ValueError):
            epoch_ends(raw, "2026004", "0000", {})
        lines[11] = b"\n"
        with self.assertRaises(ValueError):
            epoch_ends(b"".join(lines), "2026004", "0000", clock)

    def test_truncation(self):
        with self.assertRaisesRegex(ValueError, "Truncated epoch"):
            epoch_ends(
                synthetic(2, 2).rsplit(b"\n", 2)[0] + b"\n", "2026004", "0000", {}
            )

    def test_boundary_and_held(self):
        for size in (STEP - 1, STEP, STEP + 1):
            known = jobs(
                size,
                10,
                [STEP, size] if size > STEP else [size],
                [10, 20] if size > STEP else [10],
                "known",
            )
            self.assertEqual(len(known), 1 if size <= STEP else 2)
            self.assertEqual(known[0]["ticks"], 10 if size <= STEP else 20)
        held = jobs(4 * STEP, STEP - 32768 + 1, [4 * STEP], [10], "held")
        self.assertEqual([x["block"] for x in held], [2, 0, 1, 3])
        self.assertEqual([x["close"] for x in held], [False, True, True, True])
        held = jobs(4 * STEP, STEP - 32768, [4 * STEP], [10], "held")
        self.assertEqual(held[0]["block"], 1)

    def test_packet_failures(self):
        raw, original, (header, offsets, times) = fixture()
        for mode in ROUTES:
            queue = jobs(len(raw), header, offsets, times, mode)
            frames = [
                emit(i, job, raw, original, header, mode) for i, job in enumerate(queue)
            ]
            with self.assertRaises(ValueError):
                receive([frames[1], frames[0]] + frames[2:], mode)
            with self.assertRaises(ValueError):
                receive(frames[:-1], mode)
            first = bytearray(frames[0])
            first[-1] ^= 1
            with self.assertRaises(ValueError):
                receive([bytes(first)] + frames[1:], mode)
            final = bytearray(frames[-1])
            final[-1024] ^= 1
            with self.assertRaises(ValueError):
                receive(frames[:-1] + [bytes(final)], mode)

    def test_unstable_header(self):
        raw, original, timeline = fixture()
        changed = bytearray(raw)
        changed[5] ^= 1
        for mode in ROUTES:
            with self.assertRaises(ValueError):
                replay(original, bytes(changed), timeline, mode)

    def test_deadline(self):
        target = CLOSE + LIMIT
        exact = schedule(data(285), 8, 0)
        self.assertEqual(exact.finish(0), target)
        self.assertEqual(exact.latest(target), CLOSE)
        self.assertIsNone(schedule(data(286), 8, 0).before_close(target))
        self.assertEqual(schedule(data(286, False), 8, 0).before_close(target), NS)
        with self.assertRaises(ValueError):
            exact.finish(-1)
        with self.assertRaises(ValueError):
            schedule(data(10), 8, -1)

    def test_overlap(self):
        case = data(20, False, 2 * TICKS, NS)
        case["jobs"].extend(data(2, False, 3 * TICKS, NS)["jobs"])
        plan = schedule(case, 8, 0)
        self.assertEqual(plan.finish(CLOSE), (2 + 5 + 20 + 2 + 15) * NS)
        self.assertEqual(plan.finish(0), CLOSE + 37 * NS)
        self.assertEqual(plan.latest(plan.ready_finish), 7 * NS)
        self.assertIsNone(plan.latest(plan.ready_finish - 1))
        self.assertEqual(
            schedule(case, 8, 60).ready_finish, plan.ready_finish + 60 * NS
        )

    def test_late_epoch(self):
        late = data(1, True, 899 * TICKS)
        self.assertEqual(schedule(late, 8, 30).finish(CLOSE), CLOSE + 45 * NS)
        self.assertEqual(schedule(late, 8, 30).finish(0), CLOSE + 45 * NS)

    def test_post_close(self):
        cost = {"cpu_s": 1.0}
        row = {
            "published_bytes": 1,
            "methods": {
                "delivery": {"size": 2, "encode": cost, "verify": cost, "decode": cost}
            },
        }
        ref = baseline(row, 8)
        self.assertEqual(ref["direct"], CLOSE + RESERVE + NS)
        self.assertEqual(ref["delivery"], CLOSE + RESERVE + (2 + 1024 + 11) * NS)
        self.assertEqual(wire(1, 3), 2666666667)


if __name__ == "__main__":
    unittest.main()

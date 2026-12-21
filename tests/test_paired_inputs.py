"""Verify the assignment, independence checks and synthetic paired inputs."""

import gzip
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from fixture import synthetic
from paired_fetch import fixed, inspect, pairs, prior_digests, review, verify


def navigation():
    body = (
        f"{'     3.04           NAVIGATION DATA     M':60}RINEX VERSION / TYPE\n"
        f"{'':60}END OF HEADER\n"
        "G01 2026 01 04 00 00 00 0.000000000000D+00\n"
    )
    return body.encode()


class TestPairedInputs(unittest.TestCase):
    def test_schedule(self):
        rows = fixed()
        self.assertEqual(len(list(pairs(rows))), 336)
        rows[1], rows[3] = rows[3], rows[1]
        with self.assertRaises(ValueError):
            list(pairs(rows))
        self.assertEqual(
            {k: len(v) for k, v in prior_digests().items()},
            {"source_sha256": 2109, "crx_sha256": 2109},
        )

    def test_pair_kinds(self):
        obs, nav = fixed()[:2]
        old = {"source_sha256": set(), "crx_sha256": set()}
        packet = gzip.compress(navigation())
        n = inspect(packet)
        o = inspect(gzip.compress(synthetic(3, 2)))
        self.assertEqual(n["kind"], "navigation")
        self.assertEqual(o["kind"], "observations")
        self.assertEqual(review(obs, n, old)["problem"], "Wrong product")
        self.assertEqual(review(nav, o, old)["problem"], "Wrong product")
        for _ in range(2):
            r = review(nav, n, old)
            self.assertNotIn("problem", r)
            verify(r, packet)
        with self.assertRaises(ValueError):
            verify(r, packet[:-1] + b"z")
        self.assertNotIn("problem", review(obs, o, old))
        for info in (o, o | {"source_sha256": "unique"}, o | {"crx_sha256": "unique"}):
            self.assertEqual(review(obs, info, old)["problem"], "Repeated input digest")

    def test_bad_navigation(self):
        body = navigation()
        for data in (
            gzip.compress(body)[:-1],
            gzip.compress(body[:-45]),
            gzip.compress(body.replace(b"G01", b"?!z")),
            gzip.compress(body.replace(b"NAVIGATION DATA", b"SAVIGATION DATA")),
            gzip.compress(body.replace(b"END OF HEADER", b"")),
            gzip.compress(b""),
        ):
            with self.assertRaises(ValueError):
                inspect(data)

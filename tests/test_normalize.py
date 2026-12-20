"""Diagnostic conversion only. The locked benchmark never normalizes observations."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from normalize import normalize

HDR = (
    b"     3.05           OBSERVATION DATA    M                   RINEX VERSION / TYPE\n"
    b"G 3 IRRELEVANT                                              COMMENT\n"
    b"                                                            END OF HEADER\n"
)


def epoch(flag, n):
    return f"> 2026 01 04 00 00  0.0000000  {flag}{n:3}\n".encode()


class NormalizeTests(unittest.TestCase):
    def test_only_observation_identifiers(self):
        prefix = (
            HDR
            + epoch(4, 1)
            + b"G 2                                                         COMMENT\n"
        )
        data = prefix + epoch(0, 2) + b"G 3   1234\nR01   1111\n"
        restored, stats = normalize(data)
        self.assertEqual(restored, prefix + epoch(0, 2) + b"G03   1234\nR01   1111\n")
        self.assertEqual(stats["events"], 1)
        self.assertEqual(stats["satellite_lines"], 2)
        self.assertEqual(stats["normalized"], 1)
        self.assertEqual(normalize(restored)[0], restored)

    def test_reject_invalid_or_colliding_names(self):
        for bad in [b"G 3   12\nG03   12\n", b"GNX\nG07\n", b"G01\n"]:
            with self.assertRaises(ValueError):
                normalize(HDR + epoch(0, 2) + bad)


if __name__ == "__main__":
    unittest.main()

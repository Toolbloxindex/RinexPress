"""First-epoch order screening checks independent of compression outcomes."""

import gzip
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from track_select import classify, exclusions, selection


def fixture(orders, *, nl="\n", n=8, system="G", complete=True):
    header = [
        "3.0".ljust(60) + "CRINEX VERS   / TYPE",
        "G    3 C1C L1C S1C".ljust(60) + "SYS / # / OBS TYPES",
        " " * 60 + "END OF HEADER",
    ]
    text = "> 2025 04 10 00 00  0.0000000  0" + f"{n:3d}"
    text = text.ljust(41) + "".join(f"{system}{i + 1:02d}" for i in range(n))
    obs = " ".join(f"{v}&-123" if v is not None else "" for v in orders)
    # Include lower-order lookalikes outside the declared observation fields.
    rows = [text, "1&12345"] + [obs + " 1&55555"] * n + [" "]
    return gzip.compress(
        nl.join(header + (rows if complete else rows[:-2])).encode("ascii")
    )


class OrderScreen(unittest.TestCase):
    def test_clock_and_flags_excluded(self):
        r = classify(fixture((3, 3, 3)))
        self.assertEqual(r["category"], "ordinary")
        self.assertEqual(r["orders"], {"3": 24})

    def test_mixed_at_exact_threshold(self):
        r = classify(fixture((0, 3, 3), nl="\r\n"))
        self.assertEqual(r["category"], "mixed")
        self.assertEqual(r["orders"], {"0": 8, "3": 16})

    def test_lower_only(self):
        self.assertEqual(classify(fixture((1, 2, 2)))["category"], "other-low")
        self.assertEqual(classify(fixture((1, 3, None)))["category"], "other-low")

    def test_unknown_and_truncated(self):
        self.assertEqual(
            classify(fixture((3, 3, 3), system="E"))["category"], "unrecognized"
        )
        self.assertEqual(
            classify(fixture((3, 3, 3), complete=False))["category"], "short"
        )
        self.assertEqual(
            classify(gzip.compress(b"not an observation"))["category"], "unreadable"
        )

    def test_salt_and_temporal_order(self):
        self.assertEqual(len(exclusions()), 1455)
        rows = [
            {
                "index": i,
                "cohort": "ERGNSS",
                "group": "2024015",
                "site": f"{i:04d}",
                "station": "example",
                "url": f"https://example.org/{i}",
                "exposure": "fresh" if i < 80 else "temporal",
                "category": "mixed" if i < 50 else "ordinary",
            }
            for i in range(90)
        ]
        panel = selection(rows)
        self.assertEqual(len(panel), 24 + 6 + 10)
        self.assertEqual(panel, selection(list(reversed(rows))))
        self.assertEqual(sum(r["exposure"] == "temporal" for r in panel), 10)


if __name__ == "__main__":
    unittest.main()

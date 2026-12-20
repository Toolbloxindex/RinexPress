"""Controls for the separate file-level overlap model."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from relay_model import Receiver
from relay_pipeline import balanced, pipeline


class Pipeline(unittest.TestCase):
    def test_equal_cost(self):
        r = {
            "delivery_encode_cpu_s": 0.5,
            "delivery_verify_cpu_s": 0.5,
            "delivery_bytes": 125000 - 256,
            "delivery_decode_cpu_s": 1,
        }
        self.assertEqual(pipeline([r], Receiver(0, 0), 1), 3)
        self.assertEqual(pipeline([r] * 10, Receiver(0, 0), 1), 12)
        self.assertEqual(pipeline([r] * 10, Receiver(0, 0), 1, cached=True), 11)
        self.assertEqual(pipeline([r] * 10, Receiver(125000, 1), 1), 12)
        self.assertEqual(pipeline([r] * 10, Receiver(125000, 3), 1), 14)

    def test_coverage(self):
        rows = [{"group": k // 64, "site": k // 8, "id": k} for k in range(512)]
        groups = balanced(rows)
        self.assertEqual(len(groups), 32)
        for group in groups:
            self.assertEqual(len(group), 16)
            self.assertEqual(len({r["site"] for r in group}), 4)
            self.assertEqual(len({r["group"] for r in group}), 4)


if __name__ == "__main__":
    unittest.main()

"""Mask boundaries, paired decisions and adverse deployment conditions."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from receiver_choice import ALL, BIT, BUILTIN, FAMILIES, mask_for, members
from receiver_trial import JOBS, decide
from relay_package import MEMBERS


class Selection(unittest.TestCase):
    def test_inventory(self):
        self.assertEqual(len(BIT), 5)
        self.assertEqual(ALL, 31)
        self.assertEqual(members(ALL), list(MEMBERS))
        self.assertEqual(mask_for(BUILTIN), 0)
        self.assertEqual(len({tuple(members(i)) for i in range(32)}), 32)
        for mask in range(32):
            names = members(mask)
            active = [k for k, v in FAMILIES.items() if v in names]
            self.assertEqual(mask_for(active), mask)
            self.assertEqual(mask_for(active + active), mask)
            self.assertIn("_native.so", names)
            self.assertEqual(len(names), 5 + len(active))

    def test_invalid(self):
        with self.assertRaises(ValueError):
            mask_for(["../other"])
        for mask in (-1, 32, True, 3.14):
            with self.assertRaises(ValueError):
                members(mask)

    def test_schedule(self):
        self.assertEqual(
            JOBS, ("direct", "full", "selected", "selected", "full", "direct")
        )
        times = {"direct": [100, 100], "full": [100, 101], "selected": [90, 90]}
        size = {"full": 400, "selected": 100}
        d = decide(times, size, 15, True)
        self.assertEqual(d["decision"], "PROMISING")
        self.assertLess(d["vs_direct_including_prebuild"][0], 0)
        self.assertEqual(decide(times, size, 15, False)["decision"], "INCONCLUSIVE")
        self.assertEqual(
            decide(times, size | {"selected": 101}, 0, True)["decision"], "STOP"
        )
        for failures in ({"full": [100, 99]}, {"direct": [100, 99]}):
            self.assertEqual(
                decide(times | failures, size, 0, True)["decision"], "STOP"
            )
        with self.assertRaises(ValueError):
            decide(times | {"full": [120]}, size, 1, True)


if __name__ == "__main__":
    unittest.main()

"""Offline accounting boundaries. No packet data or transfer required."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from demand_package import BRIDGE, BRIDGE_PIN, inventory, planned_mask
from demand_trial import valid_pairing
from native_pacing import pack, sha
from receiver_choice import members


class Demand(unittest.TestCase):
    def test_inventory(self):
        items = inventory()
        self.assertEqual(len(items), 32)
        self.assertEqual(sha(BRIDGE.read_bytes()), BRIDGE_PIN)
        for mask in range(32):
            item = items[str(mask)]
            self.assertEqual(item["members"], members(mask))
            self.assertEqual(item["with_command_bytes"], item["zip_bytes"] + 7762)
            self.assertEqual(planned_mask(mask, False), mask)
            if mask != 1:
                with self.assertRaises(ValueError):
                    planned_mask(mask, True)
        self.assertEqual(planned_mask(1, True), 0)

    def test_extra_frames(self):
        for count in (2, 3):
            values = {f"software-{j + 1}": bytes(j + 1) for j in range(count)}
            self.assertEqual(
                len(pack(values)), 52 * count + sum(map(len, values.values()))
            )

    def test_paired_gate(self):
        times = {"direct": [100, 90], "full": [100, 90], "demand": [90, 81]}
        size = {"demand": 25, "full": 100}

        def outcome(rows=times, counts=size, valid=True):
            return valid_pairing(rows, counts, valid)["decision"]

        self.assertEqual(outcome(), "PROMISING")
        self.assertEqual(outcome(valid=False), "INCONCLUSIVE")
        self.assertEqual(outcome(times | {"demand": [90, 81.1]}), "STOP")
        self.assertEqual(outcome(times | {"full": [99, 90]}), "STOP")
        self.assertEqual(outcome(counts=size | {"demand": 26}), "STOP")
        with self.assertRaises(ValueError):
            outcome(times | {"demand": [80]})

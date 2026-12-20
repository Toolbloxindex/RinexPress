"""Thresholds are independent of success on the same-site temporal challenge."""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from track_analysis import decision
from track_exchange import picks
from track_select import OUT


def panel():
    row = {
        "rxp_bytes": 200,
        "arc_bytes": 100,
        "ppmd_bytes": 110,
        "published_bytes": 180,
        "arc_delivery_bytes": 108,
        "paired": True,
    }
    return [{**row, "group": str(j)} for j in range(4)], [row.copy() for _ in range(20)]


class TrackGates(unittest.TestCase):
    def test_strict_separate_delivery(self):
        m, o = panel()
        self.assertEqual(decision(m, o)[::2], ("GO", True))
        m[0]["arc_delivery_bytes"] += 1
        self.assertEqual(decision(m, o)[::2], ("GO", False))
        m[0]["arc_bytes"] = 110
        self.assertEqual(decision(m, o)[0], "GO")
        m[1]["arc_bytes"] = 110
        self.assertEqual(decision(m, o)[0], "STOP")

    def test_lost_pair_not_a_win(self):
        m, o = panel()
        m[0]["paired"] = False
        self.assertEqual(decision(m, o)[0], "INCONCLUSIVE")
        m, o = panel()
        self.assertEqual(decision(m, o[:-1])[0], "INCONCLUSIVE")
        self.assertEqual(decision(m[:-1], o)[0], "INCONCLUSIVE")
        m[0]["group"] = m[1]["group"]
        m[2]["group"] = m[3]["group"]
        self.assertEqual(decision(m, o)[0], "INCONCLUSIVE")

    def test_incompatibility_or_control_growth(self):
        m, o = panel()
        self.assertEqual(decision(m, o, legacy_ok=False)[0], "STOP")
        self.assertEqual(decision(m, o, exchanges_ok=False)[0], "STOP")
        o[0]["arc_bytes"] = 201
        self.assertEqual(decision(m, o)[0], "STOP")

    def test_selections(self):
        rows = json.loads((OUT / "inputs.json").read_bytes())
        self.assertEqual(picks(rows), [0, 1, 2, 3, 5, 6, 7, 13, 20])
        self.assertEqual(
            len(
                [
                    r
                    for r in rows
                    if r["category"] == "mixed" and r["exposure"] == "fresh"
                ]
            ),
            8,
        )
        self.assertEqual(len([r for r in rows if r["exposure"] == "temporal"]), 11)


if __name__ == "__main__":
    unittest.main()

"""Artificial clock, cluster, receipt, effect and failure tests."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from window_analysis import assess, identify
from window_epochs import TICKS, observation_bounds
from window_model import Scenario, bootstrap, gate, nearest, paired


def frame(offset, flag=0, count=1, fraction=0):
    epoch = (
        f"> 2026 01 04 00 {offset // 60:02} {offset % 60:2}.{fraction:07}"
        f"  {flag}{count:3}\n"
    )
    return epoch.encode() + count * b"G01      340.11\n"


def bounds(body):
    return observation_bounds(
        b"     3.04   RINEX VERSION / TYPE\nEND OF HEADER\n" + body,
        "2026004",
        "0000",
    )


def artificial(i):
    row = {
        "id": i,
        "site": str(i // 8),
        "group": str(i // 64),
        "source": "S",
        "receiver": "ARTIFICIAL",
        "recipe": "gzip-zlib",
        "slot": f"{i % 8 // 4:02}{i % 4 * 15:02}",
        "published_bytes": 750000,
        "age_s": 1,
        "paired": True,
    }
    for method in ("delivery", "text", "xz6", "zstd19", "srnx_zstd19"):
        row[method + "_bytes"] = 300000
        for timer in ("cpu_s", "wall_s"):
            for stage in ("encode", "verify", "decode"):
                row[method + "_" + stage + "_" + timer] = 0.1
    return row


class Window(unittest.TestCase):
    def test_epoch(self):
        ans = bounds(
            frame(0)
            + frame(890, flag=1, fraction=1234567)
            + frame(893, flag=6)
            + frame(895, flag=2)
            + frame(899, count=0)
        )
        self.assertEqual(ans["last_ticks"], 890 * TICKS + 1234567)
        self.assertEqual(ans["count"], 2)
        self.assertFalse(ans["complete_grid"])
        self.assertTrue(bounds(b"".join(frame(i) for i in range(900)))["complete_grid"])

    def test_bad_time(self):
        self.assertEqual(bounds(frame(900))["issue"], "outside_slot")
        self.assertEqual(bounds(frame(55) + frame(55))["issue"], "nonmonotone")
        self.assertEqual(bounds(frame(50) + frame(40))["issue"], "nonmonotone")
        self.assertEqual(bounds(frame(55, flag=4))["issue"], "no_observations")
        with self.assertRaises(ValueError):
            bounds(frame(0).splitlines(keepends=True)[0])

    def test_changed_hash(self):
        source = {"id": 0, "source_sha256": "a", "crx_sha256": "b"}
        u = source | {
            "count": 1,
            "expansion": {"epochs": 2},
            "first_ticks": 899 * TICKS,
            "last_ticks": 899 * TICKS,
            "complete_grid": False,
        }
        self.assertEqual(identify(source, u), 1)
        with self.assertRaises(ValueError):
            identify(source, u | {"source_sha256": "x"})
        with self.assertRaises(ValueError):
            identify(source, u | {"last_ticks": 900 * TICKS})

    def test_inclusive(self):
        r = artificial(0)
        b = Scenario(kbps=8)
        r["published_bytes"] = 284000
        event = b.assess(r, "direct")
        self.assertEqual(event.seconds, 300)
        self.assertTrue(event.in_time)
        self.assertEqual(event.required_kbps, 8)
        r["published_bytes"] += 1
        self.assertFalse(b.assess(r, "direct").in_time)
        self.assertAlmostEqual(b.assess(r, "delivery").seconds, 318.124)
        r["age_s"] = 285
        self.assertIsNone(b.assess(r, "direct").required_kbps)

    def test_invalid_and_missing(self):
        records = [artificial(i) for i in range(4)]
        records[0]["paired"] = False
        records[1]["age_s"] = None
        stats = paired(records, method="srnx_zstd19")
        self.assertEqual(stats["unavailable"], 1)
        self.assertEqual(stats["invalid_time"], 1)
        self.assertEqual(stats["rescued"], 2)
        self.assertAlmostEqual(stats["difference"], 2 / 3)
        self.assertIsNone(stats["direct_95_kbps"])
        self.assertIsNone(stats["proposed_95_kbps"])
        self.assertEqual(nearest([3] * 19 + [None], 95), 3)
        self.assertEqual(nearest([3] * 18 + [4, 17], 95), 4)

    def test_fixed_cluster(self):
        trial = [artificial(i) for i in range(512)]
        result = assess(trial, 0.05, draws=15)
        self.assertEqual(result["status"], "PROMISING")
        self.assertEqual(result["intervals"]["difference"], [1, 1])
        self.assertEqual(result["all_quarters_within_hour"]["proposed"], 128)
        self.assertEqual(result["speed_kbps"]["128"]["direct"], 512)
        self.assertEqual(result["cold"]["proposed"], 0)
        with self.assertRaises(ValueError):
            bootstrap(trial[1:], draws=5)

    def test_effects(self):
        z = {"difference": [0.1, 0.25]}
        a = {"available": 512, "proposed": 487, "direct": 384}
        self.assertEqual(gate(a, z)[0], "PROMISING")
        self.assertEqual(gate(a | {"proposed": 486}, z)[0], "STOP")
        self.assertEqual(gate(a | {"direct": 385}, z)[0], "STOP")
        self.assertEqual(gate(a, {"difference": [0, 0.25]})[0], "STOP")
        self.assertEqual(gate(a | {"available": 511}, z)[0], "INCONCLUSIVE")


if __name__ == "__main__":
    unittest.main()

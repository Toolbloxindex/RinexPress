"""Cross-backend framing, pacing gates, index pin and corruption controls."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from native_copy import index_of, portable, unique
from native_link import PACING_HASH, ROOT, TOOL, TOOL_HASH, decide, panel
from native_pacing import JOBS, checks, pack, recover, sha


def totals():
    return {
        (1, "direct"): [(100, 1), (100, 1)],
        (1, "packet"): [(60, 1), (70, 1)],
        (5, "direct"): [(20, 1), (20, 1)],
        (5, "packet"): [(15, 1), (16, 1)],
        (20, "direct"): [(5, 1)],
        (20, "packet"): [(8, 1)],
        (1, "cold"): [(79, 1)],
    }


class NativeLink(unittest.TestCase):
    def test_schedule(self):
        self.assertEqual(len(panel()), 16)
        self.assertEqual(len(JOBS), 11)
        self.assertEqual(
            [x for x in JOBS if x[0] == 1],
            [(1, "direct"), (1, "packet"), (1, "packet"), (1, "direct"), (1, "cold")],
        )
        self.assertEqual(sha(TOOL.read_bytes()), TOOL_HASH)
        self.assertEqual(
            sha((ROOT / "tools/native_pacing.py").read_bytes()), PACING_HASH
        )

    def test_held_conditions(self):
        t = totals()
        ans = decide(t, 9)
        self.assertEqual(ans["1"]["decision"], "PROMISING")
        self.assertEqual(ans["5"]["decision"], "PROMISING")
        self.assertEqual(ans["20"]["decision"], "DIAGNOSTIC")
        self.assertEqual(ans["cold"]["decision"], "PROMISING")
        t[5, "packet"][0] = (20, 1)
        self.assertEqual(decide(t, 13)["5"]["decision"], "STOP")
        self.assertEqual(decide(t, 13)["cold"]["decision"], "STOP")
        t[1, "packet"][1] = (55, 0.2)
        self.assertEqual(decide(t, 9)["1"]["decision"], "INCONCLUSIVE")

    def test_frame(self):
        checks()
        frame = pack({"A": b"abc", "B": b"def"})
        self.assertEqual(recover(frame, {"A", "B"}), {"A": b"abc", "B": b"def"})
        with self.assertRaises(ValueError):
            recover(frame, {"A"})

    def test_names(self):
        portable("SITE_0.crx.gz")
        for bad in (
            "..",
            "NUL.crx.gz",
            "foo/secret.crx.gz",
            "foo\\secret.crx",
            "a\n.crx",
        ):
            with self.assertRaises(ValueError):
                portable(bad)
        with self.assertRaises(ValueError):
            unique(["a.crx", "A.crx"])

    def test_index_pin(self):
        with tempfile.TemporaryDirectory() as tmp:
            packet = Path(tmp)
            data = b"TEST"
            record = {
                "name": "Test.crx.gz",
                "kind": "original",
                "bytes": len(data),
                "sha256": sha(data),
                "stored": len(data),
                "objectSHA256": sha(data),
                "recipe": None,
            }
            idx = json.dumps(
                {"format": "RinexPress-copy-1", "records": [record]}
            ).encode()
            (packet / "index.json").write_bytes(idx)
            (packet / "index.sha256").write_text(
                sha(idx) + "\n", encoding="ascii", newline="\n"
            )
            (packet / "000000.original").write_bytes(data)
            self.assertEqual(index_of(packet, sha(idx))[0], [record])
            with self.assertRaises(ValueError):
                index_of(packet, "0" * 64)
            (packet / "unlisted").write_bytes(b"extra")
            with self.assertRaises(ValueError):
                index_of(packet, sha(idx))


if __name__ == "__main__":
    unittest.main()

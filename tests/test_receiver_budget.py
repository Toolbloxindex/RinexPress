"""An offline packet estimate must agree with the actual frame sizes."""

import sys
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "src"))

from fixture import synthetic
from native_copy import prepare
from native_pacing import pack
from receiver_budget import quote, report

from rinexpress import archive


class Budget(unittest.TestCase):
    def test_sizes(self):
        x = quote(3_000_000, 1_000_000, 0, 2, 4)
        self.assertEqual(x["work_budget_s"], 8)
        self.assertEqual(x["net_s_saved"], 4)
        self.assertEqual(x["break_even_mbps"], 4)
        self.assertEqual(x["timing"], "faster")
        self.assertEqual(quote(3_000_000, 1_000_000, 0, 4, 4)["timing"], "tie")
        y = quote(2000, 1000, 1000, 1)
        self.assertEqual(y["software_wire_bytes"], 1104)
        self.assertEqual(y["timing"], "no_byte_advantage")

    def test_ranges(self):
        for v in (0, -1, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                quote(500, 300, 0, v)
        with self.assertRaises(ValueError):
            quote(500, 300, 0, 1, -3)

    def test_local_packet(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "input"
            packet = Path(tmp) / "packet"
            src.mkdir()
            values = {"A.crx": synthetic(epochs=14), "B.crx": b"small"}
            for name, blob in values.items():
                (src / name).write_bytes(blob)
            sender = prepare(src, packet, archive)
            args = Namespace(
                packet=packet,
                pin=sender["indexSHA256"],
                mbps=1,
                receiver="installed",
                software_bytes=180,
                work_seconds=None,
            )
            a = report(args)
            self.assertEqual(a["direct_wire_bytes"], len(pack(values)))
            files = {f.name: f.read_bytes() for f in packet.iterdir()}
            soft = {"software-1": bytes(80), "software-2": bytes(100)}
            self.assertEqual(a["packet_wire_bytes"], len(pack(files)))
            self.assertEqual(a["combined_wire_bytes"], len(pack(files | soft)))
            self.assertEqual(a["required_mask"], 0)
            self.assertEqual({f.name: f.read_bytes() for f in packet.iterdir()}, files)
            target = next(packet.glob("*.rxp"))
            blob = target.read_bytes()
            target.write_bytes(blob[:-1] + bytes([blob[-1] ^ 1]))
            with self.assertRaises(ValueError):
                report(args)


if __name__ == "__main__":
    unittest.main()

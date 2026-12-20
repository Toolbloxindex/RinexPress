"""Synthetic consistency checks for mixed Hatanaka difference orders."""

import gzip
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))
from order_analysis import TARGETS, decision

from rinexpress import archive, core


def fixture(orders, *, crlf=False, gaps=True):
    head = ["G    4 C1C L1C D1C S1C".ljust(60) + "SYS / # / OBS TYPES"]
    head.append(" " * 60 + "END OF HEADER")
    head.append("> 2025 04 10 00 00  0.0000000  0  1".ljust(41) + "G01")
    chains = [[] for _ in orders]
    for i in range(80):
        if i:
            head.append("                   3")
        head.append("")
        row = []
        readings = (
            21120000000 + 32000 * i + 72 * i**2,
            110987654321 + 168158 * i + 376 * i**2,
            -5562 - 25 * i,
            43000 + 50 * (i % 5),
        )
        for j, (order, v) in enumerate(zip(orders, readings, strict=True)):
            chain = chains[j]
            if gaps and ((i + j) % 17 == 4 or i == 29):
                chain.clear()
                row.append("")
                continue
            if i == 51:
                chain.clear()
            prefix = "" if chain else str(order) + "&"
            for k in range(min(len(chain), order)):
                chain[k], v = v, v - chain[k]
            if len(chain) <= order:
                chain.append(v)
            row.append(prefix + str(v))
        head.append(" ".join(row).rstrip())
    return ("\r\n" if crlf else "\n").join(head).encode() + b"\n"


class DifferenceOrders(unittest.TestCase):
    def test_exact_gates(self):
        targets = {
            site: {"payload_saving": 0.50, "delivery_saving": 0.40} for site in TARGETS
        }
        self.assertTrue(all(decision(targets, [0] * 141).values()))
        self.assertFalse(decision(targets, [0] * 140 + [1])["controls"])
        with self.assertRaises(ValueError):
            decision(targets, [0] * 140)
        targets["TALV"]["payload_saving"] = 0.499
        targets["SMDV"]["delivery_saving"] = 0.399
        self.assertEqual(
            decision(targets, [0] * 141),
            {"payload": False, "delivery": False, "controls": True},
        )

    def test_equivalent_residuals(self):
        # Equivalent physical observations should yield the same residual
        # streams even though the CRX difference orders and layout differ.
        original = fixture([3] * 4, gaps=False)
        expected = core.encode_raw(original, 129)
        self.assertEqual(expected[3], 80)
        self.assertEqual(expected, core.encode_raw(original, 130))
        for orders in ([2, 3, 2, 1], [1, 2, 0, 3], [0, 0, 0, 0]):
            data = fixture(orders, gaps=False)
            with self.subTest(orders=orders):
                self.assertEqual(core.encode_raw(data, 130)[1:4], expected[1:4])

    def test_mixed_resets_and_missing_fields(self):
        for order in range(10):
            orders = [(order + i) % 10 for i in range(4)]
            data = fixture(orders, crlf=bool(order % 2))
            for mode in (129, 130):
                with self.subTest(mode=mode, orders=orders):
                    self.assertEqual(core.unpack(core.pack(data, mode=mode)), data)

    def test_exact_delivery_and_wrong_mode(self):
        raw = fixture([2, 3, 2, 1])
        src = gzip.compress(raw, mtime=0)
        blob = archive.encode(src, mode=130)
        self.assertEqual(archive.decode(blob), src)
        self.assertEqual(archive.decode(blob, payload_only=True), raw)
        with self.assertRaises(ValueError):
            core.pack(raw, 131)

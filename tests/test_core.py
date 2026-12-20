import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from rinexpress import core


def sample():
    header = b"G    4 C1C L1C D1C S1C".ljust(60) + b"SYS / # / OBS TYPES\n"
    header += b" " * 60 + b"END OF HEADER\n"
    epoch = b"> 2025 04 10 00 00  0.0000000  0  2".ljust(41) + b"G01G02\n\n"
    rows = b"3&21000000000 3&130000000000 3&2200014 3&44550 &707&7&&\n" * 2
    more = b"                   3\n\n-1321002 6952001 -11300 50\n-6312111 33029500 -8901 -450\n"
    return header + epoch + rows + more * 30


class TransformTests(unittest.TestCase):
    def test_roundtrip(self):
        fixture = sample()
        for x in (
            b"",
            bytes(range(256)),
            b" arbitrary bytes ",
            fixture,
            fixture.replace(b"\n", b"\r\n"),
            fixture.rstrip(),
            fixture.replace(b"3&", b"1&"),
        ):
            for m in range(16):
                with self.subTest(n=len(x), m=m):
                    self.assertEqual(core.unpack(core.pack(x, m)), x)

    def test_changes(self):
        original = core.pack(sample())
        rng = random.Random(301406)
        for i in range(60):
            b = bytearray(original)
            b[rng.randrange(len(b))] ^= 1
            with self.assertRaises((ValueError, core.zs.ZstdError)):
                core.unpack(bytes(b))
        for end in (0, 1, core.FMT.size, len(original) // 2, len(original) - 1):
            with self.assertRaises((ValueError, core.zs.ZstdError)):
                core.unpack(original[:end])

    def test_sensor_capture(self):
        meta, symbols, tail, lines, _ = core.encode_raw(sample(), 15)
        self.assertEqual(lines, 62)
        self.assertGreater(len(symbols), 5)
        self.assertGreater(len(tail), 5)
        self.assertIn(b"\x02\n", meta)


if __name__ == "__main__":
    unittest.main()

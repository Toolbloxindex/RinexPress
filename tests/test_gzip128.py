"""Artificial controls only. Execute without station data or measurements."""

import gzip
import random
import sys
import unittest
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from gzip128 import CHUNK, alignment_bits, compose
from gzip128_probe import check_source, sha

HEADER = b"\x1f\x8b\x08\x00\x01\x02\x03\x04\x00\x03"


class TestGzip128(unittest.TestCase):
    def test_source_pins(self):
        data = b"known text"
        blob = compose(HEADER, data)
        row = {"source_sha256": sha(blob), "crx_sha256": sha(data)}
        self.assertEqual(check_source(blob, row), data)
        with self.assertRaises(ValueError):
            check_source(blob + b"\0", row)
        with self.assertRaises(ValueError):
            check_source(blob, row | {"crx_sha256": sha(b"different")})

    def test_alignment(self):
        for n in range(8):
            for prefix in range(1 << n):
                expected = prefix | (3 << n)
                trial = expected.to_bytes((n + 17) // 8, "little")
                self.assertEqual(alignment_bits(trial), (prefix, n))
        for bad in [b"", b"\x01", b"\x02\x00", b"\xff\xff", b"\x03\0\0\0"]:
            with self.assertRaises(ValueError):
                alignment_bits(bad)

    def test_boundaries(self):
        randomizer = random.Random(20261222)
        source = randomizer.randbytes(3 * CHUNK + 5)
        for size in (
            0,
            1,
            CHUNK - 1,
            CHUNK,
            CHUNK + 1,
            2 * CHUNK,
            2 * CHUNK + 1,
            3 * CHUNK + 5,
        ):
            for payload in (source[:size], (b"1234" * CHUNK)[:size]):
                for which in (False, True):
                    result = compose(HEADER, payload, aligned=which)
                    self.assertEqual(result[:10], HEADER)
                    self.assertEqual(gzip.decompress(result), payload)
                    self.assertEqual(zlib.decompress(result[10:-8], -15), payload)

    def test_variable_and_corrupt(self):
        rng = random.Random(915)
        diff = 0
        for _ in range(10):
            data = bytes(rng.randrange(32, 43) for i in range(CHUNK + 200))
            correct = compose(HEADER, data)
            alternate = compose(HEADER, data, aligned=False)
            self.assertEqual(gzip.decompress(correct), data)
            self.assertEqual(gzip.decompress(alternate), data)
            diff += correct != alternate
            with self.assertRaises((gzip.BadGzipFile, zlib.error, EOFError)):
                gzip.decompress(correct[:10] + bytes([correct[10] ^ 1]) + correct[11:])
        self.assertGreater(diff, 0)
        with self.assertRaises(ValueError):
            compose(HEADER + b"x", b"data")

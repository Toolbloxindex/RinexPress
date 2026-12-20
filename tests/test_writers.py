"""Independent compressor outputs, version mismatches, and length checks."""

import gzip
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools")]
from fixture import synthetic

from rinexpress import archive as a


class TestHistoricalWriters(unittest.TestCase):
    def setUp(self):
        self.payload = synthetic() * 32
        self.assertGreater(len(self.payload), 1 << 20)

    def verify(self, path, key, writer, tag):
        raw = self.payload
        src = subprocess.run(
            [str(path), writer, "-1", "1048576"],
            input=raw,
            check=True,
            capture_output=True,
        ).stdout
        self.assertEqual(gzip.decompress(src), raw)
        blob = a.encode(src)
        rec = a._parse(blob)
        self.assertEqual((rec.kind, rec.level), (tag, 5))
        self.assertEqual(a.decode(blob), src)
        self.assertEqual(a.decode(blob, payload_only=True), raw)
        self.assertEqual(a.inspect(blob)["original_bytes"], len(src))
        with patch.object(a, key, ROOT / "build/missing-writer"):
            with self.assertRaises(a.ArchiveError):
                a.decode(blob)
            self.assertEqual(a.decode(blob, payload_only=True), raw)
            self.assertEqual(a.decode(a.encode(src)), src)
        for level in [0, 1, 6, 9, 255]:
            with self.assertRaises(a.ArchiveError):
                a.decode(a._frame(tag, level, rec.header, rec.content, src))
        with patch.object(
            a, "_historical", return_value=src[10:-9] + bytes([src[-9] ^ 1])
        ):
            self.assertNotEqual(a._parse(a.encode(src)).kind, tag)
            with self.assertRaises(a.ArchiveError):
                a.decode(blob)
        self.assertEqual(a._parse(a.encode(src + b"garbage")).kind, a.STORED)

    @unittest.skipUnless(a.PARALLEL.is_file(), "Optional parallel writer absent")
    def test_one_mib_boundaries(self):
        self.verify(a.PARALLEL, "PARALLEL", "pgzip", a.PARALLEL_GZIP)

    @unittest.skipUnless(a.KP20.is_file(), "Optional November 2026 writer absent")
    def test_zero_stamp(self):
        self.verify(a.KP20, "KP20", "gzip", a.KP20_GZIP)

    def test_refuse_unknown_writer(self):
        with self.assertRaises(a.ArchiveError):
            a._historical(self.payload, 254)

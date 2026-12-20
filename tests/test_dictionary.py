"""Integrated 128 KiB writer negative controls. Synthetic data only."""

import contextlib
import gzip
import hashlib
import io
import random
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools")]
from fixture import synthetic

from rinexpress import archive
from rinexpress.__main__ import main

CHUNK = 131072
HEADER = b"\x1f\x8b\x08\x00\x01\x02\x03\x04\x00\x03"


class TestDictionary(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = synthetic(700, 10)
        cls.source = archive._gzip(HEADER, archive._deflate128(cls.raw), cls.raw)
        cls.blob = archive.encode(cls.source, gzip128=True)

    def test_boundary_layout(self):
        for size in (0, 1, CHUNK - 1, CHUNK, CHUNK + 1, 2 * CHUNK, 2 * CHUNK + 1):
            rng = random.Random(4200 + size)
            for raw in (self.raw[:size], rng.randbytes(size), b"x" * size):
                data = archive._deflate128(raw)
                self.assertEqual(zlib.decompress(data, -15), raw)

    def test_reference(self):
        # C zlib reference using deflatePending and deflatePrime directly.
        raw = bytes(
            (71 * i ^ (i // 239) ^ (i >> 13)) & 255 for i in range(3 * CHUNK + 13)
        )
        self.assertEqual(
            hashlib.sha256(archive._deflate128(raw)).hexdigest(),
            "2533f77f3b6761dc29d452599649cde9bb6c44ea46a15f29d2e2a79d81d7d57b",
        )

    def test_explicit_option(self):
        for value in (1, "false", "yes", None):
            with self.assertRaises(TypeError):
                archive.encode(self.source, gzip128=value)
        with self.assertRaises(archive.ArchiveError):
            archive.encode(self.source, gzip128=True, payload_only=True)
        changed = bytearray(self.blob)
        changed[-1] ^= 1
        with self.assertRaises(archive.ArchiveError):
            archive.decode(bytes(changed), payload_only=True)
        self.assertEqual(
            archive.encode(self.raw), archive.encode(self.raw, gzip128=True)
        )

    def test_opt_in_and_verified_bytes(self):
        self.assertEqual(
            archive.inspect(archive.encode(self.source))["recipe"], "stored"
        )
        self.assertEqual(archive.inspect(self.blob)["recipe"], "gzip-128k")
        self.assertEqual(archive.decode(self.blob), self.source)
        self.assertEqual(archive.decode(self.blob, payload_only=True), self.raw)
        self.assertEqual(archive.inspect(self.blob)["gzip_level"], 6)
        self.assertEqual(archive._parse(self.blob).content[4], 129)
        with patch.object(archive, "_deflate128", return_value=b"wrong"):
            with self.assertRaises(archive.ArchiveError):
                archive.decode(self.blob)
            self.assertEqual(archive.decode(self.blob, payload_only=True), self.raw)
            self.assertEqual(
                archive.encode(self.source, gzip128=True), archive.encode(self.source)
            )

    def test_invalid_framing(self):
        item = archive._parse(self.blob)
        for kind, level in [(8, 0), (8, 5), (8, 7), (9, 6), (255, 0)]:
            obj = archive._frame(kind, level, item.header, item.content, self.source)
            with self.assertRaises(archive.ArchiveError):
                archive.decode(obj, payload_only=True)
        for malformed in (
            self.source + b"bad",
            self.source[:-1],
            self.source + self.source,
        ):
            blob = archive.encode(malformed, gzip128=True)
            self.assertEqual(archive.inspect(blob)["recipe"], "stored")
            self.assertEqual(archive.decode(blob), malformed)
            with self.assertRaises(archive.ArchiveError):
                archive.decode(blob, payload_only=True)

    def test_legacy_and_writer_failure(self):
        old = gzip.compress(self.raw, compresslevel=6, mtime=123)
        expected = archive.encode(old)
        self.assertEqual(archive.inspect(expected)["recipe"], "gzip-zlib")
        with patch.object(archive, "_deflate128", side_effect=AssertionError):
            self.assertEqual(archive.encode(old, gzip128=True), expected)
        with patch.object(archive, "_align128", side_effect=zlib.error("Unavailable")):
            with self.assertRaises(archive.ArchiveError):
                archive.decode(self.blob)
            self.assertEqual(archive.decode(self.blob, payload_only=True), self.raw)
            self.assertEqual(
                archive.encode(self.source, gzip128=True), archive.encode(self.source)
            )

    def test_cli(self):
        with (
            tempfile.TemporaryDirectory() as d,
            contextlib.redirect_stderr(io.StringIO()),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            src, dst = Path(d) / "a.crx.gz", Path(d) / "a.rxp"
            src.write_bytes(self.source)
            self.assertEqual(
                main(["pack", str(src), "--gzip128", "--payload-only", "-o", str(dst)]),
                2,
            )
            self.assertFalse(dst.exists())
            self.assertEqual(main(["pack", str(src), "--gzip128", "-o", str(dst)]), 0)
            self.assertEqual(dst.read_bytes(), self.blob)
            self.assertEqual(main(["verify", str(dst), "--against", str(src)]), 0)

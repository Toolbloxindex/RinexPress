"""Artificial byte tests for the preinstalled Linux candidate, without a network."""

import gzip
import random
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools")]
from dispatch_codec import CheckedPacker, RecoveryError
from fixture import synthetic

from rinexpress import archive as codec


@unittest.skipUnless(
    (ROOT / "src/rinexpress/_native.so").is_file() and sys.platform == "linux",
    "Requires the installed historical Linux codec",
)
class SyntheticWriters(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw = synthetic(700, 10)
        head = bytes.fromhex("1f8b0800010203040003")
        cls.dictionary = codec._gzip(head, codec._deflate128(raw), raw)
        cls.standard = codec._gzip(head, codec._deflate(raw, 6), raw)
        cls.classic = codec._gzip(head, codec._classic(raw, 6), raw)
        cls.unknown = gzip.compress(raw, compresslevel=0, mtime=321)
        cls.plain = codec._gzip(head, codec._deflate(raw, 1), raw)
        cls.tiny = gzip.compress(
            random.Random(0).randbytes(4096), compresslevel=6, mtime=321
        )

    def verify_file(self, packer, raw):
        result = packer.pack(raw)
        self.assertEqual(codec.decode(result.archive), raw)
        self.assertEqual(
            codec.decode(result.body) if result.packed else result.body, raw
        )
        self.assertLessEqual(len(result.body), len(raw))
        self.assertEqual(result.packed, len(result.archive) < len(raw))
        return result

    def test_strategy_and_contract(self):
        for strategy in ("direct", "ordinary", "plain22"):
            with self.assertRaises(ValueError):
                CheckedPacker(codec, strategy)
        for flag in (1, "yes", None):
            with self.assertRaises(TypeError):
                CheckedPacker(codec, gzip128=flag)
        for strategy in ("hinted", "plain3", "plain9"):
            older = CheckedPacker(codec, strategy)
            self.assertFalse(self.verify_file(older, self.dictionary).packed)
            self.assertFalse(self.verify_file(older, self.dictionary).packed)
        with self.assertRaises(ValueError):
            CheckedPacker(codec).pack(b"not gzip")
        with self.assertRaises(TypeError):
            CheckedPacker(codec).pack(bytearray(self.standard))

    def test_hint_and_fallback(self):
        writer = CheckedPacker(codec, gzip128=True)
        for i, file in enumerate(
            [self.classic, self.standard, self.dictionary, self.classic]
        ):
            prior = codec.encode(file, gzip128=True)
            result = self.verify_file(writer, file)
            self.assertTrue(result.packed)
            self.assertEqual(result.archive, prior)
            self.assertEqual(
                result.evidence["selection"], "cold" if not i else "fallback"
            )
            self.assertEqual(result.evidence["rejected"], i > 0)
            repeat = self.verify_file(writer, file)
            self.assertEqual(repeat.archive, prior)
            self.assertEqual(repeat.evidence["selection"], "hint")
            self.assertFalse(repeat.evidence["rejected"])

    def test_unavailable_or_expanding(self):
        writer = CheckedPacker(codec, gzip128=True)
        old = self.verify_file(writer, self.standard)
        for data in (
            self.tiny,
            self.unknown,
            b"\x1f\x8bmissing",
            self.dictionary[:-10],
        ):
            result = self.verify_file(writer, data)
            self.assertFalse(result.packed)
            self.assertEqual(result.evidence["after"], old.evidence["after"])
        returned = self.verify_file(writer, self.standard)
        self.assertEqual(returned.evidence["selection"], "hint")

    def test_literal_controls(self):
        for strategy, level in (("plain3", 3), ("plain9", 9)):
            writer = CheckedPacker(codec, strategy, gzip128=True)
            result = self.verify_file(writer, self.plain)
            self.assertTrue(result.packed)
            self.assertEqual(result.evidence["mode"], 255)
            self.assertEqual(result.evidence["zstd"], level)
            self.assertEqual(
                self.verify_file(writer, self.plain).evidence["selection"], "hint"
            )
            with patch.object(
                codec, "_recipe", side_effect=AssertionError("Unnecessary lookup")
            ):
                small = self.verify_file(writer, self.tiny)
                self.assertEqual(small.evidence["selection"], "size")
                self.assertFalse(small.evidence["attempted"])
            # Unsupported inputs are direct irrespective of any stale cached writer.
            unsupported = self.verify_file(writer, self.unknown)
            self.assertFalse(unsupported.packed)
            self.assertTrue(unsupported.evidence["rejected"])

    def test_wrong_bytes_stop(self):
        writer = CheckedPacker(codec, gzip128=True)
        self.verify_file(writer, self.standard)
        with (
            patch.object(codec, "decode", return_value=b"changed"),
            self.assertRaises(RecoveryError),
        ):
            writer.pack(self.standard)
        frame = codec._frame

        def damaged(*args):
            data = frame(*args)
            return data[:-1] + bytes([data[-1] ^ 1])

        with (
            patch.object(codec, "_frame", side_effect=damaged),
            self.assertRaisesRegex(codec.ArchiveError, "Container checksum mismatch"),
        ):
            writer.pack(self.standard)
        self.assertEqual(
            self.verify_file(writer, self.standard).evidence["selection"], "hint"
        )

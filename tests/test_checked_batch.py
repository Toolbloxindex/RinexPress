"""Artificial, offline controls for the optional checked batch example."""

import gzip
import json
import os
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import checked_batch as batch
from fixture import synthetic

LIB = ROOT / "src/rinexpress" / ("_native.dll" if os.name == "nt" else "_native.so")


class BatchTests(unittest.TestCase):
    def setUp(self):
        (ROOT / "build").mkdir(exist_ok=True)
        scratch = tempfile.TemporaryDirectory(dir=ROOT / "build")
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.src, self.obj, self.out = (self.root / p for p in ("src", "obj", "out"))
        self.src.mkdir()
        (self.src / "A.crx.gz").write_bytes(b"An ordinary byte sequence")
        (self.src / "b.crx").write_bytes(b"opaque")

    def change_index(self, edit):
        path = self.obj / "index.json"
        value = json.loads(path.read_bytes())
        edit(value["records"])
        encoded = json.dumps(value).encode("ascii")
        digest = batch.packet.sha(encoded)
        path.write_bytes(encoded)
        (self.obj / "index.sha256").write_text(digest + "\n", newline="\n")
        return digest

    def test_raw_no_codec(self):
        with patch.object(batch, "installed_codec", side_effect=AssertionError):
            receipt = batch.run("prepare", self.src, self.obj, details=True)
            self.assertEqual(receipt["packed"], 0)
            amount = sum(p.stat().st_size for p in self.obj.iterdir())
            self.assertEqual(receipt["packetBytes"], amount)
            self.assertEqual(
                receipt["netSavedBytesWithPin"], -receipt["metadataBytes"] - 64
            )
            restored = batch.run(
                "restore", self.obj, self.out, pin=receipt["indexSHA256"]
            )
        self.assertEqual(restored["originals"], 2)
        for file in self.src.iterdir():
            self.assertEqual(file.read_bytes(), (self.out / file.name).read_bytes())

    def test_preserve_existing(self):
        for destination in (self.src, self.src / "packet", ROOT / "tools/new-data"):
            with self.assertRaises((ValueError, FileExistsError)):
                batch.run("prepare", self.src, destination)
        self.obj.mkdir()
        file = self.obj / "000000.original"
        file.write_bytes(b"existing")
        with self.assertRaises(FileExistsError):
            batch.run("prepare", self.src, self.obj)
        self.assertEqual(file.read_bytes(), b"existing")

    def test_invalid_profiles_and_commands(self):
        labels = SimpleNamespace(NAMES={5: "known", 8: "dictionary", 9: "future"})
        self.assertTrue(batch.approved(labels, "known", False))
        self.assertFalse(batch.approved(labels, "dictionary", False))
        self.assertTrue(batch.approved(labels, "dictionary", True))
        self.assertFalse(batch.approved(labels, "future", True))
        for opts in ({"peer": "guess"}, {"hint": True}, {"pin": "abc"}):
            with self.assertRaises(ValueError):
                batch.run("prepare", self.src, self.obj, **opts)
        for opts in ({}, {"pin": "abc", "hint": True}, {"pin": "abc", "details": True}):
            with self.assertRaises(ValueError):
                batch.run("restore", self.src, self.out, **opts)
        self.assertFalse(self.obj.exists() or self.out.exists())

    def test_browser_payload_limit(self):
        gzip_writer = zlib.compressobj(6, zlib.DEFLATED, 31)
        block = bytes(1024 * 1024)
        data = (
            b"".join(gzip_writer.compress(block) for _ in range(49))
            + gzip_writer.flush()
        )
        self.assertLess(len(data), batch.packet.MAX)
        self.assertEqual(int.from_bytes(data[-4:], "little"), 49 * len(block))
        (self.src / "A.crx.gz").write_bytes(data)
        # No archive function is available here, even if a writer was requested.
        with patch.object(
            batch,
            "installed_codec",
            return_value=SimpleNamespace(GZIP_MAGIC=b"\x1f\x8b"),
        ):
            result = batch.run(
                "prepare", self.src, self.obj, peer="v06-128", hint=True, details=True
            )
        self.assertEqual(result["details"][0]["selection"], "receiver_limit")
        self.assertEqual(result["packed"], 0)
        batch.run("restore", self.obj, self.out, pin=result["indexSHA256"])
        self.assertEqual((self.out / "A.crx.gz").read_bytes(), data)

    def test_reject_unsafe_names(self):
        for name in (
            "../abc.crx",
            r"..\abc.crx",
            "NUL.crx",
            "abc.txt",
            "a:1.crx",
            "ú.crx",
        ):
            with self.assertRaises(ValueError):
                batch.packet.unique([name])
        with self.assertRaises(ValueError):
            batch.packet.unique(["same.crx", "SAME.CRX"])
        batch.run("prepare", self.src, self.obj)
        pin = self.change_index(lambda rows: rows[0].update(name="../outside.crx"))
        with self.assertRaises(ValueError):
            batch.run("restore", self.obj, self.out, pin=pin)
        self.assertFalse(self.out.exists() or (self.root / "outside.crx").exists())

    def test_pin_and_body_integrity(self):
        pin = batch.run("prepare", self.src, self.obj)["indexSHA256"]
        with self.assertRaises(ValueError):
            batch.run("restore", self.obj, self.out, pin="0" * 64)
        self.assertFalse(self.out.exists())
        body = self.obj / "000000.original"
        data = body.read_bytes()
        body.write_bytes(b"x" + data[1:])
        with self.assertRaises(ValueError):
            batch.run("restore", self.obj, self.out, pin=pin)
        self.assertFalse((self.out / "A.crx.gz").exists())

    def test_index_integrity(self):
        pin = batch.run("prepare", self.src, self.obj)["indexSHA256"]
        fresh = self.change_index(lambda rows: rows[0].update(name="other.crx"))
        with self.assertRaises(ValueError):
            batch.run("restore", self.obj, self.out, pin=pin)
        (self.obj / "surprise").write_bytes(b"ignored?")
        with self.assertRaises(ValueError):
            batch.run("restore", self.obj, self.out, pin=fresh)
        self.assertFalse(self.out.exists())

    def test_changed_source(self):
        def replace(data, *_):
            (self.src / "A.crx.gz").write_bytes(b"changed")
            return data, None, {}

        with (
            patch.object(batch, "choose", side_effect=replace),
            self.assertRaisesRegex(ValueError, "Source changed"),
        ):
            batch.run("prepare", self.src, self.obj)
        self.assertFalse((self.obj / "index.sha256").exists())

    @unittest.skipIf(
        os.name == "nt", "Creating symlinks may require Windows privileges"
    )
    def test_links(self):
        (self.src / "C.crx").symlink_to(self.src / "b.crx")
        with self.assertRaises(ValueError):
            batch.run("prepare", self.src, self.obj)
        self.assertFalse((self.obj / "index.sha256").exists())

    @unittest.skipUnless(
        LIB.exists(), "Requires the optional trusted v0.6 native codec"
    )
    def test_dictionary_consent_and_fallback(self):
        codec = batch.installed_codec()
        raw = synthetic(700, 10)
        head = bytes.fromhex("1f8b0800010203040003")
        escaped = codec._gzip(head, codec._deflate128(raw), raw)
        classic = codec._gzip(head, codec._deflate(raw, 6), raw)
        (self.src / "0.crx.gz").write_bytes(escaped)
        (self.src / "1.crx.gz").write_bytes(escaped)
        (self.src / "2.crx.gz").write_bytes(classic)
        (self.src / "3.crx.gz").write_bytes(
            gzip.compress(raw, compresslevel=0, mtime=321)
        )
        v6 = batch.run(
            "prepare", self.src, self.obj, peer="v06-128", hint=True, details=True
        )
        self.assertEqual(
            [x["selection"] for x in v6["details"]],
            ["cold", "hint", "fallback", "fallback", "non_gzip", "non_gzip"],
        )
        self.assertEqual(v6["packed"], 3)
        pin = v6["indexSHA256"]
        for peer in ("raw", "v05"):
            with self.assertRaisesRegex(ValueError, "compatible receiver"):
                batch.run("restore", self.obj, self.out, pin=pin, peer=peer)
            self.assertFalse(self.out.exists())
        batch.run("restore", self.obj, self.out, pin=pin, peer="v06-128")
        for file in self.src.iterdir():
            self.assertEqual((self.out / file.name).read_bytes(), file.read_bytes())
        v5 = batch.run("prepare", self.src, self.root / "legacy", peer="v05", hint=True)
        self.assertEqual(v5["packed"], 1)
        ordinary = batch.run("prepare", self.src, self.root / "full", peer="v06-128")
        self.assertEqual(ordinary["indexSHA256"], pin)


if __name__ == "__main__":
    unittest.main()

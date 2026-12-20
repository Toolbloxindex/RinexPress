import contextlib
import gzip
import io
import random
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))
from fixture import synthetic

from rinexpress import archive
from rinexpress.__main__ import main


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.raw = synthetic()

    def gzip(self, level=6):
        b = io.BytesIO()
        with gzip.GzipFile(
            fileobj=b,
            filename="record.crx",
            mode="wb",
            mtime=58123456,
            compresslevel=level,
        ) as f:
            f.write(self.raw)
        return b.getvalue()

    def test_exact_delivery(self):
        for level in (1, 6, 9):
            original = self.gzip(level)
            with self.subTest(level=level):
                blob = archive.encode(original)
                self.assertEqual("gzip-zlib", archive.inspect(blob)["recipe"])
                self.assertEqual(archive.decode(blob), original)
                self.assertEqual(archive.decode(blob, payload_only=True), self.raw)

    def test_payload_is_opt_in(self):
        z = self.gzip()
        a = archive.encode(z, payload_only=True)
        self.assertEqual(archive.decode(a), self.raw)
        self.assertEqual(a, archive.encode(self.raw))

    def test_unmatched_and_corrupt_gzip_preserved(self):
        z = self.gzip()
        for source in (
            z[:-5],
            z + z,
            z + b"junk",
            b"\x1f\x8b",
            z[:3] + b"\xfe" + z[4:],
        ):
            blob = archive.encode(source)
            self.assertEqual("stored", archive.inspect(blob)["recipe"])
            self.assertEqual(archive.decode(blob), source)
            with self.assertRaises(archive.ArchiveError):
                archive.encode(source, payload_only=True)

    def test_go_missing_uses_literal(self):
        with patch.object(archive, "HELPER", Path("/does-not-exist/optional-helper")):
            zc = zlib.compressobj(0, zlib.DEFLATED, 31)
            z = zc.compress(self.raw) + zc.flush()
            blob = archive.encode(z)
            self.assertEqual(archive.inspect(blob)["recipe"], "stored")
            self.assertEqual(archive.decode(blob), z)
            self.assertEqual(archive.decode(blob, payload_only=True), self.raw)

    @unittest.skipUnless(archive.HELPER.is_file(), "Optional Go build unavailable")
    def test_go_lossless(self):
        z = subprocess.check_output([archive.HELPER], input=self.raw)
        blob = archive.encode(z)
        self.assertEqual(archive.inspect(blob)["recipe"], "gzip-go-1.26.12")
        self.assertEqual(archive.decode(blob), z)
        with patch.object(archive, "HELPER", Path("/no-writer")):
            with self.assertRaises(archive.ArchiveError):
                archive.decode(blob)
            self.assertEqual(archive.decode(blob, payload_only=True), self.raw)
            self.assertEqual(archive.decode(archive.encode(z)), z)

    @unittest.skipUnless(
        archive.HELPER27.is_file(), "Optional Go 1.27 build unavailable"
    )
    def test_go27_lossless_and_fallback(self):
        z = subprocess.check_output([archive.HELPER27, "5"], input=self.raw)
        stamp = b"\x00\x09\x6e\x88"
        z = z[:4] + stamp + z[8:]
        blob = archive.encode(z)
        meta = archive.inspect(blob)
        self.assertEqual(meta["recipe"], "gzip-go-1.27.5")
        self.assertEqual(meta["gzip_level"], 5)
        self.assertEqual(archive.decode(blob), z)
        with patch.object(archive, "HELPER27", Path("/no-second-writer")):
            with self.assertRaises(archive.ArchiveError):
                archive.decode(blob)
            self.assertEqual(archive.decode(blob, payload_only=True), self.raw)
            literal = archive.encode(z)
            self.assertEqual(archive.inspect(literal)["recipe"], "stored")
            self.assertEqual(archive.decode(literal), z)
        # A conflicting deflater with the same timestamp must not be misidentified.
        other = self.gzip()
        other = other[:4] + stamp + other[8:]
        zlib_blob = archive.encode(other)
        self.assertEqual(archive.inspect(zlib_blob)["recipe"], "gzip-zlib")
        self.assertEqual(archive.decode(zlib_blob), other)
        info = archive._parse(blob)
        for level in (0, 1, 6, 9):
            with self.assertRaises(archive.ArchiveError):
                archive.decode(archive._frame(4, level, info.header, info.content, z))

    @unittest.skipUnless(
        archive.CLASSIC.is_file(), "Optional 32K-token writer unavailable"
    )
    def test_classic_writer(self):
        raw = self.raw * 8
        # The retained name is opaque, including the path separator.
        header = bytes.fromhex("1f8b0808000000000003") + b"../station.crx\0"
        source = archive._gzip(header, archive._classic(raw, 6), raw)
        self.assertEqual(gzip.decompress(source), raw)
        for mode in (127, 128, 129):
            blob = archive.encode(source, mode=mode)
            self.assertEqual(archive.inspect(blob)["recipe"], "gzip-classic-32k")
            self.assertEqual(archive.decode(blob), source)
            self.assertEqual(archive.decode(blob, payload_only=True), raw)
            info = archive._parse(blob)
            self.assertEqual(info.header, header)
            for level in (0, 1, 5, 9):
                invalid = archive._frame(5, level, info.header, info.content, source)
                with self.assertRaises(archive.ArchiveError):
                    archive.decode(invalid)
        with patch.object(archive, "CLASSIC", Path("/no-classic")):
            literal = archive.encode(source)
            self.assertEqual(archive.inspect(literal)["recipe"], "stored")
            self.assertEqual(archive.decode(literal), source)
            self.assertEqual(archive.decode(blob, payload_only=True), raw)
            with self.assertRaises(archive.ArchiveError):
                archive.decode(blob)

    def test_byte_integrity(self):
        rng = random.Random(4798)
        blob = archive.encode(self.gzip())
        for _ in range(100):
            b = bytearray(blob)
            b[rng.randrange(len(blob))] ^= 1 << rng.randrange(8)
            with self.assertRaises(archive.ArchiveError):
                archive.decode(bytes(b))
        for cut in (0, 1, 44, len(blob) - 1):
            with self.assertRaises(archive.ArchiveError):
                archive.decode(blob[:cut])
        with self.assertRaises(archive.ArchiveError):
            archive.decode(blob + b"!")

    def test_malformed_header(self):
        z = self.gzip()
        blob = archive.encode(z)
        r = archive._parse(blob)
        with self.assertRaises(archive.ArchiveError):
            archive.decode(
                archive._frame(archive.ZLIB_GZIP, 6, b"BADHEADER!", r.content, z)
            )

    def test_empty_binary(self):
        for value in (b"", bytes(range(256)), bytes(10000), b"RXP1", b"Text only"):
            self.assertEqual(archive.decode(archive.encode(value)), value)

    def test_cli_no_overwrite(self):
        with (
            tempfile.TemporaryDirectory() as d,
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            root = Path(d)
            src, packed, out = [
                root / x for x in ("sample.crx.gz", "sample.rxp", "copy.crx.gz")
            ]
            src.write_bytes(self.gzip())

            def cli(*args):
                return main(list(map(str, args)))

            self.assertEqual(cli("pack", src, "-o", packed), 0)
            self.assertEqual(cli("unpack", packed, "-o", out), 0)
            self.assertEqual(out.read_bytes(), src.read_bytes())
            self.assertEqual(cli("inspect", packed), 0)
            self.assertEqual(cli("verify", packed, "--against", src), 0)
            self.assertEqual(cli("verify", packed, "--against", packed), 2)
            out.write_bytes(b"keep")
            self.assertEqual(cli("unpack", packed, "-o", out), 2)
            self.assertEqual(out.read_bytes(), b"keep")
            self.assertEqual(len(list(root.glob("*.part"))), 0)
            self.assertEqual(cli("pack", src, "-o", src), 2)


if __name__ == "__main__":
    unittest.main()

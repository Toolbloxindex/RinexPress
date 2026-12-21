"""Read-only CLI smoke on a generated source using the locally installed mode 129."""

import gzip
import json
import subprocess
import sys
import tempfile
import unittest
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from fixture import synthetic
from guard import reader


class Physical(unittest.TestCase):
    def test_two_contracts(self):
        codec = reader()
        lib = (
            ROOT
            / "src/rinexpress"
            / ("_native.dll" if sys.platform == "win32" else "_native.so")
        )
        if not lib.is_file():
            self.skipTest("Build the native mode 129 library first")
        original_crx = synthetic(400, 6)
        original = gzip.compress(original_crx, compresslevel=6, mtime=123)
        work = ROOT / "build"
        work.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=work) as folder:
            source = Path(folder) / "sample.crx.gz"
            candidate = Path(folder) / "candidate.rxp"
            source.write_bytes(original)
            command = [sys.executable, str(ROOT / "tools/guard.py"), str(source)]
            pre = json.loads(subprocess.check_output(command))
            self.assertFalse(pre["verified"])
            self.assertEqual(pre["checked_prefix_bytes"], min(len(original), 32768))
            for product, target in (("original", original), ("crx", original_crx)):
                blob = codec.encode(original, payload_only=product == "crx")
                self.assertLess(len(blob), len(original))
                candidate.write_bytes(blob)
                verify = command + ["--candidate", str(candidate), "--product", product]
                dry = json.loads(subprocess.check_output(verify))
                self.assertEqual(dry["send"], "original")
                verify.append("--receiver-compatible")
                result = json.loads(subprocess.check_output(verify))
                self.assertTrue(result["candidate_verified"])
                self.assertEqual(result["send"], "candidate")
                self.assertEqual(result["transmit_sha256"], sha256(blob).hexdigest())
                self.assertEqual(result["recover_sha256"], sha256(target).hexdigest())
                tie = verify + ["--extra", str(len(original) - len(blob))]
                self.assertEqual(
                    json.loads(subprocess.check_output(tie))["send"], "original"
                )
                self.assertEqual(source.read_bytes(), original)
                self.assertEqual(candidate.read_bytes(), blob)
                print(product, len(original), len(blob), "bytes and exact verification")
            invalid = command + [
                "--product",
                "original",
                "--candidate",
                str(candidate),
                "--receiver-compatible",
            ]
            result = subprocess.run(invalid, capture_output=True, check=False)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(b"different bytes", result.stderr)

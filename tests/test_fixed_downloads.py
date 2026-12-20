"""Network-free controls for body accounting, retry and input admission."""

import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import fixed_downloads as transport
import quarter_fetch


def item(i):
    return {"id": i, "url": f"https://example.invalid/{i}.crx.gz"}


class Fake(io.BytesIO):
    def __init__(self, status, data, length=None):
        super().__init__(data)
        self.code = status
        self.headers = {"Content-Length": str(len(data) if length is None else length)}


class TestDownloads(unittest.TestCase):
    def test_schedule(self):
        self.assertEqual(len(quarter_fetch.assignments()), 656)
        keys = quarter_fetch.prior_digests().values()
        self.assertTrue(all(len(s) == 1454 for s in keys))

    def test_retries_and_resume(self):
        with (
            tempfile.TemporaryDirectory() as name,
            mock.patch.object(transport.urllib.request, "build_opener") as factory,
        ):
            responses = {
                0: [Fake(503, b"busy"), Fake(200, b"abc")],
                1: [Fake(404, b"miss")],
                2: [Fake(200, b"x" * 11)],
                3: [Fake(200, b"abc")],
                4: [Fake(200, b"a", 3), Fake(500, b"x")],
            }
            factory.return_value.open.side_effect = lambda url, timeout: responses[
                int(url.split("/")[-1][0])
            ].pop(0)
            rows = [item(i) for i in range(5)]
            cache = Path(name)

            def parse(d):
                return {"digest": transport.sha(d)}

            def run():
                return transport.Campaign(cache, rows, 100, 10, parse).run()

            with mock.patch.object(transport.time, "sleep"):
                first = run()
                self.assertEqual(run(), first)
            self.assertEqual(transport.audit_log(rows, first, 100, 10), 26)
            checked = list(
                transport.reviewed(rows, first, cache, parse, {"digest": set()})
            )
            self.assertEqual(
                [r.get("problem") for r in checked],
                [
                    None,
                    "HTTP 404",
                    "Body exceeds cap",
                    "Repeated input digest",
                    "HTTP 500",
                ],
            )
            self.assertTrue(all(not values for values in responses.values()))
            transport.resource(cache, rows[0]).write_bytes(b"substitution")
            with self.assertRaises(ValueError):
                run()

    def test_never_exceeds_reservations(self):
        with (
            tempfile.TemporaryDirectory() as name,
            mock.patch.object(transport.urllib.request, "build_opener") as factory,
        ):
            rows = [item(0)]
            body = transport.Campaign(Path(name), rows, 9, 10, bytes).run()
            self.assertEqual(transport.audit_log(rows, body, 9, 10), 0)
            factory.assert_not_called()
            self.assertEqual(
                body["requests"][0]["attempts"][0]["problem"], "Campaign cap"
            )

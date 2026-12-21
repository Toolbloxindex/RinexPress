"""Synthetic verification of the observation gate and metadata-only request shape."""

import sys
import unittest
from email.message import Message
from email.utils import formatdate
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from visibility_model import NS, evaluate, late, metadata, stop, validate
from visibility_probe import fields, head
from visibility_select import FIRST, MAX_ATTEMPTS, fixed, schedule


def simulated(request, status=404, when=FIRST + 60, attempt=1):
    h = fields(None)
    h.update(
        {
            "date": formatdate(when, usegmt=True),
            "content-length": "1070364" if status == 200 else "0",
        }
    )
    return {
        **request,
        "attempt": attempt,
        "start_ns": when * NS,
        "steady_ns": when * NS,
        "end_ns": when * NS + NS // 2,
        "elapsed_ns": NS // 2,
        "status": status,
        "headers": h,
        "error": None,
    }


class MockResponse:
    def __init__(self):
        self.headers = Message()
        self.status = 200

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return None

    def getheader(self, key):
        return self.headers.get(key)

    def read(self, *args):
        raise AssertionError("Unexpected body access")


class TestVisibility(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = fixed()
        cls.order = list(schedule(cls.plan))
        cls.first = cls.order[1]

    def test_schedule(self):
        self.assertEqual(len(self.order), MAX_ATTEMPTS)
        self.assertEqual(len({x["url"] for x in self.order}), 33)
        self.assertEqual(self.order[0]["url"], self.order[-1]["url"])
        self.assertEqual(len({x["station"] for x in self.plan["assignments"]}), 8)
        self.assertTrue(late(FIRST, (FIRST + 50) * NS + 1))
        self.assertFalse(late(FIRST, (FIRST + 50) * NS))

    def test_only_head(self):
        with patch("visibility_probe.http.client.HTTPSConnection") as factory:
            connection = factory.return_value
            response = MockResponse()
            response.headers["X-Cache"] = "Hit from a shared intermediary"
            connection.getresponse.return_value = response
            data = head(self.first, 1)
            connection.request.assert_called_once()
            self.assertEqual(connection.request.call_args.args[0], "HEAD")
            self.assertTrue(data["headers"]["cached"])
            connection.close.assert_called_once()
            for item in [
                dict(self.first, url="https://example.invalid/x"),
                dict(
                    self.first, url=self.first["url"].replace("/public/", "/private/")
                ),
            ]:
                with self.assertRaises(ValueError):
                    head(item, 2)
            with self.assertRaises(ValueError):
                head(self.first, 131)
            self.assertEqual(factory.call_count, 1)

    def test_clock_and_cache(self):
        base = simulated(self.first, 200)
        self.assertTrue(metadata(base)["usable"])
        for d in [
            {"date": None},
            {"age": "9"},
            {"cached": True},
            {"content-length": "0"},
            {"warning": True},
            {"date": formatdate(FIRST, usegmt=True)},
            {"date": "invalid"},
            {"duplicates": True},
        ]:
            self.assertFalse(
                metadata(base | {"headers": base["headers"] | d})["usable"]
            )
        self.assertFalse(metadata(base | {"end_ns": base["start_ns"] - 1})["usable"])
        self.assertFalse(metadata(base | {"elapsed_ns": 11 * NS})["usable"])

    def test_transition(self):
        row = self.plan["assignments"][0]
        missing = simulated(self.first)
        ready = simulated(
            self.first | {"delay": 150, "target": FIRST + 150}, 200, FIRST + 150
        )
        self.assertFalse(evaluate(row, [ready])["observed_transition"])
        self.assertTrue(evaluate(row, [missing, ready])["at_least_30"])
        self.assertFalse(evaluate(row, [missing, ready])["at_least_120"])
        lower = simulated(self.first | {"target": FIRST + 32}, 404, FIRST + 32)
        self.assertTrue(evaluate(row, [lower, ready])["at_least_30"])
        self.assertFalse(
            evaluate(row, [simulated(self.first, 404, FIRST + 31), ready])[
                "at_least_30"
            ]
        )
        self.assertFalse(
            evaluate(
                row, [missing | {"headers": missing["headers"] | {"age": "1"}}, ready]
            )["observed_transition"]
        )

    def test_halt(self):
        for status in (301, 400, 401, 403, 405, 429, 500, 503):
            self.assertIsNotNone(stop(simulated(self.first, status), 1070364))
        self.assertIsNone(stop(simulated(self.first, 404), 1070364))
        denied = simulated(self.order[0], 403, FIRST - 60)
        rows, report = validate(self.plan, [denied])
        self.assertEqual(report["decision"], "INCONCLUSIVE")
        self.assertEqual(len(rows), 32)
        with self.assertRaises(ValueError):
            validate(self.plan, [denied, simulated(self.first)])
        signed = simulated(self.first, 404)
        self.assertIsNotNone(
            stop(
                signed | {"headers": signed["headers"] | {"retry-after": "1"}}, 1070364
            )
        )

    def test_full_path(self):
        for success, verdict, attempts in [
            (60, "STOP", 34),
            (150, "PROMISING", 66),
            (600, "PROMISING", 130),
            (999, "INCONCLUSIVE", 130),
        ]:
            receipts = []
            for r in self.order:
                if r["purpose"] == "target":
                    if r["delay"] > success:
                        continue
                    status = 200 if r["delay"] == success else 404
                    when = r["target"] + len(receipts) % 8 + 1
                else:
                    status = 200
                    when = FIRST - 100 if not receipts else FIRST + 3400
                receipts.append(simulated(r, status, when, len(receipts) + 1))
            for i, r in enumerate(receipts):
                r["steady_ns"] = (i + 1) * NS
            rows, report = validate(self.plan, receipts)
            self.assertEqual(len(rows), 32)
            self.assertEqual(report["decision"], verdict)
            self.assertEqual(report["attempts"], attempts)

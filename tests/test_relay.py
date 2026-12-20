"""Test scheduled selection, cost accounting and effect boundaries without station files."""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from relay_analysis import decision_summary, detail
from relay_fetch import audit
from relay_model import Batch, Receiver, aggregate, bootstrap, gate, quantile, wire
from relay_select import OUT, SCHEDULE, estimate, parse, slot


def row_and_receipt():
    base = {
        "id": 1,
        "site": "FAKE",
        "published_bytes": 1_000_000,
        "crx_bytes": 2_500_000,
        "source_sha256": "a" * 64,
        "crx_sha256": "b" * 64,
    }
    row = base | {
        "role": "main",
        "group": "2026293",
        "receiver": "TEST",
        "slot": "0000",
        "station": "FAKE00FRA",
    }

    def stamp(v):
        return {"cpu_s": v, "wall_s": v * 2}

    methods = {}
    for key in ("delivery", "text", "xz6", "zstd19", "srnx", "srnx_zstd19"):
        methods[key] = {
            "verified": True,
            "recipe": "gzip-classic-32k",
            "size": 450_000,
            "sha256": "d" * 64,
            "encode": stamp(0.16),
            "decode": stamp(0.13),
            "verify": stamp(0.13),
        }
    methods["delivery"].update(extract=stamp(0.05), payload_verified=True)
    for k in ("encoder", "decoder", "compare", "compare_restored"):
        methods["srnx"][k] = {"status": 0}
    methods["srnx_zstd19"]["sender_checks"] = [{"status": 0}] * 3
    rec = base | {
        "attempt": 1,
        "methods": methods,
        "total_cpu_s": 1.4,
        "total_wall_s": 2,
        "reference_input": "converted",
        "corrected_reference": False,
        "conversion": {"satellite_lines": 1},
        "conversion_time": stamp(0.04),
        "reference_attempts": [True],
        "gunzip": stamp(0.01),
    }
    return row, rec


def panel():
    row = detail(*row_and_receipt())
    return [
        {**row, "group": day, "site": f"{n:02d}{i:02d}", "slot": slot(q)}
        for n, day in enumerate(SCHEDULE)
        for i in range(8)
        for q in range(8)
    ]


class Relay(unittest.TestCase):
    def test_calendar(self):
        rows = json.loads((OUT / "inputs.json").read_bytes())
        self.assertEqual(len(audit(rows)), 16)
        main = [r for r in rows if r["role"] == "main"]
        self.assertEqual(len(main), 512)
        self.assertEqual(len({r["site"] for r in main}), 64)
        self.assertEqual(slot(95), "2345")

    def test_off_grid_and_units(self):
        names = [
            "GRAC00FRA_R_2026293" + value + "_15M_01S_MO.crx.gz"
            for value in ("1327", "1340", "1345")
        ]
        body = "\n".join(
            f'<a href="{name}">example</a></td><td>date</td><td align="right">412K</td>'
            for name in names
        ).encode()
        out = parse("2026293", body)
        self.assertEqual(out["files"], 3)
        self.assertEqual(out["off_grid"], names[:2])
        self.assertEqual(out["volume"]["nominal"], 3 * 412 * 1024)
        self.assertEqual(estimate({"1.0M": 1})["upper"], 1_153_434)
        self.assertEqual(
            estimate({"123": 1}), {"lower": 123, "nominal": 123, "upper": 123}
        )

    def test_costs(self):
        r = detail(*row_and_receipt())
        self.assertEqual(r["delivery_encode_cpu_s"], 0.16)
        self.assertAlmostEqual(r["text_encode_cpu_s"], 0.17)
        self.assertAlmostEqual(r["srnx_zstd19_encode_cpu_s"], 0.37)
        self.assertAlmostEqual(r["srnx_zstd19_decode_cpu_s"], 0.26)
        one = aggregate([r])
        installed = Receiver(0, 0.0)
        case = one.compare(1, installed)
        self.assertEqual(case["direct_s"], 8.0)
        self.assertAlmostEqual(case["total_s"], wire(450256, 1) + 0.42)
        self.assertAlmostEqual(
            one.compare(5, installed, cached=True)["total_s"], wire(450256, 5) + 0.13
        )
        self.assertAlmostEqual(
            one.compare(one.crossover(installed), installed)["gain"], 0.0
        )
        self.assertGreater(one.compare(1, installed)["gain"], 0)
        self.assertLess(one.compare(100, installed)["gain"], 0)

    def test_unmatched_and_corruption(self):
        row, rec = row_and_receipt()
        rec["methods"]["srnx_zstd19"] = {"verified": False}
        r = detail(row, rec)
        self.assertIsNone(r["srnx_zstd19_bytes"])
        rec["methods"]["delivery"]["payload_verified"] = False
        with self.assertRaises(ValueError):
            detail(row, rec)

    def test_gates_and_grouped_resampling(self):
        data = panel()
        native = Receiver(3_354_701, 0.05)
        inv = json.loads((OUT / "inventory.json").read_bytes())
        d = decision_summary(data, inv, {"cpu": native, "wall": native}, draws=100)
        self.assertEqual(d["status"], "PROMISING")
        self.assertEqual(d["intervals"], bootstrap(data, native, draws=100))
        self.assertEqual(quantile([1, 2, 3, 4], 0.5), 2.5)
        d["intervals"]["cached_5"][0] = 0
        self.assertEqual(gate(d["exact"], d["days"], d["intervals"])[0], "STOP")
        self.assertEqual(
            gate(d["exact"], d["days"][:-1], d["intervals"])[0], "INCONCLUSIVE"
        )
        with self.assertRaises(ValueError):
            bootstrap(data[:-1], native, draws=10)

    def test_software_and_batch_break_even(self):
        r = Receiver(1000, 0.1)
        file = Batch(1, 2000, 1100, 0, 0.2, 0.3, 0.1)
        self.assertEqual(file.crossover(r), 0.0)
        self.assertGreater(file.crossover(r, cold=False), 0.0)
        smaller = Batch(10, 20_000_000, 9_000_000, 0, 1.2, 0.9, 1.1)
        self.assertEqual(
            smaller.summary(r)["cold"]["copies_to_recover_sender_cpu"]["1"], 1
        )
        self.assertIsNone(
            smaller.summary(r)["cold"]["copies_to_recover_sender_cpu"]["100"]
        )


if __name__ == "__main__":
    unittest.main()

"""Receipt integrity checks without any installed codec, station files or sockets."""

import ast
import copy
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import flow_plan
from dispatch_plan import INPUTS, PANELS, schedule, verify
from dispatch_report import audit_run, audit_strategies, summarize, verify_tests
from dispatch_wire import boundaries, deadline_ns
from flow_wire import ACK, HEADER

from tests.test_flow import simulated


def synthetic(offer):
    # Old fixture timing uses a longer wire slot. Preserve the receiver waits
    # while replacing each active pacing interval with the new exact length.
    rows, rec = simulated({**offer, "mbps": 5})
    rec["case"] = offer
    strategy = offer["route"]
    for i, packet in enumerate(rec["sender"]["messages"]):
        source = packet["source"]
        wire = packet["wire"]
        size = source["packet"]["paced_bytes"]
        duration = deadline_ns(size, 8)
        wire.update(
            deadline_ns=duration,
            end_ns=wire["start_ns"] + duration,
            completion_lag_ns=[0 for _ in boundaries(size - ACK.size, 8)],
        )
        if strategy in ("direct", "release"):
            continue
        model = strategy == "hinted"
        source["candidate"]["writer"] = {
            "strategy": strategy,
            "selection": "cold" if not i else "hint",
            "prior": [8, 6] if i else None,
            "after": [8, 6],
            "attempted": bool(i),
            "rejected": False,
            "reason": None,
            "rejected_bytes": None,
            "predicted_size": 3000 if (not model or i) else None,
            "mode": 129 if model else 255,
            "zstd": {"hinted": 7, "plain3": 3, "plain9": 9}[strategy],
        }
    return rows, rec


def get_function(src, name):
    text = (ROOT / "tools" / (src + ".py")).read_text()
    target = next(
        n
        for n in ast.parse(text).body
        if isinstance(n, ast.FunctionDef) and n.name == name
    )
    return ast.dump(target)


class AuditChecks(unittest.TestCase):
    def test_writer_pairs(self):
        from dispatch_switch import sequence

        paths = list(sequence())
        self.assertEqual(len(set(paths)), 24)
        for i, pair in enumerate((("FR", "AU"), ("AU", "FX"), ("FX", "FR"))):
            group = paths[i * 8 : (i + 1) * 8]
            self.assertEqual([x[0] for x in group], list(pair) * 4)
            self.assertEqual([x[1] for x in group], [i * 4 + j // 2 for j in range(8)])

    def test_assignment(self):
        plan = verify()
        self.assertEqual(len(plan["schedule"]), 30)
        self.assertTrue(all(v["possible"] for v in plan["screen"].values()))
        self.assertEqual({row["mbps"] for row in plan["schedule"]}, {8})
        self.assertEqual(
            [x["id"] for x in plan["panels"]["FX"]],
            [i + j for i in range(0, 96, 24) for j in range(4)],
        )
        self.assertEqual(HEADER.size + ACK.size, 120)

    def test_thresholds(self):
        verify_tests()
        with self.assertRaises(ValueError):
            deadline_ns(100, 5)

    def test_unchanged_shared_stages(self):
        for suffix, functions in [
            ("endpoint", ("paced", "transmit")),
            ("wire", ("boundaries",)),
            ("report", ("audit_run",)),
            ("host", ("sample",)),
        ]:
            for name in functions:
                self.assertEqual(
                    get_function("flow_" + suffix, name),
                    get_function("dispatch_" + suffix, name),
                )

    def test_changed_proof(self):
        rows, event = synthetic(schedule()[2])
        _, parts = audit_run(event, rows, (0, 2))
        audit_strategies(event, parts)
        self.assertEqual(parts[1]["selection"], "hint")
        self.assertEqual(parts[0]["prior_kind"], None)
        for key, bad in [
            ("prior", [5, 6]),
            ("after", [5, 6]),
            ("mode", 255),
            ("zstd", 9),
            ("selection", "cold"),
            ("attempted", False),
        ]:
            broken = copy.deepcopy(event)
            broken["sender"]["messages"][1]["source"]["candidate"]["writer"][key] = bad
            with self.assertRaises(ValueError):
                audit_strategies(broken, parts)
        for key in ("header_sha256", "ack_sha256", "disk_sha256", "body_sha256"):
            broken = copy.deepcopy(event)
            broken["receiver"]["records"][1][key] = "0" * 64
            with self.assertRaises(ValueError):
                audit_run(broken, rows, (0, 2))
        broken = copy.deepcopy(event)
        broken["sender"]["replies"][0]["ack_sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            audit_run(broken, rows, (0, 2))

    def test_both_auditors(self):
        offers = schedule()
        records = []
        for offer in offers:
            rows, rec = synthetic(offer)
            records.append(rec)
        plan = {"release": {}, "schedule": offers, "panels": {p: rows for p in PANELS}}
        host = {
            "identity": INPUTS,
            "parent_inputs": flow_plan.INPUTS,
            "cores": [0, 2],
            "go_max_procs": "1",
            "libc": ["glibc"],
            "zstd": "1.5.7",
            "zlib": "1.3.1",
            "release": {},
            "mono_start_ns": 1,
            "ticks_per_s": 100,
            "limit_s": 3600,
        }
        end = {"mono_stop_ns": 31_000_000_000, "records": 30}
        monitor = {
            "readings": [
                {
                    "utc_ns": 2_000_000_100,
                    "logical_cpu_percent": [0, 1, 3, 7],
                    "free_bytes": 30000000,
                }
            ],
            "returncode": 0,
        }

        def verify_round(data, expected):
            value, cases, parts = summarize(plan, host, end, monitor, data)
            self.assertEqual((len(cases), len(parts)), (30, 90))
            self.assertEqual(value["decision"], expected)
            self.assertEqual(value["valid"], 30)
            if shutil.which("node"):
                subprocess.run(
                    ["node", str(ROOT / "tools/dispatch_audit.cjs"), "--synthetic"],
                    input=json.dumps([data, plan, value]).encode(),
                    check=True,
                )

        verify_round(records, "STOP")
        faster = copy.deepcopy(records)
        for event in faster:
            if event["case"]["route"] == "hinted":
                event["sender"]["cpu"]["process_ns"] = 7000
            elif event["case"]["route"] in ("plain3", "plain9"):
                event["sender"]["end_ns"] += 10_000_000
                event["after"]["clock_ns"] += 10_000_000
                event["utc_stop_ns"] += 10_000_000
        verify_round(faster, "PROMISING")
        bad = copy.deepcopy(faster)
        bad[0] = {
            "case": records[0]["case"],
            "problem": "Synthetic abort",
            "integrity": False,
        }
        missing, _, _ = summarize(plan, host, end, monitor, bad)
        self.assertEqual(missing["decision"], "INCONCLUSIVE")
        bad[0]["integrity"] = True
        stop, _, _ = summarize(plan, host, end, monitor, bad)
        self.assertEqual(stop["decision"], "STOP")

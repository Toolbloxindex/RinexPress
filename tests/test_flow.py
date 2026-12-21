"""Receipt-only controls with artificial bytes, malformed proofs and threshold ties."""

import copy
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from flow_plan import INPUTS, schedule, sha, verify
from flow_report import audit_run, summarize, tests
from flow_wire import ACK, HEADER, Expected, boundaries, deadline_ns, make_frame, parse

CORES = (0, 2)


def simulated(offer, count=3):
    begin = 1_000_000_000 * (offer["index"] + 1)
    start = begin + 1
    t = start + 1
    rows = []
    source = []
    recipient = []
    replies = []
    for i in range(count):
        raw = bytes([i]) * 10000
        expected = {
            "id": i,
            "site": "FAKE",
            "source_sha256": sha(raw),
            "published_bytes": len(raw),
        }
        rows.append(expected)
        identity = Expected.from_row(expected)
        packed = offer["route"] != "direct"
        body = raw[:3000] if packed else raw
        frame, packet = make_frame(i, identity, body, packed)
        candidate = (
            {
                "recipe": "gzip-128k",
                "sha256": sha(body),
                "bytes": len(body),
                "encode_ns": 200,
                "verify_ns": 100,
            }
            if packed
            else None
        )
        span = deadline_ns(len(frame) + ACK.size, offer["mbps"])
        per_file = {"id": i, "index": i}
        wire = t + 500
        sent = wire + span
        ack = sent + 100
        source.append(
            {
                "source": {
                    **per_file,
                    "source_sha256": sha(raw),
                    "source_bytes": len(raw),
                    "packet": packet,
                    "start_ns": t,
                    "end_ns": wire - 1,
                    "cpu_ns": 340,
                    "read_ns": 40,
                    "candidate": candidate,
                },
                "wire": {
                    "start_ns": wire,
                    "end_ns": sent,
                    "deadline_ns": span,
                    "completion_lag_ns": [
                        0 for _ in boundaries(len(frame), offer["mbps"])
                    ],
                },
            }
        )
        evidence = {
            k: packet[k]
            for k in (
                "body_sha256",
                "header_sha256",
                "body_bytes",
                "packed",
                "ack_sha256",
            )
        }
        recipient.append(
            {
                **evidence,
                **per_file,
                "arrived_ns": sent + 1,
                "start_ns": sent + 2,
                "decoded_ns": sent + 70,
                "ack_start_ns": ack,
                "ack_end_ns": ack + 1,
                "cpu_ns": 90,
                "disk_sha256": sha(raw),
            }
        )
        replies.append(
            {**per_file, "arrival_ns": ack + 2, "ack_sha256": packet["ack_sha256"]}
        )
        t = ack + 3

    def ticks(k):
        return {"cpu0": [k] * 8, "cpu2": [k] * 8}

    def cost(cpu):
        return {
            "affinity": [cpu],
            "process_ns": 10000,
            "child_ns": 0,
            "max_rss_kib": 50000,
        }

    return rows, {
        "case": offer,
        "sender": {
            "messages": source,
            "replies": replies,
            "cpu": cost(0),
            "start_ns": start,
            "end_ns": t,
        },
        "receiver": {
            "ok": True,
            "start_ns": start + 1,
            "end_ns": t - 2,
            "cpu": cost(2),
            "records": recipient,
        },
        "before": {"clock_ns": begin, "ticks": ticks(1)},
        "after": {"clock_ns": t + 1, "ticks": ticks(3)},
        "equality": [r["source_sha256"] for r in rows],
        "utc_start_ns": begin,
        "utc_stop_ns": t + 1,
    }


class TestFlow(unittest.TestCase):
    def test_schedule(self):
        plan = verify()
        self.assertEqual(len(plan["schedule"]), 30)
        self.assertEqual(
            [x["route"] for x in schedule()[:6]],
            ["direct", "serial", "pipeline", "pipeline", "serial", "direct"],
        )
        self.assertEqual(
            [x["id"] for x in plan["panels"]["AU"]],
            [i + j for i in range(0, 256, 32) for j in (0, 3)],
        )

    def test_thresholds(self):
        tests()

    def test_packet(self):
        row = {"id": 7, "published_bytes": 100, "source_sha256": sha(bytes(100))}
        expected = Expected.from_row(row)
        frame, _ = make_frame(0, expected, bytes(100), False)
        meta = parse(frame[: HEADER.size], 0, expected)
        meta.verify(frame[HEADER.size :])
        self.assertFalse(meta.packed)
        with self.assertRaises(ValueError):
            meta.verify(bytes(99))
        with self.assertRaises(ValueError):
            parse(frame[: HEADER.size], 1, expected)
        with self.assertRaises(ValueError):
            expected.verify_ack(bytes(36))

    def test_tampering(self):
        for run in schedule()[:3]:
            rows, proof = simulated(run)
            self.assertTrue(audit_run(proof, rows, CORES)[0]["valid"])
            for component, key in [
                ("receiver", "disk_sha256"),
                ("receiver", "body_sha256"),
                ("sender", "ack_sha256"),
            ]:
                broken = copy.deepcopy(proof)
                broken[component]["replies" if component == "sender" else "records"][0][
                    key
                ] = "0" * 64
                with self.assertRaises(ValueError):
                    audit_run(broken, rows, CORES)
            broken = copy.deepcopy(proof)
            broken["receiver"]["cpu"]["affinity"] = [0]
            self.assertFalse(audit_run(broken, rows, CORES)[0]["valid"])
            broken = copy.deepcopy(proof)
            broken["sender"]["messages"][1]["wire"]["completion_lag_ns"] = []
            with self.assertRaises(ValueError):
                audit_run(broken, rows, CORES)
            broken = copy.deepcopy(proof)
            broken["sender"]["messages"][2]["source"]["start_ns"] = proof["sender"][
                "messages"
            ][0]["source"]["start_ns"]
            with self.assertRaises(ValueError):
                audit_run(broken, rows, CORES)

    def test_complete_replay(self):
        records = []
        for offer in schedule():
            rows, proof = simulated(offer)
            records.append(proof)
        plan = {
            "release": {},
            "schedule": schedule(),
            "panels": {"FR": rows, "AU": rows},
        }
        host = {
            "identity": INPUTS,
            "cores": [0, 2],
            "go_max_procs": "1",
            "libc": ["glibc"],
            "zstd": "1.5.7",
            "zlib": "1.3.1",
            "release": {},
            "mono_start_ns": 1,
            "ticks_per_s": 100,
            "limit_s": 5400,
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
        report, cases, files = summarize(plan, host, end, monitor, records)
        if shutil.which("node"):
            audit = Path(__file__).resolve().parents[1] / "tools" / "flow_audit.cjs"
            subprocess.run(
                ["node", str(audit), "--synthetic"],
                input=json.dumps([records, plan, report]).encode(),
                check=True,
            )
        self.assertEqual((len(cases), len(files)), (30, 90))
        self.assertEqual(report["decision"], "STOP")
        self.assertEqual(report["by_panel"]["AU"]["20"]["status"], "DESCRIPTIVE")
        self.assertEqual(report["valid"], 30)
        records[0] = {
            "case": records[0]["case"],
            "problem": "Synthetic abort",
            "integrity": False,
        }
        delay, _, _ = summarize(plan, host, end, monitor, records)
        self.assertEqual(
            delay["by_panel"]["FR"]["1"]["rounds"][0]["decision"], "INCONCLUSIVE"
        )
        records[0]["integrity"] = True
        stop, _, _ = summarize(plan, host, end, monitor, records)
        self.assertEqual(stop["by_panel"]["FR"]["1"]["rounds"][0]["decision"], "STOP")

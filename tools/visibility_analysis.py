"""Audit one observed series of status codes. This script makes no requests."""

import argparse
import csv
import io
import json
from datetime import datetime

from visibility_model import NS, metadata, validate
from visibility_select import (
    CACHE,
    END,
    FIRST,
    OUT,
    ROOT,
    fixed,
    read,
    require,
    save,
    serialize,
    sha,
)


def csv_rows(rows):
    buf = io.StringIO(newline="")
    out = csv.DictWriter(buf, list(rows[0]), lineterminator="\n")
    out.writeheader()
    out.writerows(rows)
    return buf.getvalue().encode()


def analyze(check, check_source):
    plan = fixed()
    folder = OUT if check else CACHE
    initial = read(folder / "start.json")
    end = read(folder / "end.json")
    require(initial["identity"] == sha(serialize(plan)), "Different assignment")
    if check_source:
        for name, value in initial["tools"].items():
            require(
                sha((ROOT / "tools" / name).read_bytes()) == value, "Different observer"
            )
    start = datetime.fromisoformat(initial["start_utc"]).timestamp()
    finish = datetime.fromisoformat(end["stop_utc"]).timestamp()
    require(
        FIRST - 1800 <= start < FIRST and start < finish <= END, "Observation interval"
    )
    content = (folder / "events.jsonl").read_bytes()
    events = [json.loads(line) for line in content.splitlines()]
    require(bool(events), "Empty observation log")
    rows, summary = validate(plan, events)
    require(
        end["attempts"] == summary["attempts"] and end["halt"] == summary["halt"],
        "Termination",
    )
    measured = []
    last_end = 0
    for event in events:
        if "status" not in event:
            continue
        attempt = event["attempt"]
        if not check:
            reservation = read(folder / f"reservation-{attempt:03d}.json")
            require(
                reservation
                == {k: event[k] for k in ("purpose", "id", "target", "delay", "url")},
                "Request reservation",
            )
        require(event["steady_ns"] >= last_end, "Concurrent requests")
        last_end = event["steady_ns"] + event["elapsed_ns"]
        values = metadata(event)
        target = event["target"]
        close = target - event["delay"] if target is not None else None
        measured.append(
            {
                "attempt": attempt,
                "purpose": event["purpose"],
                "id": event["id"],
                "planned_s": event["delay"],
                "status": event["status"],
                "error": event["error"],
                "request_lag_s": None
                if close is None
                else (event["start_ns"] - close * NS) / NS,
                "elapsed_s": event["elapsed_ns"] / NS,
                "date_offset_s": values["offset_mid_s"],
                "date": event["headers"]["date"],
                "last_modified": event["headers"]["last-modified"],
                "age": event["headers"]["age"],
                "cache_signal": event["headers"]["cached"],
                "reported_length": values["bytes"],
                "usable": values["usable"],
                "issues": " ".join(values["issues"]),
            }
        )
    if not check:
        require(
            len(list(folder.glob("reservation-*.json"))) == len(measured),
            "Unreported request",
        )
    summary.update(
        assigned=len(rows),
        start_utc=initial["start_utc"],
        stop_utc=end["stop_utc"],
        elapsed_s=finish - start,
        markers_sha256=sha(content),
        request_elapsed_s=sum(r["elapsed_s"] for r in measured),
        by_station={
            k: {
                "present": sum(
                    r["observed_presence"] for r in rows if r["station"] == k
                ),
                "delayed_30": sum(r["at_least_30"] for r in rows if r["station"] == k),
            }
            for k in sorted({r["station"] for r in rows})
        },
    )
    files = {
        "start.json": serialize(initial),
        "end.json": serialize(end),
        "events.jsonl": content,
        "summary.json": serialize(summary),
        "observed.csv": csv_rows(rows),
        "requests.csv": csv_rows(measured),
    }
    for name, value in files.items():
        save(OUT / name, value, check)
    print(
        summary["decision"], summary["attempts"], "HEAD attempts", summary["statuses"]
    )
    print(
        "Pairs of observed 404 then 200",
        summary["observed_transitions"],
        "with lower bound in seconds",
        summary["at_least_s"],
    )
    print(
        "Controls",
        summary["controls"],
        "stop",
        summary["halt"],
        "issues",
        summary["issues"],
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    p.add_argument("--check-source", action="store_true")
    args = p.parse_args()
    analyze(args.check, args.check_source)

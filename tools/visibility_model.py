"""Precommitted reliability and transition rules for the public HEAD observations."""

from collections import Counter
from email.utils import parsedate_to_datetime

from visibility_select import MAX_ATTEMPTS, require, schedule

NS = 1_000_000_000


def http_date(text):
    if not text:
        return None
    try:
        dt = parsedate_to_datetime(text)
        if dt.tzinfo is None:
            return None
        return int(dt.timestamp()) * NS
    except (ValueError, TypeError, OverflowError, OSError):
        return None


def decimal_count(text):
    if (
        isinstance(text, str)
        and text.isascii()
        and text.isdecimal()
        and len(text) <= 18
    ):
        return int(text)
    return None


def late(target, observed):
    return target is not None and observed > (target + 50) * NS


def metadata(event):
    status = event["status"]
    start = event["start_ns"]
    end = event["end_ns"]
    header = event["headers"]
    server = http_date(header["date"])
    length = decimal_count(header["content-length"])
    age = header["age"]
    issues = []
    if status not in (200, 404):
        issues.append("unusable_status")
    if status == 200 and not length:
        issues.append("unknown_or_empty")
    if server is None or server > end + 5 * NS or server + NS < start - 5 * NS:
        issues.append("clock")
    if (
        end < start
        or end - start > 10 * NS
        or event["elapsed_ns"] > 10 * NS
        or abs(end - start - event["elapsed_ns"]) > NS
    ):
        issues.append("local_clock")
    if late(event["target"], start):
        issues.append("schedule")
    if age is not None and decimal_count(age) != 0:
        issues.append("response_age")
    if header["warning"] or header["cached"]:
        issues.append("cache_signal")
    if header["duplicates"]:
        issues.append("ambiguous_metadata")
    return {
        "usable": not issues,
        "issues": issues,
        "bytes": length,
        "server_ns": server,
        "offset_mid_s": None
        if server is None
        else (server + NS // 2 - (start + end) // 2) / NS,
        "lower_ns": None if server is None else min(start, server) - 2 * NS,
        "upper_ns": None if server is None else max(end, server + NS) + 2 * NS,
        "modified_ns": http_date(header["last-modified"]),
    }


def stop(event, control_length):
    if event["error"]:
        return "transport"
    if event["status"] not in (200, 404) or event["headers"]["retry-after"] is not None:
        return "nonstandard_status_or_retry"
    if event["purpose"] != "target":
        data = metadata(event)
        if (
            event["status"] != 200
            or not data["usable"]
            or data["bytes"] != control_length
        ):
            return "calibration"
    return None


def evaluate(assignment, attempts):
    close = assignment["close_utc"] * NS
    history = [(e, metadata(e)) for e in attempts if "status" in e]
    positive = [(e, d) for e, d in history if d["usable"] and e["status"] == 200]
    misses = [d for e, d in history if e["status"] == 404 and d["usable"]]
    require(len(positive) <= 1, "Repeated success")
    got = positive[0][1] if positive else None
    lower = max((d["lower_ns"] for d in misses), default=None)
    upper = got["upper_ns"] if got else None
    confirmed = bool(got and misses and lower < upper)
    early = bool(positive and positive[0][0]["delay"] == 60)
    if confirmed:
        status = "observed_absence_then_presence"
    elif early:
        status = "present_at_first_check"
    elif got:
        status = "presence_without_reliable_absence"
    else:
        status = "no_reliable_presence"

    def relative(stamp):
        return None if stamp is None else (stamp - close) / NS

    modified = got["modified_ns"] if got else None
    return {
        "id": assignment["id"],
        "station": assignment["station"],
        "slot": assignment["slot"],
        "classification": status,
        "checks": len(history),
        "status_sequence": " ".join(str(e["status"]) for e, _ in history),
        "unreliable": sum(not d["usable"] for _, d in history),
        "observed_presence": bool(got),
        "observed_transition": confirmed,
        "last_absence_lower_s": relative(lower),
        "first_presence_upper_s": relative(upper),
        "modified_s": relative(modified),
        "modified_before_absence": bool(
            confirmed and modified is not None and modified < lower
        ),
        "modified_after_presence": bool(
            got and modified is not None and modified > upper
        ),
        "announced_bytes": got["bytes"] if got else None,
        "remaining_after_check_s": 300 - relative(upper) if upper is not None else None,
        **{
            f"at_least_{limit}": confirmed and lower >= close + limit * NS
            for limit in (30, 120, 300)
        },
    }


def classify(rows, complete):
    present = [r for r in rows if r["observed_presence"]]
    sites = Counter(r["station"] for r in rows if r["at_least_30"])
    repeated = [k for k in sorted(sites) if sites[k] >= 2]
    distinct = len({r["station"] for r in present})
    slots = len({r["slot"] for r in present})
    eligible = complete and len(present) >= 24 and distinct >= 6 and slots >= 3
    return {
        "decision": ("PROMISING" if len(repeated) >= 2 else "STOP")
        if eligible
        else "INCONCLUSIVE",
        "eligible": eligible,
        "complete_controls": complete,
        "present": len(present),
        "sites_with_presence": distinct,
        "quarters_with_presence": slots,
        "repeated_sites": repeated,
        "observed_transitions": sum(r["observed_transition"] for r in rows),
        "modified_before_absence": sum(r["modified_before_absence"] for r in rows),
        "modified_after_presence": sum(r["modified_after_presence"] for r in rows),
        "classifications": dict(
            sorted(Counter(r["classification"] for r in rows).items())
        ),
        "at_least_s": {
            str(v): sum(r[f"at_least_{v}"] for r in rows) for v in (30, 120, 300)
        },
    }


def validate(plan, events):
    known = plan["control"]["published_bytes"]
    done = set()
    by_id = {r["id"]: [] for r in plan["assignments"]}
    pos = 0
    count = 0
    controls = 0
    halt = None
    last = None
    actual = []
    for req in schedule(plan):
        if req["purpose"] == "target" and req["id"] in done:
            continue
        if pos == len(events):
            break
        event = events[pos]
        pos += 1
        require(all(req[k] == event[k] for k in req), "Different public path or order")
        if "skipped_ns" in event:
            require(late(req["target"], event["skipped_ns"]), "Invalid scheduling miss")
            continue
        count += 1
        require(event["attempt"] == count <= MAX_ATTEMPTS, "Request budget")
        require(last is None or event["steady_ns"] - last >= NS, "Request rate")
        last = event["steady_ns"]
        if req["target"] is not None:
            require(event["start_ns"] >= req["target"] * NS, "Early request")
            by_id[event["id"]].append(event)
            if event["status"] == 200:
                done.add(event["id"])
        detail = metadata(event)
        actual.append(detail)
        halt = stop(event, known)
        if halt:
            break
        if req["purpose"] != "target":
            controls += 1
    require(pos == len(events), "Unregistered attempt")
    rows = [evaluate(x, by_id[x["id"]]) for x in plan["assignments"]]
    complete = controls == 2 and not halt
    offsets = [a["offset_mid_s"] for a in actual if a["offset_mid_s"] is not None]
    return rows, {
        **classify(rows, complete),
        "attempts": count,
        "halt": halt,
        "controls": controls,
        "skips": len(events) - count,
        "statuses": dict(
            sorted(Counter(str(r["status"]) for r in events if "status" in r).items())
        ),
        "time_offsets_s": [min(offsets), max(offsets)] if offsets else None,
        "issues": dict(
            sorted(Counter(k for row in actual for k in row["issues"]).items())
        ),
        "body_requests": 0,
    }

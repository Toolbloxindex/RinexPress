"""One foreground, read-only, no-body observation of the registered public names."""

import http.client
import json
import re
import sys
import time
from datetime import UTC, datetime
from urllib.parse import urlsplit

from public_https import context
from visibility_model import NS, late, metadata, stop, validate
from visibility_select import (
    BASE,
    CACHE,
    END,
    FIRST,
    MAX_ATTEMPTS,
    ROOT,
    fixed,
    require,
    save,
    schedule,
    serialize,
    sha,
)

FIELDS = (
    "date",
    "last-modified",
    "content-length",
    "age",
    "retry-after",
    "cache-control",
    "expires",
    "pragma",
)
READERS = (
    "visibility_select.py",
    "visibility_model.py",
    "visibility_probe.py",
    "public_https.py",
)


def fields(reply):
    h = {k: reply.getheader(k) if reply is not None else None for k in FIELDS}

    def header(name):
        return (reply.getheader(name) or "") if reply is not None else ""

    tokens = {}
    for key in (
        "x-cache",
        "cf-cache-status",
        "x-cache-hits",
        "x-webcache-source",
        "cache-status",
    ):
        content = header(key).upper()
        if not content:
            continue
        if key == "x-cache-hits":
            values = re.findall(r"\d+", content)
        elif key == "x-webcache-source":
            values = (
                [content] if re.fullmatch(r"[A-Z0-9._-]{1,48}", content) else ["OTHER"]
            )
        else:
            values = re.findall(
                r"HIT|STALE|MISS|ERROR|REVALIDATED|BYPASS|DYNAMIC|EXPIRED|UPDATING",
                content,
            ) or ["OTHER"]
        tokens[key] = values
    h.update(
        cache_tokens=tokens,
        cached=bool(
            any(x in ("HIT", "STALE", "UPDATING") for v in tokens.values() for x in v)
            or any(int(v) > 0 for v in tokens.get("x-cache-hits", []))
            or "FILESTREAM" in header("x-webcache-source").upper()
        ),
        warning=bool(header("warning")),
        via=bool(header("via")),
        duplicates=bool(
            reply is not None
            and any(
                len(reply.headers.get_all(k, [])) > 1
                for k in ("date", "last-modified", "content-length", "age")
            )
        ),
    )
    return h


def head(item, attempt):
    path = urlsplit(item["url"])
    require(1 <= attempt <= MAX_ATTEMPTS, "Request cap")
    require(
        path.scheme == "https"
        and path.netloc == urlsplit(BASE).netloc
        and not path.fragment
        and not path.query
        and re.fullmatch(
            r"/public/highrate/2026/(?:355/01|347/22)/[A-Z0-9_]+\.crx\.gz", path.path
        ),
        "Public endpoint only",
    )
    headers = {
        "User-Agent": "RinexPress-availability-check/1.0",
        "Cache-Control": "no-cache",
        "Pragma": "no-cache",
        "Connection": "close",
    }
    connection = http.client.HTTPSConnection(path.hostname, timeout=8, context=context)
    start = time.time_ns()
    steady = time.monotonic_ns()
    problem = None
    status = 0
    values = fields(None)
    try:
        connection.request("HEAD", path.path, headers=headers)
        with connection.getresponse() as reply:
            status = reply.status
            values = fields(reply)
    except (OSError, http.client.HTTPException, ValueError) as err:
        problem = type(err).__name__
    finally:
        end = time.time_ns()
        elapsed = time.monotonic_ns() - steady
        connection.close()
    return {
        **item,
        "attempt": attempt,
        "start_ns": start,
        "end_ns": end,
        "steady_ns": steady,
        "elapsed_ns": elapsed,
        "status": status,
        "headers": values,
        "error": problem,
    }


def stamp():
    return datetime.now(UTC).isoformat()


def wait_until(target, prev):
    while True:
        t = time.time_ns()
        require(t < END * NS, "Study closed")
        gap = 0 if prev is None else prev + 1_050_000_000 - time.monotonic_ns()
        wait = 0 if target is None else target * NS - t
        left = max(wait, gap)
        if left <= 0:
            return t
        time.sleep(min(10, left / NS))


def invoke():
    plan = fixed()
    require(
        FIRST - 1800 <= time.time() < FIRST, "Outside the registered launch interval"
    )
    CACHE.mkdir(parents=True, exist_ok=False)
    initial = {
        "start_utc": stamp(),
        "identity": sha(serialize(plan)),
        "tools": {name: sha((ROOT / "tools" / name).read_bytes()) for name in READERS},
        "python": sys.version,
    }
    save(CACHE / "start.json", serialize(initial))
    done = set()
    last = None
    count = 0
    events = []
    halt = None
    with (CACHE / "events.jsonl").open("xb", buffering=0) as stream:
        for req in schedule(plan):
            if req["purpose"] == "target" and req["id"] in done:
                continue
            observed = wait_until(req["target"], last)
            if late(req["target"], observed):
                rec = {**req, "skipped_ns": observed}
            else:
                count += 1
                require(count <= MAX_ATTEMPTS, "Budget")
                save(CACHE / f"reservation-{count:03d}.json", serialize(req))
                rec = head(req, count)
                last = rec["steady_ns"]
                if req["purpose"] == "target" and rec["status"] == 200:
                    done.add(req["id"])
                halt = stop(rec, plan["control"]["published_bytes"])
            events.append(rec)
            stream.write((json.dumps(rec, separators=(",", ":")) + "\n").encode())
            if "status" in rec:
                print(
                    stamp(),
                    count,
                    rec["purpose"],
                    rec["id"],
                    rec["delay"],
                    rec["status"],
                    metadata(rec)["issues"],
                    flush=True,
                )
            if halt:
                print("Stopped", halt, flush=True)
                break
    _, check = validate(plan, events)
    require(check["attempts"] == count and check["halt"] == halt, "Event accounting")
    save(
        CACHE / "end.json",
        serialize({"stop_utc": stamp(), "attempts": count, "halt": halt}),
    )
    print("HEAD attempts", count, "object bodies 0", flush=True)


if __name__ == "__main__":
    invoke()

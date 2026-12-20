"""Download fixed public HTTPS objects under a cumulative body budget."""

import collections
import concurrent.futures
import http.client
import json
import re
import threading
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime

from fetch import sha, write
from public_https import context


def require(ok, label):
    if not ok:
        raise ValueError(label)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def resource(cache, row):
    name = row["url"].rsplit("/", 1)[1]
    require(
        row["url"].startswith("https://")
        and re.fullmatch(r"[A-Z0-9_]+\.(?:crx|rnx)\.gz", name),
        "Unexpected object name",
    )
    return cache / name


def now():
    return datetime.now(UTC).isoformat()


def fetch_once(url, limit, parse):
    """Charge the full reservation on a read interruption of unknown extent."""
    response = None
    status = 0
    data = bytearray()
    err = None
    retry = False
    debit = 0
    try:
        try:
            opener = urllib.request.build_opener(
                NoRedirect(), urllib.request.HTTPSHandler(context=context)
            )
            response = opener.open(url, timeout=75)
        except urllib.error.HTTPError as problem:
            response = problem
        status = response.code
        if status != 200:
            retry = status in (408, 429, 500, 502, 503, 504)
            err = f"HTTP {status}"
        while len(data) < limit:
            block = response.read(min(32768, limit - len(data)))
            if not block:
                break
            data += block
        if len(data) == limit:
            err, retry = "Body exceeds cap", False
        elif status == 200:
            announced = response.headers.get("Content-Length")
            if announced is not None and int(announced) != len(data):
                err, retry = "Incomplete response", True
            else:
                parse(bytes(data))
    except (http.client.HTTPException, urllib.error.URLError, OSError) as exc:
        debit = limit
        err, retry = type(exc).__name__, True
    except (ValueError, EOFError) as exc:
        err = type(exc).__name__
    finally:
        if response is not None:
            response.close()
    return bytes(data), {
        "http": status,
        "observed_bytes": len(data),
        "charged_bytes": max(debit, len(data)),
        "retryable": retry,
        "problem": err,
    }


class Campaign:
    """Reserve before starting a request, so even an interrupted run is bounded."""

    def __init__(self, cache, rows, limit, body_limit, parse):
        self.lock = threading.Lock()
        self.limit, self.body_limit = limit, body_limit
        self.cache, self.parse = cache, parse
        self.cache.mkdir(exist_ok=True, parents=True)
        self.receipts = cache / "attempts"
        self.receipts.mkdir(exist_ok=True)
        self.log = collections.defaultdict(list)
        self.debit = 0
        self.rows = rows
        require(
            len({resource(cache, r) for r in rows}) == len(rows), "Object collision"
        )
        for i, row in enumerate(rows):
            require(row["id"] == i, "Assignment order")
            path = self.path(i)
            if path.exists():
                obj = json.loads(path.read_bytes())
                require(obj["url"] == row["url"], "Assignment changed")
                self.log[i] = obj["attempts"]
                for attempt in self.log[i]:
                    self.debit += attempt["charged_bytes"]
            if resource(cache, row).exists():
                require(self.log[i], "Unexpected preexisting file")
        require(self.debit <= self.limit, "Cumulative cap")

    def path(self, i):
        return self.receipts / f"{i:04d}.json"

    def record(self, i):
        obj = {"url": self.rows[i]["url"], "attempts": self.log[i]}
        write(self.path(i), obj)

    def download(self, row):
        i = row["id"]
        dest = resource(self.cache, row)
        attempts = self.log[i]
        if dest.exists():
            data = dest.read_bytes()
            if attempts[-1]["problem"] == "Interrupted":
                self.parse(data)
                with self.lock:
                    attempts[-1].update(
                        problem=None,
                        observed_bytes=len(data),
                        retryable=False,
                        source_sha256=sha(data),
                    )
                    self.record(i)
            require(attempts[-1].get("source_sha256") == sha(data), "Cache mismatch")
            return
        while len(attempts) < 2 and (not attempts or attempts[-1]["retryable"]):
            time.sleep(2.0 if attempts else 0.1)
            with self.lock:
                if self.debit + self.body_limit > self.limit:
                    attempts.append(
                        {
                            "problem": "Campaign cap",
                            "observed_bytes": 0,
                            "charged_bytes": 0,
                            "retryable": False,
                            "utc": now(),
                        }
                    )
                    self.record(i)
                    return
                self.debit += self.body_limit
                attempts.append(
                    {
                        "problem": "Interrupted",
                        "observed_bytes": 0,
                        "charged_bytes": self.body_limit,
                        "retryable": True,
                        "utc": now(),
                    }
                )
                self.record(i)
            data, details = fetch_once(row["url"], self.body_limit, self.parse)
            if not details["problem"]:
                temp = dest.with_suffix(".tmp")
                temp.write_bytes(data)
                temp.replace(dest)
                details["source_sha256"] = sha(data)
            with self.lock:
                self.debit -= self.body_limit - details["charged_bytes"]
                attempts[-1].update(details)
                self.record(i)

    def run(self):
        started = time.monotonic()
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            for n, _ in enumerate(pool.map(self.download, self.rows), 1):
                if n % 20 == 0 or n == len(self.rows):
                    print(
                        n,
                        "of",
                        len(self.rows),
                        "charged",
                        self.debit,
                        "B",
                        round(time.monotonic() - started, 1),
                        "s",
                        flush=True,
                    )
        return {
            "charged_bytes": self.debit,
            "limit_bytes": self.limit,
            "body_limit": self.body_limit,
            "requests": [
                {"id": row["id"], "attempts": self.log[row["id"]]} for row in self.rows
            ],
        }


def audit_log(rows, receipts, limit, body_limit):
    total = 0
    require(
        receipts["limit_bytes"] == limit and receipts["body_limit"] == body_limit,
        "Wrong acquisition budget",
    )
    for row, record in zip(rows, receipts["requests"], strict=True):
        attempts = record["attempts"]
        require(
            row["id"] == record["id"]
            and 1 <= len(attempts) <= 2
            and (len(attempts) == 1 or attempts[0]["retryable"]),
            "Wrong attempt count or order",
        )
        for attempt in attempts:
            n = attempt["charged_bytes"]
            require(0 <= attempt["observed_bytes"] <= n <= body_limit, "Invalid charge")
            total += n
    require(receipts["charged_bytes"] == total <= limit, "Excess transfer")
    return total


def reviewed(rows, receipts, cache, parse, old_digests):
    seen = {key: set(vals) for key, vals in old_digests.items()}
    for row, record in zip(rows, receipts["requests"], strict=True):
        last = record["attempts"][-1]
        if last["problem"] is not None:
            yield dict(row, problem=last["problem"])
            continue
        data = resource(cache, row).read_bytes()
        require(
            sha(data) == last["source_sha256"] and len(data) == last["observed_bytes"],
            "Wrong original",
        )
        info = parse(data)
        if any(info[k] in digests for k, digests in seen.items()):
            yield dict(row, problem="Repeated input digest", rejected=info)
            continue
        for key, digests in seen.items():
            digests.add(info[key])
        yield dict(row, **info)

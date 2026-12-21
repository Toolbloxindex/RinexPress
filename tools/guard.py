"""Read-only dispatcher for a trusted local original and an optional candidate.

Without a candidate, read at most 32 KiB of the original and print an advisory.
With a candidate, verify a complete source, receiver opt-in and bytes restored by
the local installed decoder. No files are modified or sent.
"""

import argparse
import hashlib
import json
import re
import sys
import zlib
from collections import Counter
from pathlib import Path

LIMIT = 32768
PRODUCTS = ("original", "crx")


# Same frozen declaration rule as tools/track_select.py. Kept local for a
# standard-library-only preflight with no network code or scientific dependencies.
def classify(block):
    """Read declared orders only from the first ordinary epoch's satellite rows."""
    raw = zlib.decompressobj(wbits=31).decompress(block, 262144)
    if b"CRINEX" not in raw[:160]:
        return {"category": "unreadable"}
    end = re.search(rb"(?m)^.{60}END OF HEADER[^\n]*\n", raw)
    if not end:
        return {"category": "short"}
    schema = {}
    for line in raw[: end.end()].splitlines():
        if (
            line[60:].startswith(b"SYS / # / OBS TYPES")
            and line[:1] != b" "
            and line[3:6].strip().isdigit()
        ):
            schema[line[:1]] = int(line[3:6])
    lines = raw[end.end() :].splitlines()
    if (
        len(lines) < 3
        or not lines[0].startswith(b">")
        or lines[0][31:32] not in (b"0", b"1")
        or not lines[0][32:35].strip().isdigit()
    ):
        return {"category": "no_epoch"}
    n = int(lines[0][32:35])
    if not 1 <= n <= 256 or len(lines) < n + 3:
        return {"category": "short"}
    orders = Counter()
    for i, line in enumerate(lines[2 : n + 2]):
        sat = lines[0][41 + 3 * i : 44 + 3 * i]
        count = schema.get(sat[:1])
        if not count or count > 128 or not re.fullmatch(rb"[A-Z][0-9 ][0-9]", sat):
            return {"category": "unrecognized"}
        for token in line.split(b" ")[:count]:
            match = re.fullmatch(rb"([0-9])&-?[0-9]+", token)
            if match:
                orders[str(int(match[1]))] += 1
    lower = sum(orders[str(i)] for i in range(3))
    total = sum(orders.values())
    if total >= 24 and orders["3"] >= 8 and lower >= 8:
        klass = "mixed"
    elif total >= 24 and orders["3"] == total:
        klass = "ordinary"
    elif lower:
        klass = "other-low"
    else:
        klass = "other"
    return {"category": klass, "orders": dict(sorted(orders.items())), "satellites": n}


def preflight(block):
    if len(block) > LIMIT:
        raise ValueError("Expected at most 32768 bytes")
    try:
        return classify(block)
    except zlib.error:
        return {"category": "unreadable"}


def choose(original, candidate, *, compatible, verified, extra=0):
    """Compare whole delivered lengths. Unknown receiver and ties keep the gzip."""
    if any(type(n) is not int or n < 0 for n in (original, candidate, extra)):
        raise ValueError("Invalid byte counts")
    if min(original, candidate) == 0:
        raise ValueError("Empty file")
    if compatible is True and verified is True and candidate + extra < original:
        return "candidate"
    return "original"


def reader():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    from rinexpress import archive

    return archive


def decide(original, candidate, *, product, compatible=False, extra=0):
    if product not in PRODUCTS:
        raise ValueError("Unknown delivery requirement")
    codec = reader()
    if not (
        0 < len(original) <= codec.MAX_FILE and 0 < len(candidate) <= codec.MAX_ARCHIVE
    ):
        raise ValueError("File outside local size limit")
    raw = codec._inflate(original)
    if not raw:
        raise ValueError("Empty original payload")
    target = raw if product == "crx" else original
    verified = False
    if compatible:
        restored = codec.decode(candidate, payload_only=product == "crx")
        if restored != target:
            raise ValueError("Candidate restores different bytes")
        verified = True
    selection = choose(
        len(original),
        len(candidate),
        extra=extra,
        compatible=compatible,
        verified=verified,
    )
    use = selection == "candidate"
    data = candidate if use else original
    return {
        "requested": product,
        "send": selection,
        "receiver": ("extract-crx" if product == "crx" else "restore-original")
        if use
        else ("gunzip" if product == "crx" else "unchanged"),
        "candidate_verified": verified,
        "receiver_compatible": compatible,
        "original_bytes": len(original),
        "candidate_bytes": len(candidate),
        "extra_candidate_bytes": extra,
        "wire_bytes": len(data) + (extra if use else 0),
        "transmit_sha256": hashlib.sha256(data).hexdigest(),
        "recover_sha256": hashlib.sha256(target).hexdigest(),
    }


def read_limited(file, limit):
    with file.open("rb") as stream:
        if file.stat().st_size > limit:
            raise ValueError("File exceeds local size limit")
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError("File changed during read")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("--candidate", type=Path)
    parser.add_argument("--product", choices=PRODUCTS, default="original")
    parser.add_argument(
        "--receiver-compatible",
        action="store_true",
        help="Recipient has confirmed support for this candidate and product.",
    )
    parser.add_argument(
        "--extra",
        type=int,
        default=0,
        help="Additional transport bytes charged only if the archive is sent.",
    )
    args = parser.parse_args()
    if args.candidate is None:
        if args.receiver_compatible or args.extra:
            parser.error("Pass --candidate for the full check")
        with args.original.open("rb") as source:
            prefix = source.read(LIMIT)
        decision = preflight(prefix)
        decision.update(
            checked_prefix_bytes=len(prefix),
            verified=False,
            advisory="Compare verified total sizes before dispatch.",
        )
    else:
        codec = reader()
        decision = decide(
            read_limited(args.original, codec.MAX_FILE),
            read_limited(args.candidate, codec.MAX_ARCHIVE),
            product=args.product,
            compatible=args.receiver_compatible,
            extra=args.extra,
        )
    print(json.dumps(decision, sort_keys=True))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ImportError, RuntimeError, ValueError, zlib.error) as error:
        raise SystemExit(f"No candidate authorized. {error}") from None

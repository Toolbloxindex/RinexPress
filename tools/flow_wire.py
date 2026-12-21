"""Bounded framing for the isolated loopback experiment, with no executable payloads."""

import hashlib
import struct
from dataclasses import dataclass

from flow_plan import MAX_BYTES, require, sha

HEADER = struct.Struct("!4sHHIII32s32s")
ACK = struct.Struct("!I32s")
MAGIC = b"RFR1"
STEP_MS = 20


class IntegrityError(ValueError):
    """The identities or bytes no longer agree."""


def same(ok, reason):
    if not ok:
        raise IntegrityError(reason)


@dataclass(frozen=True)
class Expected:
    number: int
    size: int
    digest: bytes

    @classmethod
    def from_row(cls, row):
        return cls(
            row["id"], row["published_bytes"], bytes.fromhex(row["source_sha256"])
        )

    def verify(self, blob):
        same(
            len(blob) == self.size and hashlib.sha256(blob).digest() == self.digest,
            "Source mismatch",
        )

    def acknowledgement(self):
        return ACK.pack(self.number, self.digest)

    def verify_ack(self, data):
        same(self.acknowledgement() == data, "Wrong acknowledgement")


@dataclass(frozen=True)
class Envelope:
    packed: bool
    length: int
    digest: bytes

    def verify(self, body):
        same(
            len(body) == self.length and self.digest == hashlib.sha256(body).digest(),
            "Packet identity",
        )


def header(index, identity, body, packed):
    return HEADER.pack(
        MAGIC,
        index,
        int(packed),
        identity.number,
        identity.size,
        len(body),
        identity.digest,
        hashlib.sha256(body).digest(),
    )


def parse(data, index, identity):
    same(len(data) == HEADER.size, "Header size")
    marker, sequence, kind, number, raw, n, original, digest = HEADER.unpack(data)
    same((marker, sequence, number) == (MAGIC, index, identity.number), "Frame order")
    same(
        (raw, original) == (identity.size, identity.digest), "Declared source mismatch"
    )
    same(
        kind in (0, 1) and 0 < n <= raw <= MAX_BYTES and bool(kind) == (n < raw),
        "Invalid frame size or format",
    )
    if not kind:
        same(original == digest, "Uncompressed digest")
    return Envelope(bool(kind), n, digest)


def make_frame(index, identity, body, packed):
    h = header(index, identity, body, packed)
    info = parse(h, index, identity)
    return h + body, {
        "packed": packed,
        "body_bytes": info.length,
        "body_sha256": info.digest.hex(),
        "header_sha256": sha(h),
        "ack_sha256": sha(identity.acknowledgement()),
        "paced_bytes": HEADER.size + info.length + ACK.size,
    }


def deadline_ns(size, mbps):
    require(type(size) is int and size > 0 and mbps in (1, 5, 20), "Wire schedule")
    return (8000 * size + mbps - 1) // mbps


def boundaries(size, mbps):
    """(payload end, ns since slot start), including ACK budget in the last slot."""
    require(size >= HEADER.size + 1, "Truncated packet")
    step = mbps * 1000 * STEP_MS // 8
    for end in range(step, size, step):
        yield end, deadline_ns(end, mbps)
    yield size, deadline_ns(size + ACK.size, mbps)

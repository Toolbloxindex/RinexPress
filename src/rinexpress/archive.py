"""RXP1. Exact source archives, explicit payload-only mode, verified gzip recipes."""

from __future__ import annotations

import ctypes as C
import functools
import os
import struct
import subprocess
import zlib
from dataclasses import dataclass

from . import core

# Stored bytes are a valid result when a gzip encoder cannot be reproduced.
STORED, CRX, GO_GZIP, ZLIB_GZIP, GO_GZIP27, CLASSIC_GZIP = 0, 1, 2, 3, 4, 5
PARALLEL_GZIP, KP20_GZIP = 6, 7
DICTIONARY_GZIP = 8
NAMES = {
    STORED: "stored",
    CRX: "compact-rinex",
    GO_GZIP: "gzip-go-1.26.12",
    ZLIB_GZIP: "gzip-zlib",
    GO_GZIP27: "gzip-go-1.27.5",
    CLASSIC_GZIP: "gzip-classic-32k",
    PARALLEL_GZIP: "gzip-parallel-1m",
    KP20_GZIP: "gzip-kp-1.20.4",
    DICTIONARY_GZIP: "gzip-128k",
}
MAGIC = b"RXP1"
HEAD = struct.Struct("<4sBBHQQ32s32s")
HELPER = core.FILE / ("_regzip.exe" if os.name == "nt" else "_regzip")
HELPER27 = core.FILE / ("_regzip27.exe" if os.name == "nt" else "_regzip27")
CLASSIC = core.FILE / ("_classic.dll" if os.name == "nt" else "_classic.so")
PARALLEL = core.FILE / ("_parallel.exe" if os.name == "nt" else "_parallel")
KP20 = core.FILE / ("_kp20.exe" if os.name == "nt" else "_kp20")
MAX_FILE = core.MAX
MAX_ARCHIVE = MAX_FILE + HEAD.size
GZIP_MAGIC = b"\x1f\x8b"


class ArchiveError(ValueError):
    """Truncated data, invalid parameters, unsupported format, or failed check."""


def _inflate(source: bytes) -> bytes:
    d = zlib.decompressobj(wbits=31)
    try:
        raw = d.decompress(source, MAX_FILE + 1)
    except zlib.error as e:
        raise ArchiveError("Invalid gzip member") from e
    if len(raw) > MAX_FILE:
        raise ArchiveError("Inflated payload exceeds limit")
    if not d.eof or d.unused_data or d.unconsumed_tail:
        raise ArchiveError("Expected one complete gzip member with no trailing bytes")
    return raw


def _header(source: bytes) -> bytes:
    """Preserve the exact gzip header as opaque data. Never use embedded names."""
    if len(source) < 18 or source[:3] != b"\x1f\x8b\x08" or source[3] & 0xE0:
        raise ArchiveError("Invalid gzip header")
    flags = source[3]
    n = 10
    if flags & 4:
        n += 2 + int.from_bytes(source[10:12], "little")
    for flag in (8, 16):
        if flags & flag:
            end = source.find(b"\0", n, min(65535, len(source) - 8))
            if end < 0:
                raise ArchiveError("Unterminated gzip header field")
            n = end + 1
    if flags & 2:
        n += 2
    if n > 65535 or n + 8 >= len(source):
        raise ArchiveError("Oversized or truncated header")
    return source[:n]


def _deflate(raw: bytes, level: int) -> bytes:
    z = zlib.compressobj(level, zlib.DEFLATED, -15)
    return z.compress(raw) + z.flush()


@functools.lru_cache(maxsize=1)
def _load_classic(path):
    try:
        lib = C.CDLL(str(path))
        fn = lib.rx_deflate
    except (OSError, AttributeError) as exc:
        raise ArchiveError(
            "Cannot load classic writer. Rebuild with tools/build_compat.py."
        ) from exc
    fn.argtypes = [C.c_char_p, C.c_uint, C.c_char_p, C.c_uint, C.c_int]
    fn.restype = C.c_uint
    return fn


def _classic(raw: bytes, level: int) -> bytes:
    if level != 6 or not CLASSIC.is_file():
        raise ArchiveError(
            "Classic writer missing. Run tools/build_compat.py or extract the verified CRX payload."
        )
    fn = _load_classic(CLASSIC)
    cap = len(raw) + (len(raw) >> 8) + 1024
    dst = C.create_string_buffer(cap)
    n = fn(raw, len(raw), dst, cap, level)
    if n == 0 or n > cap:
        raise ArchiveError("Classic DEFLATE failed")
    return dst[:n]


def _go_body(raw: bytes, level: int = 0) -> bytes:
    helper, flag = (HELPER27, "--gzip27") if level == 5 else (HELPER, "--gzip")
    if not helper.is_file():
        raise ArchiveError(
            f"Go gzip helper missing. Rebuild with {flag} or extract the verified CRX payload."
        )
    try:
        r = subprocess.run(
            [str(helper)] + ([str(level)] if level else []),
            input=raw,
            capture_output=True,
            timeout=240,
            check=True,
        )
    except (OSError, subprocess.SubprocessError) as e:
        raise ArchiveError("Pinned Go gzip helper failed") from e
    if not r.stdout.startswith(GZIP_MAGIC) or len(r.stdout) < 20:
        raise ArchiveError("Invalid output from gzip helper")
    return r.stdout[10:-8]


def _historical(raw: bytes, kind: int) -> bytes:
    if kind == PARALLEL_GZIP:
        program, name = PARALLEL, "pgzip"
    elif kind == KP20_GZIP:
        program, name = KP20, "gzip"
    else:
        raise ArchiveError("Invalid historical writer")
    if not program.is_file():
        raise ArchiveError(
            "Run tools/build_writers.py or request just the verified payload."
        )
    try:
        stream = subprocess.run(
            [str(program), name, "-1", "1048576"],
            input=raw,
            capture_output=True,
            check=True,
            timeout=240,
            env=dict(os.environ, GOMAXPROCS="1"),
        ).stdout
    except (OSError, subprocess.SubprocessError) as exc:
        raise ArchiveError("Pinned historical writer failed") from exc
    if len(stream) < 20 or not stream.startswith(b"\x1f\x8b\x08\x00"):
        raise ArchiveError("Invalid historical writer output")
    return stream[10:-8]


def _gzip(header: bytes, body: bytes, raw: bytes) -> bytes:
    return header + body + struct.pack("<II", zlib.crc32(raw), len(raw))


def _align128(writer) -> bytes:
    """Reconstruct any pending bits without direct access to deflatePending.

    The copied writer ends with an empty fixed DEFLATE block, consisting of
    two one bits followed by eight zeros in stream order (RFC 1951, §3.2).
    Accept only this zlib representation. Each empty non-final fixed block
    adds ten bits, so up to three will align any even residue.
    """
    tail = writer.copy().flush(zlib.Z_FINISH)
    bits = int.from_bytes(tail, "little")
    used = bits.bit_length() - 2
    if not (0 <= used <= 7 and bits >> used == 3 and len(tail) == (used + 17) // 8):
        raise ArchiveError("Unexpected DEFLATE alignment state")
    if used % 2:
        return writer.flush(zlib.Z_SYNC_FLUSH)
    value = bits & ((1 << used) - 1)
    while used % 8:
        value |= 2 << used
        used += 10
    return value.to_bytes(used // 8, "little")


def _deflate128(raw: bytes) -> bytes:
    """128 KiB slices with the preceding 32 KiB dictionary, level 6."""
    data = bytearray()
    step = 131072
    try:
        for start in range(0, max(1, len(raw)), step):
            options = {"zdict": raw[start - 32768 : start]} if start else {}
            writer = zlib.compressobj(
                6, zlib.DEFLATED, -15, 8, zlib.Z_DEFAULT_STRATEGY, **options
            )
            data.extend(writer.compress(raw[start : start + step]))
            if start + step < len(raw):
                data.extend(writer.flush(zlib.Z_BLOCK))
                data.extend(_align128(writer))
            else:
                data.extend(writer.flush(zlib.Z_FINISH))
    except (zlib.error, AttributeError) as err:
        raise ArchiveError("Local zlib cannot reproduce the 128 KiB writer") from err
    return bytes(data)


def _recipe(source: bytes, raw: bytes, header: bytes):
    """Select by structure and then prove equality on every byte before discarding anything."""
    body = source[len(header) : -8]
    if (
        body.endswith(b"\0\0\xff\xff")
        and HELPER.is_file()
        and _gzip(header, _go_body(raw), raw) == source
    ):
        return GO_GZIP, 0
    if (
        body.endswith(b"\0\0\xff\xff\x03\0")
        and PARALLEL.is_file()
        and _gzip(header, _historical(raw, PARALLEL_GZIP), raw) == source
    ):
        return PARALLEL_GZIP, 5
    # This timestamp occurs in more than one archive family. It is a cheap hint only.
    # A different stream with the same timestamp must pass the full byte test.
    if (
        header[4:8] == b"\x00\x09\x6e\x88"
        and HELPER27.is_file()
        and _gzip(header, _go_body(raw, 5), raw) == source
    ):
        return GO_GZIP27, 5
    levels = [9, 6, 1] if header[8] == 2 else [1, 6, 9] if header[8] == 4 else [6, 9, 1]
    # Avoid full passes for encoders with different first blocks.
    for level in levels:
        short = raw[:262144]
        trial = _deflate(short, level)
        if short != raw:
            if len(trial) >= 2048 and trial[:1024] != body[:1024]:
                continue
            trial = _deflate(raw, level)
        if _gzip(header, trial, raw) == source:
            return ZLIB_GZIP, level
    if (
        header[4:8] == bytes(4)
        and header[9] == 255
        and KP20.is_file()
        and _gzip(header, _historical(raw, KP20_GZIP), raw) == source
    ):
        return KP20_GZIP, 5
    if CLASSIC.is_file():
        short = raw[:262144]
        trial = _classic(short, 6)
        if short != raw:
            if len(trial) >= 2048 and trial[:1024] != body[:1024]:
                return STORED, 0
            trial = _classic(raw, 6)
        if _gzip(header, trial, raw) == source:
            return CLASSIC_GZIP, 6
    return STORED, 0


def _frame(
    kind: int, level: int, header: bytes, content: bytes, original: bytes
) -> bytes:
    body = header + content
    head = HEAD.pack(
        MAGIC,
        kind,
        level,
        len(header),
        len(original),
        len(content),
        core.digest(original),
        b"",
    )[:-32]
    return head + core.digest(head + body) + body


def encode(
    source: bytes, *, payload_only=False, mode=core.MODEL, stats=None, gzip128=False
) -> bytes:
    """Encode original bytes. Opting into gzip128 can require a newer receiver."""
    if not isinstance(source, bytes):
        raise TypeError("Input must be bytes")
    if not isinstance(gzip128, bool):
        raise TypeError("gzip128 must be a boolean")
    if gzip128 and payload_only:
        raise ArchiveError("The 128 KiB writer requires an exact original archive")
    if len(source) > MAX_FILE:
        raise ArchiveError("Source exceeds the in-memory file limit")
    original = raw = source
    kind, level, header = CRX, 0, b""
    if source.startswith(GZIP_MAGIC):
        try:
            raw = _inflate(source)
            if payload_only:
                original = raw
            else:
                header = _header(source)
                kind, level = _recipe(source, raw, header)
                if (
                    kind == STORED
                    and gzip128
                    and len(raw) > 131072
                    and _gzip(header, _deflate128(raw), raw) == source
                ):
                    kind, level = DICTIONARY_GZIP, 6
        except ArchiveError:
            if payload_only:
                raise
            kind = STORED
    if kind != STORED:
        candidate = core.pack(raw, mode=mode, stats=stats)
        if len(candidate) + len(header) < len(original):
            return _frame(kind, level, header, candidate, original)
    return _frame(STORED, 0, b"", original, original)


@dataclass(frozen=True)
class Record:
    kind: int
    level: int
    header: bytes
    size: int
    digest: bytes
    content: bytes


def _parse(blob: bytes) -> Record:
    if not isinstance(blob, bytes) or len(blob) < HEAD.size or len(blob) > MAX_ARCHIVE:
        raise ArchiveError("Truncated or oversized RXP file")
    magic, kind, level, n, size, m, sha, check = HEAD.unpack_from(blob)
    if magic != MAGIC or kind not in NAMES:
        raise ArchiveError("Unknown format or recipe")
    if size > MAX_FILE or n + m > size or len(blob) != HEAD.size + n + m:
        raise ArchiveError("Inconsistent lengths")
    if (kind == STORED and m != size) or ((kind in (STORED, CRX)) != (n == 0)):
        raise ArchiveError("Wrong header for recipe")
    levels = {
        ZLIB_GZIP: (1, 6, 9),
        GO_GZIP27: (5,),
        CLASSIC_GZIP: (6,),
        PARALLEL_GZIP: (5,),
        KP20_GZIP: (5,),
        DICTIONARY_GZIP: (6,),
    }.get(kind, (0,))
    if level not in levels:
        raise ArchiveError("Unsupported compression level")
    if core.digest(blob[: HEAD.size - 32] + blob[HEAD.size :]) != check:
        raise ArchiveError("Container checksum mismatch")
    header = blob[HEAD.size : HEAD.size + n]
    if n and _header(header + bytes(10)) != header:
        raise ArchiveError("Inconsistent gzip header")
    return Record(kind, level, header, size, sha, blob[HEAD.size + n :])


def inspect(blob: bytes) -> dict:
    """Check container bytes without decoding. The content digest is checked by decode()."""
    r = _parse(blob)
    return {
        "format": MAGIC.decode("ascii"),
        "recipe": NAMES[r.kind],
        "gzip_level": r.level or None,
        "original_bytes": r.size,
        "archive_bytes": len(blob),
        "saving_fraction": 1 - len(blob) / r.size if r.size else None,
        "original_sha256": r.digest.hex(),
        "container_check": True,
    }


def decode(blob: bytes, *, payload_only=False) -> bytes:
    """Restore bytes, or explicitly extract just the inner CRX for analysis."""
    r = _parse(blob)
    if r.kind == STORED:
        result = r.content
    else:
        try:
            raw = core.unpack(r.content)
        except (ValueError, core.zs.ZstdError) as e:
            raise ArchiveError("Invalid CRX stream") from e
        if r.kind == CRX:
            result = raw
        elif payload_only:
            return raw
        else:
            if r.kind == ZLIB_GZIP:
                body = _deflate(raw, r.level)
            elif r.kind == CLASSIC_GZIP:
                body = _classic(raw, r.level)
            elif r.kind == DICTIONARY_GZIP:
                body = _deflate128(raw)
            elif r.kind in (PARALLEL_GZIP, KP20_GZIP):
                body = _historical(raw, r.kind)
            else:
                body = _go_body(raw, r.level)
            result = _gzip(r.header, body, raw)
    if len(result) != r.size or core.digest(result) != r.digest:
        raise ArchiveError(
            "Restored bytes do not match the recorded source. Check the codec versions."
        )
    if payload_only and r.kind == STORED and result.startswith(GZIP_MAGIC):
        return _inflate(result)
    return result

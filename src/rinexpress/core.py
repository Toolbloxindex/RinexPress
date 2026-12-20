"""Byte-preserving Compact RINEX transform and Zstandard framing."""

import ctypes as C
import functools
import hashlib
import os
import struct
from pathlib import Path

try:
    import zstandard as zs

    _stdlib = False
except ImportError:
    from compression import zstd as zs

    _stdlib = True

MODEL = 127
NATIVE_VERSION = 3


def compress_layout(data, level):
    if _stdlib:
        return zs.compress(
            data,
            options={
                zs.CompressionParameter.compression_level: level,
                zs.CompressionParameter.checksum_flag: 1,
            },
        )
    return zs.ZstdCompressor(level=level, write_checksum=True).compress(data)


def decompress_layout(frame, n):
    if _stdlib:
        if zs.get_frame_info(frame).decompressed_size != n or zs.get_frame_size(
            frame
        ) != len(frame):
            raise ValueError("Wrong layout size or extra frame")
        decoder = zs.ZstdDecompressor()
        value = decoder.decompress(frame, max_length=n + 1)
        if not decoder.eof or decoder.unused_data or len(value) != n:
            raise ValueError("Invalid layout stream")
        return value
    if zs.frame_content_size(frame) != n:
        raise ValueError("Wrong layout size")
    return zs.ZstdDecompressor().decompress(
        frame, max_output_size=n, allow_extra_data=False
    )


FILE = Path(__file__).resolve().parent
FMT = struct.Struct("<4sBIIII32s16s")
MAX = 256 * 1024 * 1024


@functools.cache
def library():
    lib = C.CDLL(
        str((FILE / ("_native.dll" if os.name == "nt" else "_native.so")).resolve())
    )
    lib.codec_version.argtypes = []
    lib.codec_version.restype = C.c_int
    if lib.codec_version() != NATIVE_VERSION:
        raise RuntimeError("Rebuild native library")
    v = C.c_void_p
    n = C.c_size_t
    lib.workspace_size.restype = n
    lib.workspace_size.argtypes = []
    lib.transform.argtypes = [C.c_int, C.c_int, v, v, n, v, n, v, n, v, n, v]
    lib.transform.restype = C.c_int
    return lib


def digest(b):
    return hashlib.sha256(b).digest()


def encode_raw(raw, mode):
    n = len(raw)
    if n > MAX:
        raise ValueError("Input too large for this block format.")
    lib = library()
    work = C.create_string_buffer(lib.workspace_size())
    meta = C.create_string_buffer(n + 1)
    sym = C.create_string_buffer(n + 32)
    tail = C.create_string_buffer(2 * n + 32)
    stats = (C.c_size_t * 47)()
    rc = lib.transform(
        0, mode, work, raw, n, meta, n, sym, len(sym), tail, len(tail), stats
    )
    if rc:
        raise ValueError(
            "Unsupported byte stream or transform failed, status " + str(rc)
        )
    a, b, c, lines = stats[:4]
    return meta[:a], sym[:b], tail[:c], lines, list(stats)


def pack(raw, mode=MODEL, level=7, stats=None):
    if not isinstance(raw, bytes):
        raise TypeError("Expected bytes")
    if len(raw) > MAX:
        raise ValueError("File exceeds the block size limit")
    if mode == 255 or any(bytes([i]) in raw for i in range(4)):
        a, b, c = raw, b"", b""
        mode = 255
        profile = [0] * 47
    else:
        a, b, c, _, profile = encode_raw(raw, mode)
    frame = compress_layout(a, level)
    if stats is not None:
        stats.update(layout=len(frame), symbols=len(b), suffix=len(c), profile=profile)
    body = frame + b + c
    head = FMT.pack(b"ARC1", mode, len(raw), len(a), len(b), len(c), digest(raw), b"")[
        :-16
    ]
    return head + digest(head + body)[:16] + body


def unpack(packed):
    if not isinstance(packed, bytes) or len(packed) < FMT.size:
        raise ValueError("Truncated header")
    magic, mode, n, a, b, c, h, f = FMT.unpack_from(packed)
    if magic != b"ARC1" or (mode > 129 and mode != 255):
        raise ValueError("Unknown codec")
    if n > MAX or a > n or b > n + 32 or c > 2 * n + 32:
        raise ValueError("Invalid dimensions")
    z = packed[FMT.size :]
    if b + c >= len(z) or digest(packed[: FMT.size - 16] + z)[:16] != f:
        raise ValueError("Damaged archive")
    split = len(z) - b - c
    frame = z[:split]
    x = decompress_layout(frame, a)
    if len(x) != a:
        raise ValueError("Corrupt stream")
    if mode == 255:
        if b or c or a != n:
            raise ValueError("Bad literal stream")
        result = x
    else:
        lib = library()
        work = C.create_string_buffer(lib.workspace_size())
        raw = C.create_string_buffer(n + 1)
        stats = (C.c_size_t * 47)()
        rc = lib.transform(
            1,
            mode,
            work,
            x,
            a,
            raw,
            n,
            z[split : split + b],
            b,
            z[split + b :],
            c,
            stats,
        )
        if rc or stats[0] != n:
            raise ValueError("Damaged stream or internal error " + str(rc))
        result = raw[:n]
    if digest(result) != h:
        raise ValueError("Reconstruction differs from encoded payload")
    return result

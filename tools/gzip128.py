"""Reproduce a 128 KiB dictionary DEFLATE layout with standard Python zlib.

This is an experimental encoder for already trusted raw bytes. An exact match
to the original must still be verified before storing anything by recipe.
"""

import struct
import zlib

CHUNK = 131072
HISTORY = 32768


def alignment_bits(final):
    """Infer pending data bits after Z_BLOCK using a finished duplicate.

    No more input means that this zlib emits a terminal empty fixed block.
    Its three header bits in stream order are 1,1,0 followed by the seven
    zero bits of the end-of-block code. The position of its highest set bit
    therefore tells us how many earlier bits this byte stream still holds.
    See RFC 1951 sections 3.2.3 and 3.2.6. Reject any other representation.
    """
    bits = int.from_bytes(final, "little")
    used = bits.bit_length() - 2
    if not (0 <= used <= 7 and bits >> used == 3 and len(final) == (used + 17) // 8):
        raise ValueError("Unexpected empty DEFLATE block")
    return bits & ((1 << used) - 1), used


def end_chunk(writer):
    pending, count = alignment_bits(writer.copy().flush(zlib.Z_FINISH))
    if count % 2:
        return writer.flush(zlib.Z_SYNC_FLUSH)
    # Each nonterminal empty fixed block adds ten bits and advances the
    # position modulo eight by two. At most three blocks are necessary.
    while count % 8:
        pending |= 2 << count
        count += 10
    return pending.to_bytes(count // 8, "little")


def body(payload, *, aligned=True):
    out = bytearray()
    for pos in range(0, max(1, len(payload)), CHUNK):
        options = {"zdict": payload[pos - HISTORY : pos]} if pos else {}
        writer = zlib.compressobj(
            6, zlib.DEFLATED, -15, 8, zlib.Z_DEFAULT_STRATEGY, **options
        )
        out.extend(writer.compress(payload[pos : pos + CHUNK]))
        if pos + CHUNK >= len(payload):
            out.extend(writer.flush(zlib.Z_FINISH))
        elif aligned:
            out.extend(writer.flush(zlib.Z_BLOCK))
            out.extend(end_chunk(writer))
        else:
            out.extend(writer.flush(zlib.Z_SYNC_FLUSH))
    return bytes(out)


def compose(header, payload, *, aligned=True):
    if len(header) != 10 or header[:4] != b"\x1f\x8b\x08\x00":
        raise ValueError("Expected the selected ten-byte gzip header")
    footer = struct.pack("<II", zlib.crc32(payload), len(payload))
    return header + body(payload, aligned=aligned) + footer

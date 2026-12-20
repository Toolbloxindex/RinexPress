"""Single-record sender, independent verifier and recipient measurements."""

import gzip
import subprocess
import tempfile
import time
from pathlib import Path

from compare import archive, check, codec, cpu, generic, runbin, specialist, timed
from fetch import sha
from normalize import expand

RIVALS = ("xz6", "zstd19")


def encode_and_receive(src, raw, d, tag, recipient):
    """Charge separate sender verification and recipient decode operations."""
    out = d / (tag + ".bin")
    restored = d / (tag + ".copy")
    if tag in RIVALS:
        enc, dec = generic(tag)

        def verify(blob):
            return dec(blob, len(raw))

        decode = verify
    else:

        def enc(data):
            return archive.encode(data, mode=129)

        verify = archive.decode
        decode = recipient.decode
    _, et = timed(lambda: codec(src, out, enc))
    _, vt = timed(
        lambda: check(
            verify(out.read_bytes()) == src.read_bytes(), "Sender verification failed"
        )
    )
    _, dt = timed(lambda: codec(out, restored, decode))
    check(restored.read_bytes() == raw, "Receiver verification failed")
    blob = out.read_bytes()
    result = {
        "size": len(blob),
        "sha256": sha(blob),
        "encode": et,
        "verify": vt,
        "decode": dt,
        "verified": True,
    }
    if tag not in RIVALS:
        result["recipe"] = recipient.inspect(blob)["recipe"]
    return result


def reference(data, src, d, bins, result):
    attempts = []
    result["reference_attempts"] = attempts
    converted = None
    for loader, form in (
        ("standard", "original"),
        ("standard", "converted"),
        ("corrected", "original"),
        ("corrected", "converted"),
    ):
        if form == "converted" and converted is None:
            if "conversion_issue" in result:
                continue
            try:
                (view, desc), record = timed(lambda: expand(data, bins / "crx2rnx"))
                converted = d / "view.rnx"
                converted.write_bytes(view)
                result["conversion"] = desc
                result["conversion_time"] = record
                del view
            except (ValueError, TimeoutError, subprocess.TimeoutExpired) as e:
                result["conversion_issue"] = type(e).__name__
                continue
        file = src if form == "original" else converted
        target = d / (loader + "-" + form)
        target.mkdir()
        folder = bins / loader
        score, stream = specialist(folder, target, file, "default")
        if stream is None:
            attempts.append({"loader": loader, "source": form, "record": score})
            continue
        return stack_control(d, file, folder, form, loader, result, score, stream)
    result["reference_input"] = "unavailable"
    result["corrected_reference"] = False
    result["methods"]["srnx_zstd19"] = {"verified": False}


def stack_control(d, file, folder, form, loader, result, score, stream):
    raw = stream.read_bytes()
    z = d / "specialist.zst"
    restored = d / "unpacked.srnx"
    unpacked = d / "sender_check.rnx"
    compress, decompress = generic("zstd19")
    _, et = timed(lambda: codec(stream, z, compress))

    def verify():
        recovered = decompress(z.read_bytes(), len(raw))
        check(recovered == stream.read_bytes(), "Stack verification failed")
        restored.write_bytes(recovered)
        tests = [
            runbin(folder, "rnxcmp", file, restored),
            runbin(folder, "srnx2rnx", restored, unpacked),
            runbin(folder, "rnxcmp", file, unpacked),
        ]
        check(all(v["status"] == 0 for v in tests), "Specialist verification failed")
        return tests

    repeat, vt = timed(verify)
    _, dt = timed(lambda: codec(z, restored, lambda b: decompress(b, len(raw))))
    check(restored.read_bytes() == raw, "Stack decode failed")
    result["reference_input"] = form
    result["corrected_reference"] = loader == "corrected"
    result["methods"]["srnx"] = score
    # Both recipient layers are measured using this identical SRNX byte stream.
    result["methods"]["srnx_zstd19"] = {
        "size": z.stat().st_size,
        "verified": True,
        "sha256": sha(z.read_bytes()),
        "sender_checks": repeat,
        "encode": et,
        "verify": vt,
        "decode": dt,
    }


def evaluate(row, source, bins, recipient):
    published = source.read_bytes()
    check(sha(published) == row["source_sha256"], "Source mismatch")
    result = {
        "id": row["id"],
        "site": row["site"],
        "source_sha256": sha(published),
        "crx_sha256": row["crx_sha256"],
        "published_bytes": len(published),
        "methods": {},
    }
    scores = result["methods"]
    with tempfile.TemporaryDirectory(prefix="backfill-") as workdir:
        d = Path(workdir)
        src, zfile = d / "input.crx", d / "original.gz"
        zfile.write_bytes(published)
        _, result["gunzip"] = timed(lambda: codec(zfile, src, gzip.decompress))
        raw = src.read_bytes()
        check(sha(raw) == row["crx_sha256"], "CRX mismatch")
        result["crx_bytes"] = len(raw)

        def proposed():
            forms = [("text", src, raw), ("delivery", zfile, published)]
            if row["id"] % 2:
                forms.reverse()
            for tag, path, data in forms:
                scores[tag] = encode_and_receive(path, data, d, tag, recipient)

            def extract():
                body = recipient.decode(
                    (d / "delivery.bin").read_bytes(), payload_only=True
                )
                (d / "extracted").write_bytes(body)

            _, scores["delivery"]["extract"] = timed(extract)
            check((d / "extracted").read_bytes() == raw, "CRX extraction mismatch")
            scores["delivery"]["payload_verified"] = True

        def alternatives():
            for tag in RIVALS:
                scores[tag] = encode_and_receive(src, raw, d, tag, recipient)

        def observations():
            t, c = time.monotonic(), cpu()
            try:
                reference(raw, src, d, bins, result)
            except (
                OSError,
                ValueError,
                RuntimeError,
                TimeoutError,
                subprocess.TimeoutExpired,
            ) as e:
                result["reference_input"] = "unavailable"
                result["corrected_reference"] = False
                scores["srnx_zstd19"] = {
                    "verified": False,
                    "error": type(e).__name__,
                    "cpu_s": cpu() - c,
                    "wall_s": time.monotonic() - t,
                }

        blocks = (proposed, alternatives, observations)
        start = row["id"] % 3
        for block in blocks[start:] + blocks[:start]:
            block()
    return result

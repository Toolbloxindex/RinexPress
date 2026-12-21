"""Run one sequential comparison and retain every specialist failure."""

import ctypes as ct
import gzip
import lzma
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from compare import (
    archive,
    brotli,
    brotli_lib,
    check,
    cpu,
    generic,
    measure,
    sha,
    specialist,
    timed,
)
from normalize import expand
from rival_build import VENDOR
from rival_spec import BASE, DIRECT, EXTRA, PPMD, STACKS, complete

FAILURES = (
    TimeoutError,
    subprocess.TimeoutExpired,
    ValueError,
    RuntimeError,
    MemoryError,
    OSError,
)


def ppmd():
    if str(VENDOR) not in sys.path:
        sys.path.insert(0, str(VENDOR))
    import pyppmd

    check(
        pyppmd.__version__ == "1.3.3" and Path(pyppmd.__file__).is_relative_to(VENDOR),
        "Unpinned PPMd",
    )
    return pyppmd


def high_brotli(b):
    enc, _ = brotli_lib()
    size = ct.c_size_t(enc.BrotliEncoderMaxCompressedSize(len(b)))
    dst = ct.create_string_buffer(size.value)
    ok = enc.BrotliEncoderCompress(11, 22, 0, len(b), b, ct.byref(size), dst)
    check(ok == 1, "Brotli error")
    return dst[: size.value]


def codecs(method):
    if method == PPMD:
        pkg = ppmd()
        opts = {"max_order": 8, "mem_size": 64 << 20, "variant": "I"}
        return lambda b: pkg.compress(b, **opts), lambda b, n: pkg.decompress(b, **opts)
    if method == "xz9e":
        return lambda b: lzma.compress(
            b, preset=9 | lzma.PRESET_EXTREME
        ), lambda b, n: lzma.decompress(b)
    if method == "brotli11":
        return high_brotli, brotli
    return generic(method)


def failure(e, start, used):
    return {
        "verified": False,
        "error": type(e).__name__,
        "failed_cpu_s": cpu() - used,
        "failed_wall_s": time.monotonic() - start,
    }


def control(path, data, d, tag):
    t, c = time.monotonic(), cpu()
    try:
        return measure(path, data, d, *codecs(tag))
    except FAILURES as e:
        return failure(e, t, c)


def candidate(path, data, raw, d, mode, delivery):
    score = measure(
        path,
        data,
        d,
        lambda b: archive.encode(b, mode=mode),
        lambda b, n: archive.decode(b),
    )
    coded = (d / "coded").read_bytes()
    score["sha256"] = sha(coded)
    score["recipe"] = archive.inspect(coded)["recipe"]
    if delivery:

        def extract():
            body = archive.decode((d / "coded").read_bytes(), payload_only=True)
            (d / "copy").write_bytes(body)

        _, score["extract"] = timed(extract)
        check((d / "copy").read_bytes() == raw, "Candidate text extraction mismatch")
        score["payload_verified"] = True
    return score


def run_specialist(folder, d, file, variant):
    begin, used = time.monotonic(), cpu()
    try:
        return specialist(folder, d, file, variant)
    except FAILURES as e:
        return failure(e, begin, used), None


def references(result, raw, src, d, bins, extras):
    attempts = []
    result["reference_attempts"] = attempts
    result["reference_input"] = "original"
    result["corrected_reference"] = False
    converted = None
    for loader, form in (
        ("standard", "original"),
        ("standard", "converted"),
        ("corrected", "original"),
        ("corrected", "converted"),
    ):
        if form == "converted" and converted is None:
            if "conversion_failure" in result:
                continue
            t, c = time.monotonic(), cpu()
            try:
                (data, desc), record = timed(lambda: expand(raw, bins / "crx2rnx"))
                converted = d / "view.rnx"
                converted.write_bytes(data)
                result["conversion"] = desc
                result["conversion_time"] = record
                del data
            except FAILURES as e:
                result["conversion_failure"] = failure(e, t, c)
                continue
        file = src if form == "original" else converted
        target = d / (loader + "-" + form)
        target.mkdir()
        scores = {}
        paths = {}
        folder = bins / loader
        for tag in DIRECT[:2]:
            scores[tag], paths[tag] = run_specialist(
                folder, target, file, "default" if tag == "srnx" else "scan"
            )
        if None in paths.values():
            attempts.append({"loader": loader, "input": form, "methods": scores})
            continue
        # The modified scan uses the identical successful input, loader,
        # decoder and comparator. Its output lives in a separate directory.
        result.update(reference_input=form, corrected_reference=loader == "corrected")
        other = target / "all"
        other.mkdir()
        scores["all"], paths["all"] = run_specialist(
            folder / "all", other, file, "scan"
        )
        result["methods"].update(scores)
        for tag, path in paths.items():
            if path is None:
                continue
            body = path.read_bytes()
            scores[tag]["sha256"] = sha(body)
            for name in (*STACKS, *extras):
                result["methods"][tag + "_" + name] = control(path, body, d, name)
        return


def evaluate(row, source, bins, *, deep=False, legacy=None):
    original = source.read_bytes()
    raw = gzip.decompress(original)
    check(
        sha(original) == row["source_sha256"] and sha(raw) == row["crx_sha256"],
        "Source mismatch",
    )
    result = {
        "id": row["id"],
        "site": row["site"],
        "published_bytes": len(original),
        "crx_bytes": len(raw),
        "input_sha256": sha(original),
        "crx_sha256": sha(raw),
        "methods": {},
        "deep": deep,
    }
    scores = result["methods"]
    extras = (PPMD, *EXTRA) if deep else (PPMD,)
    with tempfile.TemporaryDirectory(prefix="rival-work-") as workdir:
        d = Path(workdir)
        src, z = d / "raw.crx", d / "download.gz"
        src.write_bytes(raw)
        z.write_bytes(original)

        def native():
            pairs = [
                ("rxp", 129, False),
                ("arc", 130, False),
                ("delivery", 129, True),
                ("arc_delivery", 130, True),
            ]
            if legacy:
                pairs.remove(("delivery", 129, True))
            if row["id"] % 2:
                pairs.reverse()
            for tag, mode, delivery in pairs:
                scores[tag] = candidate(
                    z if delivery else src,
                    original if delivery else raw,
                    raw,
                    d,
                    mode,
                    delivery,
                )
            if legacy:
                before = legacy.encode(raw, mode=129)
                check(
                    sha(before) == scores["rxp"]["sha256"]
                    and legacy.decode(before) == raw,
                    "Legacy mode changed",
                )
                result["legacy_sha256"] = sha(before)

        def reference():
            references(result, raw, src, d, bins, extras)

        def plain():
            for tag in (*BASE, *extras):
                scores[tag] = control(src, raw, d, tag)

        stages = (native, reference, plain)
        start = row["id"] % 3
        for stage in stages[start:] + stages[:start]:
            stage()
    result["paired"] = complete(result, "deep" if deep else "ppmd")
    return result

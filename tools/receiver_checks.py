"""Artificial controls for trusted subset selection and missing writers."""

import importlib
import importlib.util
import json
import sys
import tempfile
import time
from pathlib import Path

from fixture import synthetic
from native_copy import obj
from native_link import ENGINE, ROOT, elapsed_cpu
from native_pacing import require, sha, store
from receiver_choice import ALL, BIT, catalog, inspect_packet, install_trusted

CHECKS = ROOT / "build/receiver-tests.json"


def codec(folder, mask):
    name = "checked_library_" + str(mask)
    require(name not in sys.modules, "Reused alias")
    location = folder / "rinexpress"
    spec = importlib.util.spec_from_file_location(
        name, location / "__init__.py", submodule_search_locations=[str(location)]
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    reader = importlib.import_module(name + ".archive")
    require(
        Path(reader.__file__).resolve().is_relative_to(folder)
        and reader.core.MODEL == 129
        and reader.core._stdlib,
        "Expected local trusted receiver",
    )
    return reader


def examples(archive, raw):
    head = bytes.fromhex("1f8b0800000000000003")
    content = archive.core.pack(raw, mode=129)
    for k, level, value in (
        (archive.CLASSIC_GZIP, 6, archive._classic(raw, 6)),
        (archive.GO_GZIP, 0, archive._go_body(raw)),
        (archive.GO_GZIP27, 5, archive._go_body(raw, 5)),
        (archive.PARALLEL_GZIP, 5, archive._historical(raw, archive.PARALLEL_GZIP)),
        (archive.KP20_GZIP, 5, archive._historical(raw, archive.KP20_GZIP)),
        (archive.ZLIB_GZIP, 6, archive._deflate(raw, 6)),
    ):
        source = archive._gzip(head, value, raw)
        blob = archive._frame(k, level, head, content, source)
        require(len(blob) < len(source), "Synthetic data too small")
        require(archive.decode(blob) == source, "Synthetic writer failed")
        yield archive.NAMES[k], source, blob


def packet(directory, name, source, blob):
    directory.mkdir()
    r = {
        "name": "sample.crx.gz",
        "kind": "rxp",
        "bytes": len(source),
        "sha256": sha(source),
        "stored": len(blob),
        "objectSHA256": sha(blob),
        "recipe": name,
    }
    text = json.dumps({"format": "RinexPress-copy-1", "records": [r]}).encode()
    digest = sha(text)
    (directory / "index.json").write_bytes(text)
    (directory / "index.sha256").write_bytes((digest + "\n").encode())
    target = directory / obj(0, "rxp")
    target.write_bytes(blob)
    return digest, target


def refused(location, digest, reader, problem):
    try:
        inspect_packet(location, digest, reader)
    except ValueError as e:
        require(str(e) == problem, "Wrong rejection")
        return problem
    raise AssertionError("Corruption accepted")


def test():
    start, cpu = time.perf_counter(), elapsed_cpu()
    inventory = catalog()
    cases, failures = {}, []
    raw = synthetic(epochs=240, satellites=4)
    with tempfile.TemporaryDirectory(prefix="receiver-controls-") as tmp:
        base = Path(tmp)
        local = {}
        for mask in [ALL, 0, *BIT.values()]:
            path = install_trusted(base / str(mask), mask, inventory)
            local[mask] = codec(path, mask)
        for label, src, blob in examples(local[ALL], raw):
            where = base / label
            pin, target = packet(where, label, src, blob)
            mask, actual = inspect_packet(where, pin, local[ALL])
            require(mask == BIT.get(label, 0) and actual == [label], "Wrong subset")
            reader = local[mask]
            require(reader.decode(blob) == src, "Incorrect subset decoding")
            require(local[0].decode(blob, payload_only=True) == raw, "Plain CRX")
            missing = False
            if mask:
                try:
                    local[0].decode(blob)
                except local[0].ArchiveError:
                    missing = True
                require(missing, "Missing writer accepted")
            cases[label] = {
                "mask": mask,
                "source_sha256": sha(src),
                "archive_sha256": sha(blob),
                "full": True,
                "subset": True,
                "crx_without_helpers": True,
                "missing_helper_rejected": missing,
            }
            if label == "gzip-zlib":
                extra = where / "unexpected"
                extra.write_bytes(b"unexpected member")
                failures.append(refused(where, pin, reader, "Unexpected object"))
            else:
                target.write_bytes(blob[:-1] + bytes([blob[-1] ^ 1]))
                failures.append(refused(where, pin, reader, "Object hash"))
        bad = base / "invalid"
        fake, _ = packet(bad, "unknown-writer", src, blob)
        failures.append(refused(bad, fake, local[ALL], "Object recipe"))
    output = {
        "trusted_zip": ENGINE,
        "artificial_crx_sha256": sha(raw),
        "cases": cases,
        "tests": failures,
        "cpu_s": elapsed_cpu() - cpu,
        "wall_s": time.perf_counter() - start,
    }
    store(CHECKS, output)
    print(
        "Verified 32 variants, six recipes, and all missing-helper and packet controls."
    )

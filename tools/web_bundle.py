"""Bundle the offline web application and all runtime notices. No external URLs are fetched."""

import argparse
import base64
import gzip
import hashlib
import html
import json
from pathlib import Path

from web_deps import OUT, ROOT, ZLIB, ZSTD

APP = ROOT / "web"


def b64(b):
    return base64.b64encode(b).decode("ascii")


def asset(name):
    return b64(gzip.compress((OUT / name).read_bytes(), compresslevel=9, mtime=0))


def read(p):
    return p.read_text(encoding="utf-8").replace("\r\n", "\n")


def notice():
    items = []
    for label, p in [
        ("Go 1.26.12 and Go 1.27.5", OUT / "COPYING-go.txt"),
        ("klauspost/compress 1.17.11", OUT / "COPYING-compress@v1.17.11.txt"),
        ("klauspost/compress 1.20.4", OUT / "COPYING-compress@v1.20.4.txt"),
        ("klauspost/pgzip 1.2.6", OUT / "COPYING-pgzip@v1.2.6.txt"),
        ("Zstandard 1.5.7", OUT / ZSTD / "LICENSE"),
        (
            "zlib 1.3.2 modified by RinexPress for the optional classic 32K-token writer",
            OUT / ZLIB / "LICENSE",
        ),
    ]:
        items.append(label + "\n" + read(p).strip())
    items.append(read(ROOT / "docs" / "wasi-notices.txt").strip())
    return "\n\n".join(items)


def safe_json(obj):
    return json.dumps(
        obj, ensure_ascii=True, separators=(",", ":"), allow_nan=False
    ).replace("<", "\\u003c")


def worker():
    pieces = [
        OUT / "wasm_exec.js",
        APP / "runtime.js",
        APP / "archive.js",
        APP / "worker.js",
    ]
    js = "\n;\n".join(read(p) for p in pieces)
    return (
        js.replace("@@ENGINE@@", asset("engine.wasm"))
        .replace("@@DEFLATE@@", asset("deflate.wasm"))
        .replace("@@DEFLATE27@@", asset("deflate27.wasm"))
        .replace("@@PARALLEL@@", asset("parallel.wasm"))
        .replace("@@KP20@@", asset("kp20.wasm"))
    )


def render(study=None):
    info = json.loads(study.read_bytes()) if study else None
    page = read(APP / "index.html")
    for marker, val in [
        ("STYLE", read(APP / "style.css") + "\n" + read(APP / "relay.css")),
        ("ICONS", read(APP / "icons.svg")),
        ("NOTICES", html.escape(notice())),
        ("WORKER", worker()),
        ("EXAMPLE", b64((OUT / "sample-6.gz").read_bytes())),
        ("DICTIONARY", b64((OUT / "dictionary.gz").read_bytes())),
        ("STUDY", safe_json(info)),
        ("APP", read(APP / "app.js")),
        ("REPORT", read(APP / "study.js")),
        ("DELIVERY", read(APP / "relay.js") + "\n" + read(APP / "relay_view.js")),
    ]:
        token = "@@" + marker + "@@"
        if page.count(token) != 1:
            raise ValueError(f"{marker} marker missing or repeated")
        if "</script" in val.lower():
            raise ValueError("Unexpected script end")
        page = page.replace(token, val)
    # Report the actual UTF-8 transfer cost. Placeholder width stays fixed.
    if page.count("SIZE_IN_BYTES") != 1:
        raise ValueError("Missing or repeated length marker")
    size = len(page.encode("utf-8"))
    measured = format(size, ",").rjust(len("SIZE_IN_BYTES"))
    page = page.replace("SIZE_IN_BYTES", measured)
    if len(page.encode("utf-8")) != size:
        raise ValueError("Failed to include length")
    if "@@" in page:
        raise ValueError("Unresolved asset")
    return page


def bundle(out, study=None):
    out.parent.mkdir(exist_ok=True, parents=True)
    data = render(study).encode("utf-8")
    out.write_bytes(data)
    print(out.name, len(data), hashlib.sha256(data).hexdigest())


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT / "RinexPress.html")
    p.add_argument("--study", type=Path)
    a = p.parse_args()
    bundle(a.out, a.study)

"""Loopback-only UI test with artificial fixture, no real file input or download.
Only the supplied test routes are served. No disk directory, external URLs, or user inputs.
"""

import argparse
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from web_bundle import OUT, b64, render


def demo(study=None):
    original = render(study)
    # Restrict QA to generated fixtures. Disable file chooser, drag-and-drop
    # and downloads entirely. Production artifact does not contain this harness.
    src = original.replace('type="file"', 'type="button" disabled')
    marker = '<div class="sr" id="announce"'
    tools = '<div style="padding:10px 0;display:flex;flex-wrap:wrap;gap:12px;font-size:13px;color:#59736a"><b>QA only</b><button id="recover">Restore fixture</button><button id="damage">Check damaged fixture</button><button id="rawInput">Raw fixture</button></div>'
    script = r"""<script>
    $("drop").ondrop=e=>e.preventDefault();
    $("drop").onclick=()=>{};
    $("choose").onchange=()=>{};
    $("save").onclick=$("receipt").onclick=$("exampleFile").onclick=()=>{};
    $("evExport").onclick=$("evFileExport").onclick=$("dlExport").onclick=()=>{};
    const rxp=Uint8Array.from(atob("RXP_B64"),c=>c.charCodeAt(0));
    const raw=Uint8Array.from(atob("CRX_B64"),c=>c.charCodeAt(0));
    async function fixture(arr,n){await selectFile(new File([arr],n));await start();}
    $("recover").onclick=()=>fixture(rxp,"example.crx.gz.rxp");
    $("damage").onclick=()=>{let b=rxp.slice();b[200]^=16;fixture(b,"damaged.rxp");};
    $("rawInput").onclick=()=>fixture(raw,"example.crx");
    </script>"""
    script = script.replace(
        "RXP_B64", b64((OUT / "sample-6.rxp").read_bytes())
    ).replace("CRX_B64", b64((OUT / "sample.crx").read_bytes()))
    return (
        src.replace(marker, tools + marker)
        .replace("</body>", script + "</body>")
        .encode("utf-8")
    )


def main(port, study):
    data = demo(study)

    class Preview(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.headers.get("Host") != f"127.0.0.1:{port}":
                self.send_error(403)
                return
            if self.path == "/qa":
                body = data
            elif self.path in {"/narrow", "/tablet"}:
                width = 375 if self.path == "/narrow" else 790
                body = f'<!doctype html><title>Viewport test</title><body style="margin:0;background:#ddd"><iframe title="Test" style="border:0" src="/qa" height="1600" width="{width}"></iframe>'.encode()
            else:
                self.send_error(404)
                return
            self.send_response(200)
            for name, val in [
                ("Content-Type", "text/html; charset=utf-8"),
                ("Content-Length", str(len(body))),
                ("Cache-Control", "no-store"),
                ("X-Content-Type-Options", "nosniff"),
                ("X-Frame-Options", "SAMEORIGIN"),
            ]:
                self.send_header(name, val)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    with HTTPServer(("127.0.0.1", port), Preview) as server:
        server.timeout = 1
        end = time.monotonic() + 360
        print(f"QA ready on http://127.0.0.1:{port}/qa", flush=True)
        while time.monotonic() < end:
            server.handle_request()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, default=9491)
    p.add_argument("--study", type=Path)
    opt = p.parse_args()
    main(opt.port, opt.study)

# Browser codec

The local HTML uses a dedicated worker and two in-memory WebAssembly modules. The observation transform is the same [C source](../src/rinexpress/codec.c) used by Python. The implementation of both RXP1 and ARC1 framing, bounds, gzip selection, checksums and verification in [archive.js](archive.js) is independent. A successful pack decodes the complete archive and compares each restored byte with the input selected by the user. An unmatched gzip stream is stored literally. A new copy in that case adds 88 bytes. The browser caps inputs and expanded payloads at 48 MiB. The CLI has a larger limit.

## Rebuild and check the engines

Use a local Python 3.12 environment with the pinned project requirements plus `ziglang==0.14.1`, Go 1.26.12 on PATH and Node 22.17 or later. Run from the repository root.

```sh
python tools/build.py --zig --gzip
python tools/web_compile.py
python tools/web_fixture.py
node tools/web_test.cjs
```

The build pulls two versioned source distributions and verifies hashes before compiling. Repeat with `python tools/web_compile.py --offline` once they are cached. Node validation covers the Python reference bytes, all 128 modes, gzip, malformed archives and unknown inputs. To compare six development files to the committed Linux reference hashes, pass a directory of original downloads to the test command. [WebAssembly results](../studies/portability/web.json) record the verification. These are compatibility tests on reused inputs.

Build the one-file tool and test the actual compressed worker payload with

```sh
python tools/web_bundle.py
node tools/bundle_test.cjs
```

Open `build/web/RinexPress.html` in a current desktop browser. The demo starts with a generated example. Its size illustrates a single artificial case. The separate `python tools/web_preview.py` test view runs for six minutes on loopback at `http://127.0.0.1:9491/qa` using only generated fixtures. That test view disables file access and downloads. It adds recovery and damage tests.

The Go compiler and its [matching JavaScript support file](https://go.dev/wiki/WebAssembly) come from the same toolchain. The browser build includes upstream license texts for Go, [Zstandard](https://github.com/facebook/zstd/releases/tag/v1.5.7) and [zlib](https://github.com/madler/zlib/releases/tag/v1.3.2). No external library code is downloaded at runtime. The design is for trusted research files. Keep originals separately.

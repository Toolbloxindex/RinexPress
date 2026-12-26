# RinexPress

[![License: MIT](https://img.shields.io/badge/License-MIT-black.svg)](LICENSE)
[![Live Offline WASM App](https://img.shields.io/badge/Live%20WASM%20App-GitHub%20Pages-blue)](https://toolbloxindex.github.io/RinexPress/)
[![Codec: Go / WASI](https://img.shields.io/badge/Codec-Go%20%2F%20WASI%20WebAssembly-375eab)](docs/format.md)

RinexPress is an experimental lossless compressor for archived Compact RINEX (`.crx.gz`) GNSS station files that delivers **byte-exact `.crx.gz` recovery** (rebuilding the original gzip container, header, and bytes after compressing the inner observation stream), distinct from observation-equivalent formats that preserve measurements but discard the original gzip bytes. When no verified writer recipe reproduces the original bytes exactly, it stores the original literally, and the folder packer retains a compressed entry only when it is strictly smaller.

[**Open live WebAssembly app**](https://toolbloxindex.github.io/RinexPress/) · [Download offline HTML](https://github.com/Toolbloxindex/RinexPress/raw/refs/heads/main/RinexPress.html) · [Copy a folder](docs/copy.md) · [Reproduce evidence](docs/reproduce.md) · [Container format](docs/format.md)

![Time to receive and verify the same 16 French files. At 1 Mb/s the archive takes 39.77 seconds versus 85.57 direct. At 5 Mb/s it still wins. At 20 Mb/s direct is faster.](docs/flight.svg)

*Measured end-to-end transfer and verification time for 16 archived French files over a rate-limited local TCP link with preinstalled endpoints (two-run mean at 1 and 5 Mb/s; single comparison at 20 Mb/s). At 1 Mb/s RinexPress finishes in 39.77 s vs. 85.57 s direct; at 20 Mb/s direct transfer wins on both first-file and total completion time ([raw timings and CPU cost](studies/flow/)).*

## Compression Results (Historical Archive Study)

Exact `.crx.gz` byte recovery and observation-only equivalence are different products. In the [historical study](studies/history/), RinexPress recovered **292 of 292** original `.crx.gz` files byte-for-byte. For a conservative ceiling comparison, rivals received the smallest verified size per file even when they preserved only equivalent observations (one file lacked a verified specialist pair). Against that stronger target, two archives passed and one stopped below the prespecified 5% margin:

| Archive | Exact recoveries | Total bytes saved vs. original | Median saving vs. best rival | Study decision |
|:--|--:|--:|--:|:--|
| BKG | 160 / 160 | 53.84% | 9.61% | Pass |
| Geoscience Australia | 72 / 72 | 55.15% | 13.00% | Pass |
| Brazilian RBMC | 60 / 60 | 51.22% | 4.52% | **Stop** (below 5% target) |

For fast observation-only reads without exact gzip reconstruction, compare [SRNX with Zstandard](studies/review/). The [broader codec search](studies/rivals/) and [mixed-format test](studies/guard/) show why no single codec should win by default: keep the original whenever a trial fails.

## Transfer Performance & Explicit Limits

Use RinexPress only for verified secondary copies of files already on disk, keeping both the originals and a compatible decoder. Measure your own archive, CPU, and link before relying on any wall-clock gain.

| Engineering question | Measured outcome and boundary |
|:--|:--|
| **When does transfer get faster?** | Across [two 16-file batches](studies/flow/), overlapping compression with transfer cut elapsed time by **52–54% at 1 Mb/s**. At 5 Mb/s the batch finished sooner, though the first file could arrive later. **At 20 Mb/s, direct transfer won both** first-file and batch time. |
| **What about consecutive files from one gzip writer?** | In a [native timing study](studies/dispatch/) with an [optional Python sender](examples/checked-batch/) trying the last successful writer first, three 16-file batches finished **27–36% sooner at 8 Mb/s** (480 / 480 byte-exact deliveries across reused archived files), though every first file arrived later. When the writer changed every file, **all 21 hints failed** and fell back to retries. |
| **Can it meet a 5-minute deadline?** | [528 French files](studies/quarter/) fit a 16.5 kb/s deadline model under immediate file access, but **zero** fit when the sender waited for the final gzip timestamp. [File timestamps](studies/stamps/) do not measure first public availability. |
| **Is the saving portable across networks?** | On [256 Australian files](studies/australia/), 262,504,896 bytes compressed to 126,158,323 bytes, yet the deadline scenario missed its target. In [Brazil](studies/paired/), only 206 of 336 scheduled observation/navigation pairs could be evaluated together. |
| **Is decoder installation free?** | No. [Charging setup time](studies/demand/) reverses small-batch gains; a smaller trusted receiver helped only in one tested configuration. |

## Quickstart

### 1. Browser (Zero Install, Offline)
Open the [**live WebAssembly app**](https://toolbloxindex.github.io/RinexPress/) or save [`RinexPress.html`](RinexPress.html) locally in any modern desktop browser (zero network requests; bundles the Go/WASI codec, synthetic samples, and study data):
- Run the synthetic round-trip and compare every restored byte against the original (toggle the 128 KiB writer on and off).
- Open **Field results** to switch between byte-exact `.crx.gz` recovery and observation-only rivals per station.
- Open **Delivery** to inspect link throughput vs. file-readiness assumptions.

### 2. Local CLI Round-Trip (Node.js 22+, No Package Install)
Run from a checkout with fresh output directories:

```sh
node tools/copy.cjs prepare examples/observations demo-packet --gzip128
node tools/copy.cjs check demo-packet examples/observations
node tools/copy.cjs restore demo-packet demo-restored
```

The two sample files total **130,515 bytes** and pack into **64,262 bytes** including the packet index; `check` verifies every restored byte against the original. Pass `--gzip128` only when the receiver supports v0.6 recipe 8; omit it for older or unknown receivers.

## Reproducibility & Evidence

All 31 locked study plans and retained study decisions recompute offline from stored measurements using the Python 3.11+ standard library (no station downloads required):

```sh
# Standard-library verification of all locked plans and study analyses
python3 tools/verify_evidence.py

# Full offline check including bundled WebAssembly worker, independent examples, and corruption tests (Node.js)
python3 tools/verify_evidence.py --node
```

- [Development & evidence record](docs/evidence.md) and [complete study directory](studies/)
- [Cross-platform recovery regression (Windows, Linux, WebAssembly)](studies/receiver6/)
- [Offline demo & compatibility notes](docs/offline-demo.md) and [third-party notices](THIRD_PARTY.md)

## Research Software Notice & License

- **Operational scope:** This is research software for trusted Compact RINEX inputs. Keep it outside primary archive ingestion paths; the experiments establish neither live station delivery nor long-term archival durability.
- **Authorship & AI-assistance note:** Developed by Tomás Correia (Delft University of Technology). AI tools assisted with implementation, experimental auditing, exposition, and verification scripting; all retained study decisions are independently verified offline by `tools/verify_evidence.py`.
- **License:** Original RinexPress code and documentation are licensed under the [MIT License](LICENSE). Bundled third-party components (Go, Zstandard, zlib, `klauspost/compress`, WASI) retain their respective licenses; see [THIRD_PARTY.md](THIRD_PARTY.md).

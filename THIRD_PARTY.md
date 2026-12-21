# Components and data

Original RinexPress code and documentation are published for inspection. No separate license for the original work is granted here. Third-party components retain their own licenses. The downloadable application carries the license texts with it. See **Third-party notices** in the application and the [assembly code](tools/web_bundle.py).

| Component | Use | Where to check |
|---|---|---|
| Go 1.26.12 and 1.27.5, klauspost/compress 1.17.11 and 1.20.4, klauspost/pgzip 1.2.6 | Reproduce particular gzip streams | [Web build](tools/web_compile.py), [writer build](tools/build_writers.py) and the bundled license texts |
| Zstandard 1.5.7 | Entropy coding | [Build inputs](tools/web_deps.py) and the bundled license |
| zlib 1.3.2 | Including the optional classic 32K-token writer modified for RinexPress | [Build inputs](tools/web_deps.py) and the bundled license |
| WebAssembly runtime support | Allocator and C library portions | [WASI notices](docs/wasi-notices.txt) |

The two examples and regression fixtures are synthetic. Station files are fetched separately from their providers when a source replay needs them. Measurement records include identifiers, checksums and derived statistics. The [historical study](studies/history/) and [reproduction guide](docs/reproduce.md) describe scope and provenance. Consult each service's conditions before fetching or redistributing observations.

External baselines, including [SRNX](https://github.com/entrope/srnx), are evaluated separately. Their projects do not endorse this experiment.

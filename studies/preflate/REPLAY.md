# Reproducing the Preflate challenge

## Inspect receipts without running compressors or reading station data

From this directory run these commands. The first selector verifies the frozen panel if it already exists and can regenerate it in a clean rerun. The evaluator checks the locked inputs, program and library fingerprints, every envelope length, the two runs’ independently generated correction digests and historical reference sizes. It emits `by_site.csv` when both runs are complete. The last check covers the separate helper-loss exercise. Use Node 22 or newer.

```sh
node --single-threaded --max-old-space-size=96 panel.cjs
node --single-threaded --max-old-space-size=96 evaluate.cjs
node --single-threaded --max-old-space-size=96 recovery-check.cjs
```

The evaluator reads files to verify their hashes, without executing the measured native libraries. `lock.json` contains original machine paths but only the basenames are used. The frozen receipts are under `../snap/studies`. The bound hashes verify internal consistency. Independent byte verification also requires the authorized source objects.

## Build and run independently

Use a fresh copy. Avoid overwriting this run’s receipts. Place the same snap directory and scripts under a new parent folder with this layout. Original gzip filenames come from the corresponding input manifests. No scripts fetch station files.

```text
IndependentReview/snap/src/rinexpress/
IndependentReview/snap/studies/{west,transfer,replication}/
IndependentReview/preflate/
RinexEurope/cache/west/
RinexNext/cache/replication/
RinexPress/cache/transfer/
```

Use the release at `8dea0c2` for snap, including `src` and the three study folders. Only the 109 panel entries and the remaining West files for the outage drill are read. The full cache is unnecessary. The minimum script set is `panel.cjs`, `panel.json`, `PLAN.md`, `lock.json`, `bridge.cpp`, `build.sh`, `test.py`, `evaluate.cjs`, `replay.py`, `DR-PLAN.md`, `recover.py`, `outage.py`, `recovery-check.cjs` and `selftest.py`. Preserve the exact locked bytes including line endings. Use a copy of the included upstream checkout or the official [C++ project](https://github.com/deus-libri/preflate) pinned at `609eefaa96ac6c51d7b1a3fb29e0ed94d0f3623e`. Upstream calls this v0.3.5. The benchmark includes no Rust code.

The measured environment had an x86-64 Ubuntu userland, GCC/G++ 15.2, Python 3.14.4 with compression.zstd 1.5.7, GNU gzip and Node 22 on the host. One available CPU and no helper binaries under engine are required. The serial build needs no cmake or system installation. It compiles the original C++ library without unused Windows file I/O and disables extra worker threads in a local copy of `support/task_pool.cpp`. The upstream checkout is unchanged. The original build log includes a trailing carriage-return shell error after compilation and all four binary and source hashes. The blank line was corrected before measurement. The source accompanying the review retains the [Apache 2.0 license](https://www.apache.org/licenses/LICENSE-2.0). Zstandard lists [BSD or GPLv2](https://github.com/facebook/zstd#license).

Run in the new preflate directory. Select an available logical CPU, replacing 10 if necessary. Only execute on a trusted local input collection. The C++ library expects valid streams and the experimental wrapper does not harden its decoder for untrusted input. These programs validate archived input hashes and do not write data from the station files to disk.

```sh
set -eu
ulimit -c 0
one() { nice -n 16 taskset -c 10 "$@" ; }
node --single-threaded panel.cjs
one bash build.sh
one python3 -B test.py
node --single-threaded --max-old-space-size=96 evaluate.cjs
one python3 -B replay.py
cp ../snap/src/rinexpress/archive.py engine/archive.py
one python3 -B outage.py
node --single-threaded --max-old-space-size=96 recovery-check.cjs
one python3 -B selftest.py
```

Run `test.py` only with assertions enabled. It keeps completed rows on restart and applies the 85-minute cutoff from its original start. `fast.jsonl` contains both the Zstandard 9 and hybrid pipelines. `high.jsonl` contains the separate Zstandard 19 run with newly generated correction data. Compare deterministic archive digests and lengths across runs, excluding machine-specific timings. `replay.py` uses a second envelope implementation to regenerate eight cases across writers, backup failures and a text-expansion example. The `--all` option requests all 109 from existing receipts. To repeat just that verification, use a fresh build with the original `fast.jsonl` and `high.jsonl` in place and run only `replay.py`. This still requires the corresponding gzip inputs. The wrapper and original codecs are shared across replays.

## PF01 test envelope

The test object is a self-contained byte string in memory. It is an experiment, with no registration as a RinexPress file. The 88-byte outer header consists of the following fields. Multi-byte integers are little-endian.

| Offset | Bytes | Contents |
|---:|---:|---|
| 0 | 4 | ASCII PF01 |
| 4 | 4 | Backend byte, then three zero bytes. 1 uses ARC1, 9 and 19 use that Zstandard level |
| 8 | 4 | Complete gzip source length |
| 12 | 4 | CRX length |
| 16 | 4 | Original gzip header length H |
| 20 | 4 | Preflate correction length C |
| 24 | 32 | Source SHA-256 |
| 56 | 32 | SHA-256 of bytes 0–55 followed by bytes 88 through the end |

Bytes after the envelope header contain the original variable-length gzip header, eight original footer bytes, correction data and compressed CRX in that order. The total is 88 + H + 8 + C + compressed CRX size. A separate fallback comparison charges downloaded gzip size + 88, consistent with the earlier literal representation. The hybrid includes the ARC1 payload from the pinned core with mode 127 or 129 and only one outer frame. The raw DEFLATE stream alone is passed to the correction library as specified by [RFC 1952](https://www.rfc-editor.org/rfc/rfc1952). The correction encoder splits this stream into plaintext and side data. Restoring from the archive uses only the stored parts and validates source length and hash. An independent comparison requires the restored gzip to equal the original byte sequence and the plaintext to equal a separate gzip decoder's output.


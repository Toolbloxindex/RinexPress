# Classic gzip writer compatibility

The [initial transfer test](../transfer/README.md) preserved all earlier NSGI, IGN and high-rate BKG files literally. The original decision is unchanged. This follow-up isolates whether a deterministic writer can reproduce those exact downloads. It reuses known sources.

| Source | Original streams reproduced | Matched writer | Estimated archive bytes | Source bytes |
|---|---:|---|---:|---:|
| NSGI daily | 24/24 | classic level 6 | 48,036,063 | 107,063,932 |
| IGN hourly | 7/8 | classic level 6 | 729,400 | 1,359,867 |
| BKG high-rate | 28/28 | Go 1.27.5 level 5 | 14,061,745 | 30,895,369 |

The initial estimate charged the previous mode 127 CRX archive, exact gzip header and any literal framing. The new browser implementation also measured **48,765,463 bytes** for the first two rows combined using mode 129. Native Python restored every browser archive including IGNP, where the encoder stored the original gzip as is plus an 88-byte frame. Ordinary gzip decoding alone cannot verify the historical binary.

## What changed

The initial Linux test used the installed GNU gzip 1.14 program as a comparator. We observed a 31-of-32 match for the European records. An optional zlib 1.3.2 variant makes a similar writer available in native and WebAssembly builds. Its block holds up to 32,767 tokens and uses a 15-bit index. This combination recovered 30 of 32 files. A periodic block-cost check then brought KOS1 into agreement. The two native builds produced identical candidate digests on all 32 records. The interpreter must use isolated symbols for the modified compressor. The build uses Z_PREFIX on native systems. No GNU gzip source or executable is embedded in the application.

This limited result says nothing about identifying the original tool with certainty. The decoder recipe is checked byte for byte before the encoder discards an input. An archive that uses a specific writer needs a compatible build for full restoration. The inner payload remains readable without that writer.

See [pinned zlib source](https://zlib.net/fossils/zlib-1.3.2.tar.gz), [RFC 1951](https://www.rfc-editor.org/rfc/rfc1951), [GNU gzip](https://www.gnu.org/software/gzip/) and [preflate-rs](https://github.com/microsoft/preflate-rs) for earlier work on compression and reproducible DEFLATE streams. This prototype does not claim to invent reversible gzip compression. Source alterations are made by [build_compat.py](../../tools/build_compat.py). The generated source retains the zlib copyright and license.

## Inspect or repeat

- [Fifty-nine matches from the original sixty-file probe](summary.json) include the 28 high-rate Go cases.
- [Linux](classic_blocks.json) and [Windows](classic_blocks_win.json) contain the portable 32-file stream probes. Earlier files named zlib_portable exclude the periodic block check.
- [WebAssembly](web.json) and [independent restore](verify.json) record original and compressed-file digests.
- The [registered plan](plan.json) uses the campaign's original entry point. The repository copy uses the same algorithm with repository-relative paths.

After fetching the transfer sample, building both Go helpers and building the browser, run the following from the repository root. The first step also requires the GNU gzip reference on Linux. Generated receipts are written under build.

```sh
python3 tools/legacy_writers.py
python3 tools/build_compat.py
python3 tools/compat_probe.py
node tools/classic_check.cjs
python3 tools/classic_check.py
```

All calculations refer to local measurements on previously public station files. New transfer performance is evaluated separately.

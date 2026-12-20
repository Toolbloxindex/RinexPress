# Can a generic DEFLATE repair replace RinexPress writer recipes?

**Keep the writer recipes. Decline an automatic correction layer.** Public Preflate plus Zstandard 19 could reproduce every historical download we tested. It seldom saved enough storage to justify the work on previously unsupported downloads. Preflate plus the RinexPress text codec was much more effective there, but used expensive CPU and required another permanent decoder. Consider that combination only as an explicit final fallback for high-value cold copies after a writer mismatch.

This is a new measurement of previously released failures and controls, with the panel and criteria frozen in [PLAN.md](PLAN.md) before measuring. It evaluates a concrete implementation. It does not characterize other versions or unseen providers.

## Primary challenge

All 68 gzip objects stored literally by v0.3 in its 144-file BKG study were included. A candidate had to restore the complete original bytes, save at least 5% on 35 files or more, and reduce total volume by at least 5% with large outputs retained as literals. Literal storage costs the original download plus 88 bytes. Every one of these 68 files had two independent source digests, one for the original object and one for the decompressed text. Both were checked alongside byte comparisons.

| Backend behind the same Preflate splitter | Direct bytes | Capped bytes | Smaller | Save ≥5% | Capped saving | Encode / restore CPU seconds |
|---|---:|---:|---:|---:|---:|---:|
| Original downloads | 267,499,113 | — | — | — | — | — |
| Zstandard 19, primary | 262,287,078 | 261,072,415 | 45 | 16 | 2.40% | 1,196.61 / 252.55 |
| Zstandard 9 | 287,556,370 | 267,438,270 | 4 | 0 | 0.02% | 302.32 / 248.06 |
| RinexPress text, mode 127 | 155,529,169 | 155,529,169 | 68 | 67 | 41.86% | 279.54 / 273.10 |

Only the hybrid passed the rescue test. The Zstandard 19 result addresses a distinction an archive operator cares about. **45 files got smaller, yet the 68-file total fell by just 2.40%** even after allowing literal fallback. Twenty-three Zstandard 19 candidates needed that cap. CPU totals include measuring every direct path, including those subsequently capped. The cost of the capped policy’s actual restores would depend on its literal path.

### Where the bytes went

The [original C++ Preflate 0.3.5](https://github.com/deus-libri/preflate/tree/609eefaa96ac6c51d7b1a3fb29e0ed94d0f3623e) extracted 646,031,404 CRX bytes and **37,543,634 correction bytes** from the primary objects. Correction data occupied 14.04% of the downloaded volume and ranged from 2.25% at JOZE to 18.29% at WT21. The following accounting includes every byte.

| Primary components | Zstandard 19 | Hybrid |
|---|---:|---:|
| Compressed CRX | 224,736,236 | 117,978,327 |
| DEFLATE corrections | 37,543,634 | 37,543,634 |
| Original headers and eight-byte footers | 1,224 | 1,224 |
| 68 metadata frames at 88 bytes | 5,984 | 5,984 |
| Total | 262,287,078 | 155,529,169 |

For a further check, I substituted each file’s smallest measured whole-CRX output from gzip 9, XZ 6, Zstandard 9 and 19 and Brotli 9. Adding the measured corrections and framing, then capping at literal storage, would save at most 2.99% for that set. This hypothetical selection gets free knowledge of the best compressor. I physically verified only the three backends in the main table.

### Why the hybrid cannot replace successful recipes

The 24 non-literal controls were selected by hash, six per writer. A replacement could use at most 2% more bytes overall, 5% more in any writer stratum, and double the combined CPU.

| Six examples per writer | Historical bytes | Hybrid bytes | Extra space | Hybrid / earlier CPU |
|---|---:|---:|---:|---:|
| Classic 32K | 6,092,244 | 6,592,983 | 8.22% | 2.91× |
| Go 1.26.12 | 10,672,927 | 11,900,531 | 11.50% | 4.05× |
| Go 1.27.5 | 7,047,763 | 9,821,377 | 39.35% | 6.91× |
| zlib | 12,274,993 | 12,275,498 | 0.004% | 2.06× |
| Total | 36,087,927 | 40,590,389 | 12.48% | 3.52× |

The hybrid’s extra 4,502,462 bytes consist exactly of 4,502,270 correction bytes and 192 verbatim footer bytes. The zlib controls needed only 457 correction bytes across six files. The Go 1.27.5 controls needed 2,773,566. No fixed backend qualified for wholesale replacement. Historical timings come from a different session and include temporary-file operations. New CPU measurements are in memory. Treat the ratios as estimates.

## What changes for a real archive?

**A secondary-copy volume result can improve without establishing specialist superiority.** Keeping the original 76 successfully encoded BKG objects and adding the hybrid only for the 68 literals would use 280,458,070 bytes out of 545,041,700, saving 48.54% and exceeding the historical 45% gross threshold. This arithmetic does not revise the old outcome. A post hoc comparison against the earlier per-file specialist minimum of 272,280,349 bytes would still lose 3.00% in total, with 78/144 wins and 11/18 positive date medians. Only 10 of the 68 rescued cases beat that comparison. [SRNX](https://github.com/entrope/srnx/blob/master/Succinct_RINEX.md) represents the observations and can permit textual changes, unlike this exact-delivery test.

**The price of rescue matters.** The hybrid uses about 290.3 core-hours for encoding and 283.6 for restoring each decimal TB of previously literal downloads. At [Cloud Run Jobs](https://cloud.google.com/run/pricing) Iowa list rates of $0.000018 per vCPU-second and $0.000002 per GiB-second, one fully occupied vCPU with 1 GiB and matching benchmark performance costs $41.32 per input TB to encode and verify locally. [Google Cloud Archive](https://cloud.google.com/storage/pricing) at $0.000001644 per GiB-hour saves $5.61 annually per input TB for this mix. The cost recovery period would be 7.36 years before engineering, failed writer attempts or migration charges. These are illustrative prices for long batches, without discounts, data transfer, request charges or free tiers. A constrained network or an offline system with sunk CPU costs can reach another decision. The direct Zstandard 19 test used about 62,636 core-hours per net TB avoided including its trial decodes.

**A large payload is a different failure.** On 17 other previously literal cases the hybrid saved 38.99% after the cap. It shrank all 12 transfer examples and West’s two genuine writer misses, JOUR and ETOI. The three other West inputs expanded substantially under the frozen text codec. The generic primary saved space on all five West inputs, including these three. The following values include all framing.

| West site | Original gzip | Correction | Zstandard 19 | Hybrid |
|---|---:|---:|---:|---:|
| ETOI | 86,984 | 3,309 | 83,104 | 44,801 |
| JOUR | 3,045,025 | 133,710 | 2,730,864 | 1,451,803 |
| SPAB | 2,731,136 | 72,142 | 2,487,302 | 4,523,705 |
| SMDV | 2,623,383 | 73,898 | 2,390,470 | 4,350,157 |
| TALV | 3,030,396 | 89,022 | 2,765,498 | 5,027,914 |

## Integrity and scope

The complete test used 109 existing objects, **398,403,591 gzip bytes and 977,622,372 CRX bytes**. All 327 pipeline round trips were exact. The independently repeated split stage agreed on all 109 correction digests and every backend size reproduced its corresponding historical payload size. There were no missing sources, changed sources, split failures or silent reconstruction errors. The experiment ran 3,559 seconds on one low-priority logical CPU, with 328,036 KiB peak reported RSS. Compilation, loading observations, the independent comparison and logging were excluded from individual method timings.

The installed environment had a C++ compiler and no Rust toolchain. I tested the original [Apache-licensed C++ library](https://github.com/deus-libri/preflate), omitting an unused Windows-only file helper and disabling its thread pool. [Microsoft’s Rust implementation](https://github.com/microsoft/preflate-rs) uses its own correction code and models. These timings and lengths cannot be attributed to it. The [Apache 2.0 license](https://www.apache.org/licenses/LICENSE-2.0) is present locally in `upstream/LICENSE`. A redistributable build should include the applicable license and notices, mark modified files and evaluate all dependencies. The [Zstandard authors](https://github.com/facebook/zstd#license) offer BSD or GPLv2 terms. No publication or deployment occurred.

See [replay instructions](REPLAY.md), [site-level measurements](by_site.csv), [full comparisons](results.log) and [the follow-up recovery drill](RECOVERY.md). An independent implementation of the test envelope reproduced [24 archived digests on eight cases](replay.log) and rejected 96 deliberately altered records. Both parsers use the same underlying codecs.


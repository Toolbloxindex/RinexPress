# Mixed-order Compact RINEX pilot

**All three difficult Spanish files recovered their size advantage.** The 141 other files kept exactly their previous text archive sizes. This was a targeted development replay of the [completed European study](../west/). It adds no independent sites. The result supports testing the change on fresh files. Mode 129 remains the default in this build.

## Why these three files

The earlier encoder kept the published gzip copies of SPAB, TALV and SMDV because its proposed archives were even larger. The [writer diagnostic](../west/west-literals.json) had already established that a classic 32K gzip writer reproduced all three downloads. All three are TPS NET-G5 records delivered through Spain’s [ERGNSS](https://www.ign.es/web/gds-gnss-datos-rinex) with TPS2RIN3 output. The other two European literals, JOUR and ETOI, had a separate writer problem.

The [Compact RINEX specification](https://www.gsi.go.jp/common/000045517.pdf#page=8) records a difference order when a channel begins. These files mix first-order signal strength, second-order code and Doppler, and third-order phase. Mode 129 uses a third-order integration rule throughout. Long arcs of lower-order observations then generate large residuals. On the three files together the bypass suffix occupied 12,140,979 bytes.

The [mode 130 implementation](../../src/rinexpress/codec.c) reads the order at each new arc. It predicts and reconstructs the original decimal tokens in the appropriate coordinates at orders zero through three. Higher orders retain the legacy reversible path. No site names or receiver identifiers enter the algorithm. The suffix fell to 2,064,869 bytes.

## Results

| Site | Published gzip | Old text | New text | New exact delivery | Best rival | Text reduction vs old | Delivery saving vs download | Delivery saving vs rival |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| SPAB | 2,731,136 | 4,451,506 | 1,053,700 | 1,053,749 | 1,147,016 | 76.33% | 61.42% | 8.13% |
| TALV | 3,030,396 | 4,938,835 | 1,212,367 | 1,212,416 | 1,299,216 | 75.45% | 59.99% | 6.68% |
| SMDV | 2,623,383 | 4,276,202 | 958,050 | 958,099 | 1,088,972 | 77.60% | 63.48% | 12.02% |

All sizes are bytes. Every new target archive cleared both [locked thresholds](plan.lock.json) of 50% text reduction and 40% delivery saving. Every other site met the zero-growth requirement on text. The archived mode number and integrity field change, so equal size does not imply identical archive contents. Every reconstructed source was identical to its original.

We used the previous per-file minimum including both [SRNX](https://github.com/entrope/srnx/tree/073cfefda0690195229fc6520d083b8011623e0f) presets and eight stacked streams. On these three records we added XZ 9 extreme, Zstandard 22 and Brotli 11 on raw CRX, verifying the restored bytes each time. SRNX followed by XZ 6 remained the smallest alternative in each case. Its observation comparator permits differences in the original text layout. Rival selection overhead is free in the comparison. More extensive controls, including PPMd, belong to a separate study.

The 144 measured text archives fell from 152,876,544 to 142,434,118 bytes, 5.72% below the rival total of 151,072,926 bytes. They won on 125 sites. **Only the three target deliveries were re-encoded.** Combining their new sizes with the 141 historical deliveries would remove 5,160,915 bytes, yielding 144,210,982 bytes. That [post hoc calculation](posthoc.json) implies a 4.54% margin over the rival total, or 3.94% in Spain alone. The registered European delivery result remains 1.13% overall and −3.07% in Spain.

## Integrity and cost

Each previous Linux mode 129 archive hash matched the [Windows replay](native.json) on the same CRX. Windows wrote six physical files covering text and full delivery. [Linux](restore.json) restored those actual bytes, and [Node/WebAssembly](web.json) restored and independently regenerated identical archives. All three platforms use the same underlying predictor design. Synthetic tests include gaps, reinitializations, CRLF and order changes. The 38 test cases passed on both native platforms.

The one-worker Windows comparison took 304.26 s elapsed. Summing the timed records gives 266.86 CPU seconds. Mode 129 used 39.14 CPU seconds to encode the 144 text files and 37.20 to decode. Mode 130 used 38.56 and 37.19. The median paired CPU ratio for both operations combined was 1.00. The Linux exchange took 6.75 s elapsed and Node took 19.58 s. Other local CPU work was active. These checks do not establish deployment speed. An earlier cold compiler attempt failed after 529.84 seconds and a cache retry failed before the successful build. No paid compute or additional observations were used.

## Reproduce

The [protocol](plan.json) was locked at `96e80ca`, code at `0687adf`, and the four [result](summary.json) files at `d59735b`. Run the following offline from the repository root.

```sh
python tools/order_analysis.py --check
python tools/order_posthoc.py --check
```

For a new measurement, use a separate checkout with Windows, Linux and browser binaries built from the same source, and verified inputs from `python tools/west_fetch.py`. Run `python tools/order_pilot.py` on Windows, `python3 tools/order_pilot.py --restore` on Linux, and `node --max-old-space-size=150 tools/order_pilot.cjs` on the same generated archives. Then use `python tools/order_analysis.py --out build/order-replay`. Timings vary. No observation archives are included here.

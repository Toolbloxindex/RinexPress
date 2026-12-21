# A stronger compression comparison still favors mode 129 on most dates

**PROMISING for exact CRX text on these earlier files.** Mode 129 beat a per-file choice among 25 verified alternatives on 90 of 96 dates. It used 9.22% fewer bytes in total. The more expensive comparison on 24 of those dates reduced the margin to 7.23%. Both [registered tests](plan.json) passed. There are no new stations here. Three previously troublesome Spanish files still made the ordinary text encoder a poor choice.

## Two different decisions

A person who needs the **published gzip** must recover every original byte. A person who needs the **Compact RINEX text** can accept any wrapper if gunzip yields the exact CRX payload. A person who needs only verified **observations** can also use [SRNX](https://github.com/entrope/srnx/tree/073cfefda0690195229fc6520d083b8011623e0f), which can change text layout. The [comparison](METHODS.md) gives every reference its most favorable verified size under any of those contracts, free selection and no method tags. Its winners all preserve observations. Only the two text rows below decide the registered test.

| Panel and required RinexPress result | Total bytes | Smallest references summed | Strict wins | Median saving | Aggregate saving |
|---|---:|---:|---:|---:|---:|
| 96 dates, CRX text | 142,549,310 | 157,032,571 | 90/96 | 6.62% | 9.22% |
| Same dates, published gzip | 146,154,769 | 157,032,571 | 87/96 | 6.36% | 6.93% |
| 24 deep dates, CRX text | 27,894,937 | 30,069,279 | 23/24 | 6.21% | 7.23% |
| Same deep dates, published gzip | 28,846,199 | 30,069,279 | 22/24 | 5.97% | 4.07% |

The general panel takes the first assigned case on each of 32 [West](../west/) and 64 [historical](../history/) dates. The deep panel uses the first three dates of each service. The minimum valid coverage was 92 and 23 respectively, with positive aggregate savings, at least 5% median savings, and strict wins on at least 75% of all selected cases. Both panels were complete. This selection favors date coverage over the proportion of downloads, and the 24 overlap the 96. It cannot reverse any earlier service-level failure.

### Which additional methods mattered?

The 16 existing controls attained 157,032,571 bytes over the 96 dates. Extending the SOC2 search produced the same size as the existing scan on each of the 96 inputs. Adding PPMd on raw CRX and on three SRNX streams did not lower a single minimum. For CRX alone, PPMd was the smallest fixed generic method and lost to mode 129 on all 96 dates. Among observation stacks, Zstandard 19 won 66 of the 96 dates, XZ 6 won 26, and Brotli 9 won four.

The deep controls changed all 24 winners. Brotli 11 after default SRNX won 17, and Brotli 11 after the scan won seven. Their joint total improved by 267,323 bytes, or 0.88%, over the standard choices on these same 24. A fixed default SRNX plus Brotli 11 required just 2,635 additional bytes. These outcomes help narrow which methods deserve a future benchmark.

### What would a single method actually cost?

CPU seconds below sum the measured route steps on 96 files. [Fixed methods](FIXED.md) include both layers of each stack and the successful input conversion where necessary. SRNX read 90 CRX files directly. The remaining six used expanded input. No case needed the modified loader. The table excludes trying other methods, rejected attempts, an additional sender verification pass and any later normalization of decoded observations. Text methods start from already inflated CRX. Delivery starts with the published gzip.

| Method | Recovered product | Bytes | Encode CPU s | Decode CPU s |
|---|---|---:|---:|---:|
| Keep source | Original gzip | 319,535,334 | 0 | 0 |
| RinexPress v0.5 | Original gzip | 146,154,769 | 141.54 | 123.79 |
| Mode 129 | CRX | 142,549,310 | 40.76 | 38.41 |
| PPMd I, order 8 | CRX | 244,599,586 | 519.31 | 669.38 |
| Zstandard 19 | CRX | 274,497,763 | 1,571.11 | 6.85 |
| SRNX default | Observations | 164,319,121 | 78.12 | 19.52 |
| SRNX default + Zstandard 19 | Observations | 157,094,108 | 146.40 | 19.89 |
| SRNX default + PPMd | Observations | 158,940,873 | 217.89 | 215.97 |
| Per-file reference minimum | Observations | 157,032,571 | 246.16 | 20.74 |

The fixed SRNX and Zstandard stack uses just **61,537 bytes more** than the per-file minimum. It decodes in about half the CPU time of the mode 129 text route and about one sixth of the original-recovery route. The outer compressor must first be removed to regain indexed access. On the deep 24, switching the fixed outer layer from Zstandard 19 to Brotli 11 saves 278,591 bytes while raising encoding CPU from 30.02 to 146.97 seconds.

If an exact second copy has already been prepared and verified, a sender can **keep the original whenever the new archive is no smaller**. That sends 93 archives and three unchanged originals, using 146,154,505 bytes. Packing every file adds only 264 bytes here. With an installed receiver, aggregate serial wire time plus recovery CPU crosses the raw direct route near 11.21 decimal Mb/s. In this calculation 1 Mb/s saves 49.42%, 5 Mb/s saves 30.06%, and 20 Mb/s loses 42.55%. These are [illustrative calculations](fixed.json) with no sender preparation, software distribution, queueing or network overhead. They do not predict a live field link.

## Where the text comparison lost

| Service | Dates | Text wins | Median saving | Aggregate saving | Full gzip wins | Full gzip aggregate |
|---|---:|---:|---:|---:|---:|---:|
| BKG | 40 | 38 | 10.22% | 13.09% | 35 | 7.97% |
| ERGNSS | 12 | 8 | 5.71% | 2.01% | 8 | 2.00% |
| GA | 12 | 12 | 6.58% | 8.87% | 12 | 8.87% |
| IGN 1 Hz | 4 | 4 | 6.39% | 6.02% | 4 | 6.02% |
| IGN daily | 6 | 6 | 6.08% | 7.64% | 6 | 7.64% |
| IGN hourly | 4 | 4 | 17.94% | 18.79% | 4 | 18.77% |
| NSGI | 6 | 6 | 7.78% | 7.89% | 6 | 7.89% |
| RBMC | 12 | 12 | 4.70% | 4.30% | 12 | 4.30% |

The six individual text losses were RODI (983,202 vs 962,627 bytes), LALA (1,015,969 vs 993,086), SJO1 (1,238,322 vs 1,112,707), FORM (1,341,534 vs 1,211,468), NRC1 (1,067,163 vs 1,012,854) and HLFX (627,391 vs 625,271). SJO1 was the largest relative loss at 11.29%. RODI alone lost in the deep panel. Requiring the actual gzip added three BKG losses on TOW2, MARS and GODS, where the sender stored a literal copy. The full [case table](by_site.csv) identifies source, date, method, sizes, costs and failure modes.

## Five known difficult records

These five West literals were deliberately added to investigate failure. They are outside both gates. All five are measured against the deep alternatives.

| Site | Published gzip | Mode 129 text | Experimental 130 text | Smallest reference | Standard gzip route |
|---|---:|---:|---:|---:|---:|
| JOUR | 3,045,025 | 1,318,075 | 1,318,075 | 1,387,897 | 3,045,113 |
| ETOI | 86,984 | 41,474 | 41,474 | 47,411 | 87,072 |
| SPAB | 2,731,136 | 4,451,506 | 1,053,700 | 1,134,235 | 2,731,224 |
| TALV | 3,030,396 | 4,938,835 | 1,212,367 | 1,286,346 | 3,030,484 |
| SMDV | 2,623,383 | 4,276,202 | 958,050 | 1,077,309 | 2,623,471 |
| **Total** | **11,516,924** | **15,026,092** | **4,583,666** | **4,933,198** | **11,517,364** |

Mode 129 text was **204.59% larger** than the observation minimum on this selected stress set. The three Spanish inputs declare mixed numeric orders. Their loss was already diagnosed in [the earlier pilot](../orders/). The experimental mode 130 beat the deep minimum on all five inputs by 7.09% in total. For full delivery it beat that minimum on three, yet was 28.85% larger in aggregate. It changed no sizes on the main 96 dates. Its new-station test at `ef7c0d5` (`studies/tracks/`) stopped, so this retrospective result supplies no upgrade decision.

A full-copy recipient gains nothing from wrapping these five inputs in the default archive. Forwarding them unchanged saves the 440 bytes of literal headers and avoids decoding work. A recipient who needs only the CRX text can also extract it from the original gzip. That caps the loss against keeping the download, but cannot guarantee the size achieved by an observation-only compressor.

## Audit trail

The [measurement](measurements.jsonl) ran on two Linux workers from 20 December 2026 23:42:16 to 21 December 01:15:47 UTC. It consumed 5,610.92 seconds elapsed and 10,962.53 CPU seconds of case work with no paid compute or new downloads. [Python](../../tools/rival_analysis.py) and [Node](../../tools/rival_audit.cjs) reproduced the registered decision. All 101 prior text hashes and 1,010 earlier specialist sizes matched. The [host](host.json), [summary](summary.json), [fixed costs](fixed.json), [control definitions and replay instructions](METHODS.md) document the complete comparison.

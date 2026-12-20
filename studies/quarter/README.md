# All 528 new French quarter-hours met the modeled deadline

**GO for the registered writer and transfer test.** On 11 previously unseen stations across two consecutive dates, the experimental writer reproduced every original gzip and reduced total bytes by **54.63%**. With both endpoints already equipped and a modeled 16.5 kb/s path, 528 of 528 observations would finish within five minutes of the final epoch. Sending the original directly would meet 285 of 528 deadlines. No field link, station acquisition delay or real publication time was measured.

This is an opt-in extension for compatible receivers. Older builds reject the new recipe, even for text extraction. Do not send it to a receiver that only knows v0.5. Keep original downloads and verify independent recovery. The [previous 512-file test](../window/) remains a STOP, at 469 on time. No previous failure was erased or rescored into this confirmation.

## Why this worked

The [earlier diagnostic](../gzip128/) found that the newest known French archive layout could be reproduced using 128 KiB DEFLATE slices with 32 KiB of preceding history and byte-aligned nonterminal blocks. That diagnosis used known files. The [new selection](selection.json) assigned names before access to either later date. A literal stores the original unchanged inside an 88-byte frame. Every one of the 655 acquired records would have been literal under the previous writer set. The opt-in writer matched all 655 original byte sequences before encoding. The recording software that produced them is unknown.

| Separate panels | Assigned | Acquired | Direct on time | Earlier archive on time | Opt-in on time | Original B | Opt-in B |
|---|---:|---:|---:|---:|---:|---:|---:|
| Unseen stations, primary | 528 | 528 | 285 | 276 | 528 | 309,457,473 | 140,398,137 |
| Repeated stations, descriptive | 128 | 127 | 34 | 30 | 127 | 77,494,055 | 34,746,824 |

The primary gain was **46.02 percentage points**, with a 95% station-resampling interval of 30.30–64.02 points. The separate repeated-station gain was 72.66 points, with an interval of 66.41–81.25. EBN2 on 19 December at 10:45 was unavailable, HTTP 404. That assignment counts as a miss for every route. No site or time was substituted.

The [locked conditions](plan.json) required at least 95% timely delivery, a 20-point gain, a positive lower bound and at least 40% total archive savings on the new panel. The separate writer test needed at least 90% recovery of 48 or more former literals spanning at least three new sites. The new panel contained 528 literals across all 11 sites. The reduction relative to the old literal archives was 169,105,800 bytes.

The default mode and archive path generated exactly the previous bytes on all 655 records. **Neither new date contained a successful old writer** to test precedence under this distribution. Seven previously successful classic controls reproduced the identical legacy archive in a separate [19-file check](controls/). Four old exceptions remained literals. No claim is made for every past or future gzip writer.

## Where the benefit matters

| New panel at actual file sizes | Timely direct | Timely opt-in |
|---|---:|---:|
| 18 December 2026 | 108 / 264 | 264 / 264 |
| 19 December 2026 | 177 / 264 | 264 / 264 |
| Receiver products, R | 69 / 192 | 192 / 192 |
| Stream-derived products, S | 216 / 336 | 336 / 336 |
| TRIMBLE ALLOY | 216 / 432 | 432 / 432 |
| TRIMBLE NETR9 | 69 / 96 | 96 / 96 |

Rows overlap. Every new station is represented by 48 quarters. HOLA and MELS went from zero on time to 48 each. MICH already met all 48 directly. Its operator gains a smaller file but no extra on-time deliveries in this scenario. These are associations in a single archive, with common dates and equipment. An S product created centrally might never be available at the proposed sender before the bottleneck.

All acquired files had a valid last observation at second 899. Three fresh DEQU files contained 899, 898 and 899 qualifying epochs, respectively. BEUG on the repeated panel had one 778-epoch file. The rest had all 900 expected seconds. Passing a deadline cannot repair missing observations.

## The link and delay assumptions are consequential

The [IGS guidance](https://igs.git-pages.gfz-potsdam.de/igs-cors-guidelines/en/data/recording/) motivates measuring from the last recorded observation. This feasibility model uses the observation file alone. It leaves out any companion navigation file and does not test a real-time stream. Both routes include age at scheduled close, one second here, and a 15-second allowance. The archive adds 1,024 framing bytes, five times measured sender CPU for encoding and verification, and measured receiver CPU for full recovery. Direct gets free processing. See [methods](METHODS.md) for the application-rate assumption, timing model and sources.

| Application kb/s | Timely direct | Timely exact | Timely CRX only |
|---:|---:|---:|---:|
| 5.5 | 0 | 48 | 48 |
| 11 | 48 | 497 | 506 |
| 16.5 | 285 | 528 | 528 |
| 22 | 473 | 528 | 528 |
| 44 | 528 | 528 | 528 |
| 128 | 528 | 528 | 528 |

At least 502 timely deliveries are needed for 95%. The minimum modeled application throughput was 23.14 kb/s directly, 23.35 with the earlier literal route, 11.12 with the new exact archive and 10.94 for CRX alone. At 11 kb/s the new exact product missed the target by five files. At 44 kb/s direct succeeded everywhere.

At 16.5 kb/s the 95th percentile arrival time fell from 414.35 to 209.19 seconds. The extra delay budget at 95% is **90.81 seconds** beyond the 15 seconds already charged. The narrowest individual margin, MELS at 05:15 on 18 December, was 76.34 seconds. With 60 additional seconds, 528 exact versus 53 direct still met the deadline. With 120, only 450 exact versus 19 direct did. A slow or late acquisition step can therefore defeat the modeled service level. Replacing CPU with measured wall times, or scaling the sender to 20 times measured CPU, still yielded 528 successes at the nominal rate with the original allowance.

## CPU, integrity and uncertainty

| On 528 fresh files | Bytes | Encode CPU s | Sender verification CPU s | Receiver CPU s |
|---|---:|---:|---:|---:|
| Previous exact, all literal | 309,503,937 | 176.31 | 2.10 | 2.16 |
| New exact | 140,398,137 | 310.46 | 134.09 | 133.95 |
| CRX only | 140,392,857 | 43.92 | 41.96 | 41.44 |

The CRX product requires another 4.18 CPU seconds for sender decompression. The exact product costs just ten extra archive bytes per record here, but considerably more processing. Extracting CRX from the new full archives took 38.53 CPU seconds. These stages are alternatives where the delivered products differ.

Linux used two single-core workers from 23:11:27.653 to 23:25:03.413 UTC on 20 December 2026. All 655 passed on their first attempt. The invocation took 815.76 seconds and recorded work totaled 1,592.77 CPU seconds, including independent clock and compatibility checks. The [Windows generation](cross/generate.json), [Linux restoration and regeneration](cross/restore.json) and [WebAssembly check](cross/web.json) took 81.51, 65.93 and 119.17 seconds respectively. All 114 physical archives matched across the three platforms. The observation transform is shared, while the 128 KiB Python and WebAssembly writers use different zlib interfaces. Earlier development included a 30.02-second unsuccessful restricted build and a successful 19.65-second offline retry. No paid compute was used.

The [supplemental exact site enumeration](exact_intervals.json) counts all 285,311,670,611 ordered resamples of the 11 station clusters. It gives a gain interval of 30.30–63.83 points alongside the registered 10,000-draw interval. All resamples re-use the same two dates and service. A 100% success fraction in these resamples cannot bound failure on a future date or other network. The next distinct stress test is paired observation and navigation delivery.

The [summary](summary.json), [per-quarter table](by_quarter.csv), [measurements](measurements.jsonl) and [host](host.json) are committed at `d134ccd`. The [verification guide](REPRODUCE.md) includes two offline implementations, build requirements and a separate replay path.

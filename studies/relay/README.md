# High-rate backfill · 512 quarter-hours

**The large batch passed both slow-link tests. The latest date lost both.** At 1 Mbit/s, the 512-file one-off transfer would take 29.85 minutes including software, preparation, verification and recovery, compared with 40.31 minutes to send the original downloads. At 5 Mbit/s, a distributor with an already verified cache would save 90 seconds per recipient. At 20 Mbit/s even the cached option takes longer. Check a current batch before making copies. On the final date every file required a literal fallback.

These are modeled serial times using measured software, CPU and real public files. They support a limited trial where the extra processing and compatible runtime are available. They do not measure a wide-area network. See the [methods](METHODS.md), [plan](plan.json), [summary](summary.json), [site and quarter table](by_site.csv), [measurements](measurements.jsonl) and [reproduction guide](REPRODUCE.md).

## Delivering the original gzip files

All 512 original downloads and their CRX texts were recovered exactly. The 302,296,539 original bytes became 158,311,275 archive bytes, a **47.63%** reduction. The percentile interval was 33.51–55.03% from 10,000 nested date and site resamples. The registered size condition uses the point estimate, which exceeds 40%. The lower limit is a warning that other date mixes could miss that threshold.

The full cold receiver adds 3,354,701 bytes and 0.135 CPU seconds of verified setup on a compatible Linux system. Another 131,072 bytes cover the assumed 256-byte per-file framing. The resulting transfer uses 161,797,048 bytes. Preparation costs 227.15 CPU seconds to encode and 134.65 to verify. Recipient recovery costs 134.70 seconds, apart from setup. Sender and receiver use separate copies of the same codec and share this host’s performance characteristics.

| Application rate | Original, s | One-off sender, s | Already prepared, s |
|---:|---:|---:|---:|
| 0.5 Mbit/s | 4,836.75 | 3,085.39 | 2,723.59 |
| 1 Mbit/s | 2,418.37 | **1,791.01** | 1,429.21 |
| 2 Mbit/s | 1,209.19 | 1,143.82 | 782.03 |
| 5 Mbit/s | 483.67 | 755.51 | **393.71** |
| 20 Mbit/s | 120.92 | 561.35 | 199.56 |
| 100 Mbit/s | 24.18 | 509.58 | 147.78 |

Bold entries mark the two registered time comparisons, both with a cold recipient. A 10% reduction was required. The one-off case at 1 Mbit/s saved **25.94%** with a 95% interval of 15.63–31.61%. The cached case at 5 Mbit/s saved **18.60%** with an interval of 12.49–22.17%. Both beat direct transfer on exactly seven of eight isolated dates. Replacing CPU times with the measured stage wall times gives 25.85% and 18.46%.

Break-even speeds were **2.26 Mbit/s one-off** and **8.34 Mbit/s cached**. Preinstalling the measured package moves those thresholds to 2.32 and 8.54 Mbit/s for this large batch. To include the original cost of building the cache from scratch at 5 Mbit/s, a sender needs five sequential copies to cold recipients for the sum of saved seconds to exceed the initial 361.80 seconds of preparation. At 20 and 100 Mbit/s further copies never recover the cost in this model.

## Why the date matters

The archive writes a compact exact object only after proving byte equality with a supported writer. Otherwise it keeps the original download plus 88 bytes. The first seven dates had 444 classic 32K matches in 448 files. CHTL, GINA, COCR and DHUI accounted for the other four. **All 64 on day 351 were literals.** No site was repeated across dates, so this pattern cannot separate calendar effects from differences among those stations.

| Day of 2026 | Published MB | Exact MB | One-off at 1 Mbit/s | Cached at 5 Mbit/s |
|---|---:|---:|---:|---:|
| 293 | 38.93 | 17.88 | 22.67% | 12.76% |
| 300 | 43.93 | 19.98 | 25.60% | 15.96% |
| 313 | 35.88 | 16.20 | 22.30% | 12.34% |
| 323 | 34.28 | 15.22 | 22.69% | 13.50% |
| 330 | 37.72 | 17.01 | 23.49% | 13.85% |
| 339 | 34.49 | 16.03 | 21.38% | 12.51% |
| 346 | 38.80 | 17.72 | 22.98% | 13.43% |
| 351 | 38.26 | 38.27 | **−16.17%** | **−9.48%** |

The last two columns give serial time saved after paying for a separate installation on each date. The last day’s original total is 38,264,822 bytes and exact archives add 5,632 bytes. Retaining the originals on every literal across all eight days reduces total archive volume to 158,305,291 bytes. This policy prevents per-file storage expansion. It cannot remove wasted processing or the cold software cost if a whole batch has no matches.

## Is the workload large enough to matter?

The eight [public directory inventories](inventory.json) contain 88,942 matching quarter-hours, nominally 4.79–8.38 GB per day. At 0.5 Mbit/s, direct delivery of seven of those eight daily volumes would take longer than a day. **If** the sampled work and savings per byte held throughout each directory, seven dates would fit within a day with one-off compression. Day 346 would need 0.43 Mbit/s versus 0.78 directly. The last day would need 0.80 Mbit/s versus 0.75 directly. At 1 Mbit/s those two example days would change from 18.61 to 12.72 hours and from 18.08 to 19.42 hours respectively.

These are conditional projections from rounded file lengths. The 512 measured files averaged 9.65% smaller than the published inventory and 63 of the 64 sites used Trimble receivers. The scope is a mirror of existing public downloads. No actual distributor backlog, deployment, tariff, cold-storage benefit or guarantee of future savings follows.

A small batch is a different decision. In 32 disjoint four-site examples of 16 files each, the cold one-off case at 1 Mbit/s was faster in only 2/32. The cold cached case at 5 Mbit/s won 0/32. With preinstalled software, those same examples won 32/32 in both cases. The separate [overlap model](overlap.json) allows file-by-file release after verification. Under those assumptions the cold comparisons would win 29/32 each, with estimated full-batch gains of 46.48% and 46.34%. That result depends on allowing concurrent sender, wire and recipient work. It was never used as a gate.

## If exact CRX text is enough

The text archive across all 512 files uses 135,986,092 bytes, **55.02%** below the existing gzip total. A one-off cold recipient at 1 Mbit/s would save 48.59% after accounting for sender gunzip and direct receiver gunzip. Its estimated break-even is 10.39 Mbit/s, rising to 35.34 for prepared objects. These archives cannot restore the original gzip bytes.

| Exact text method | Bytes | Encode CPU s | Verify CPU s | Decode CPU s |
|---|---:|---:|---:|---:|
| RinexPress text | 135,986,092 | 47.26 | 41.26 | 41.11 |
| XZ 6 | 265,422,276 | 1,049.77 | 14.72 | 14.50 |
| Zstandard 19 | 267,750,486 | 1,027.62 | 2.73 | 2.71 |

For an observation reader, default SRNX plus Zstandard 19 verified on 504 files, including eight requiring an expanded input. The eight EXL2 records failed the specialist check on every route and earn no comparative win. Across the 504 verified pairs, that stack used 146,372,261 bytes and 19.16 CPU seconds to decode. RinexPress text won all 504 with 134,968,559 bytes, 7.79% smaller, and 40.86 seconds to decode. Exact delivery won on 436 pairs but used 157,293,662 bytes in total, **7.46% larger**, and 133.79 seconds to decode. A specialist needing rapid observation access may prefer the simpler stack. It does not promise identical CRX or gzip bytes.

## Timing and checks

Linux timing ran on 20 December 2026 from 22:02:32.707 to 22:28:37.971 UTC. The wrapper measured 1,565.255 seconds. All 512 first attempts succeeded. Summed worker durations were 3,096.639 seconds and summed CPU time was 3,068.376 seconds, including child processes. These include all comparison work. The [environment](host.json) and [setup samples](setup.json) preserve the tested software hashes and timings. There was no billed compute.

The Python checks recompute the serial decision, resampling, size census and overlap model. A [second implementation in Node](../../tools/relay_audit.cjs) confirmed 216 serial point estimates covering the full batch and all eight dates. A separate [five-minute case](../window/) uses the same files for a different operational question. The [physical packet demonstration](../native-link/) uses four other sites and real paced loopback transfers.

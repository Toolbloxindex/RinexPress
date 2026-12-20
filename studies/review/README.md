# RinexPress independent review

**Decision · Trial on an existing secondary copy only when capacity or transfer is expensive.** The measured reduction in duplicate storage is substantial for the tested European files. A paid conversion of a small archive purely to save cold storage is hard to justify. Keep the primary files and existing distribution interface. The evidence does not establish a general advantage over other specialist compressors in total bytes, speed or access.

This review covers the frozen release at `8dea0c2` for development, transfer, replication, edges and West v0.4. It uses no later test data. I independently calculated the results from receipts, without running any RinexPress program. This verifies consistency of the records. I did not download observation data, reproduce the round trips or time the encoders. All scenario tests below are retrospective.

## A concrete decision for a mirror

Suppose an operator maintains an extra cold copy of the daily 30-second mixed files from [Spain’s ERGNSS service](https://www.ign.es/web/gds-gnss-datos-rinex). The 12 dated Spanish inventory frames contain 1,465 matching filenames. At the observed mean count and studied mean file size, one closed year would contain about 44,560 objects, **100 GB of downloads**, or **47 GB** with exact recovery. These are decimal GB. The scaling assumes constant mix and availability. It is an illustration of economic scale, not a census or a statement about IGN’s actual storage arrangements.

Consider on-demand Iowa prices as a common yardstick. [Google Cloud Storage](https://cloud.google.com/storage/pricing) lists Archive at $0.000001644 and Standard at $0.000027397 per GiB-hour, a 365-day Archive minimum, Archive retrieval at $0.05/GiB and regional flat-namespace Archive writes at $0.05 per thousand. [Cloud Run jobs](https://cloud.google.com/run/pricing) list $0.000018 per vCPU-second and $0.000002 per GiB-second. I assumed one vCPU with 1 GiB, long batches, a fully utilized worker as fast as the benchmark core, no discount or free allowance and one full local verification before upload. This is a cost model, without a deployment test.

| Incremental consequence | One closed year, Spanish daily example | 1 decimal TB, West mix |
|---|---:|---:|
| Annual Archive rent avoided | $0.71 | $7.20 |
| Annual Standard rent avoided | $11.86 | $119.96 |
| One-time encode and local decode | $1.66 | $16.83 |
| Three-year Archive net | $0.47 | $4.77 |
| Archive writes per copy at equal object count | $2.23 | $22.33 |

The net assumes a new copy either way, so equal object writes cancel. Rewriting an existing copy adds charges and can require reading cold originals. A secondary copy of 1 TB in the tested mix would take 2.34 years to recover encode and verification cost. At half the processing speed, the three-year Archive net falls to **−$12.06/TB**. A full Archive read from the compressed copy saves about $25 in retrieval per original TB, offset by about $7.70 of restoration compute. Network, maintenance, new software validation, logging, redundant metadata and incident costs remain unpriced. A price-sensitive operator should measure these locally.

West delivery used 147.17 encode and 124.10 decode CPU seconds, equivalent to 126.8 and 106.9 core-hours per original TB. The receipt-derived serial restoration rate is **2.59 MB/s** in original gzip bytes. An ideal 24-hour recovery schedule needs at least five equally fast workers per TB before I/O and coordination. Quoting 6.52 MB/s for this job would mix a per-file median with expanded CRX bytes. A public hot service should keep its usual files.

## Which numbers withstand checking?

| Frozen experiment | Acquired | Verified specialist pairs | Exact gzip byte saving on all | Text wins on pairs |
|---|---:|---:|---:|---:|
| Transfer v0.2, BKG daily | 96 | 90 | 21.00% | 86 |
| Replication v0.3, BKG | 144 | 144 | 28.00% | 129 |
| Replication v0.3, Australia | 48 | 48 | 54.16% | 44 |
| West v0.4, three European providers | 144 | 144 | 53.67% | 122 |

The two BKG delivery decisions remain failures under their respective protocols. All transfer strata total 156 objects. Six BKG daily and four BKG 1 Hz files lacked a verified specialist pair. Their volume still counts and the daily win proportion over acquisitions is 86/96. Short and high-rate transfer samples each come from one calendar date even when their group IDs include different times.

The six development files are tuning evidence. In the separate enriched study, 32 padded files and seven zero-heavy files all improved, with median reductions of 29.11% and 30.22% against the designated earlier modes. In an unselected repeat of the 192 replication files, **160 tied** and the aggregate reduction was about 2% for each source. A forecast based on the 30% subgroup effect would be misleading.

The registered West result survives. 322,407,057 bytes became 149,371,897 with five copies stored literally at an overhead of 88 bytes each. All 139 other files used one classic 32K writer. For 23 reference inputs the experiment expanded and normalized data before comparison. On 121 direct inputs, exact delivery won 110 times and by 1.54% in aggregate against the tested minimum. Daily-only gives 97/120 and 0.95%.

Previously seen station exclusions protect the test from reuse but narrow its population. Earlier codes account for **342/1,465 Spanish and 185/342 Dutch inventory names**. Repeated files at high-volume stations need not resemble one-file-per-code sampling. The same writer across three distributors also limits generalization.

## The stronger practical comparison

The candidate has two contracts. Delivery reproduces the downloaded gzip. Text reproduces its Compact RINEX bytes. The [SRNX specification](https://github.com/entrope/srnx/blob/master/Succinct_RINEX.md) represents observations, permits textual changes and offers direct signal access. Adding a whole-file compressor generally gives up immediate access. Neither specialist output alone is a drop-in exact backup.

| West workload, 144 files | Stored bytes | Encode CPU s | Decode CPU s |
|---|---:|---:|---:|
| RinexPress delivery | 149,371,897 | 147.17 | 124.10 |
| RinexPress text | 152,876,544 | 34.58 | 35.45 |
| Default SRNX | 156,199,231 | 59.17 | 13.94 |
| SRNX scan (both margins off) | 156,198,921 | 197.89 | 13.76 |
| Default SRNX followed by Zstandard 19 | 151,117,042 | 91.66 | 14.15 |
| Per-file verified minimum | 151,072,926 | — | — |

The fixed Zstandard pipeline is just **44,116 bytes** above the per-file minimum. Against that practical choice, delivery saves 1.15% but uses 1.61× encoding and 8.77× decoding CPU. The registered median encode ratio of 0.763 against the SRNX scan preset is correct. The scan preset saves only **310 bytes** versus default SRNX at an additional 138.71 CPU seconds. Summing both pipeline stages excludes input conversion, failed attempts, verification, any production pipeline fusion and the cost of achieving unsupported fidelity. No processor ranking for a common final product follows.

## Stress tests I added

1. **Shift the byte mix.** Exact delivery saved 6.58% at the median and won 120/144 files. Its net margin was 1,701,029 bytes or 1.13%. Spain alone lost 3.07% in total, despite 52/72 wins. Holding each region’s savings rate fixed, the advantage vanishes if Spain’s share of reference bytes rises from 48.70% to 62.45%. At 70%, delivery loses 0.62%. Spain lost volume separately in 2026 and earlier dates. An additional loss of 0.983% of the current nonliteral byte advantage to writer mismatches also exhausts the margin.
2. **Hold source and period mix fixed.** I drew dates with replacement inside each of five provider and file-duration strata, then files within dates, retaining each sampled date’s count. Across 10,000 draws the central 95% ranges were 50.62–55.88% for gross saving, 5.97–7.38% for median saving over the minimum and **−5.68% to +5.66%** for volume over that minimum. 31.44% of draws had no positive volume advantage. These intervals describe the sampled mix. They cannot forecast the probability of future failure. A separate pooled resampling check also crossed zero only for the specialist volume contrast. Shared infrastructure and few dates weaken both intervals.
3. **Allow gzip fallback for CRX-only storage.** Pure text loses 1.19% by volume to the minimum. Retaining whichever is smaller between that archive and the original gzip plus one choice byte per file would cost 147,595,060 bytes. This modeled alternative changes only SPAB, TALV and SMDV and wins 2.30%. It is a post hoc design calculation. It supplies no fresh evidence for a new codec.

## Prior work and remaining challenge

[Hatanaka’s 1996 work](https://www.ion.org/publications/abstract.cfm?articleID=2537) covers differencing and changes to epoch metadata. [Iu Mora Sanclimens’s 2009 UPC project](https://upcommons.upc.edu/server/api/core/bitstreams/954c715d-d5e2-4679-8220-ae81de7eabe8/content#page=19) used prediction across observables, per-block choices and FAPEC. It reported roughly 34% improvement over Hatanaka, but [the conclusion](https://upcommons.upc.edu/server/api/core/bitstreams/954c715d-d5e2-4679-8220-ae81de7eabe8/content#page=38) says the full decoder remained unfinished. Its percentages cannot establish a head-to-head result. SRNX already includes cross-signal coding.

[Precomp](https://github.com/schnaader/precomp-cpp/blob/master/readme.txt) has long tested whether recompression reproduces a stream. [Microsoft’s preflate-rs](https://github.com/microsoft/preflate-rs) stores corrections to recover DEFLATE streams even when a predicted writer disagrees. Neither was benchmarked here. An optimistic zero-cost wrapper around the best tested whole-CRX generic compressor or original on each file still occupies 274,978,164 bytes. Delivery is 45.68% smaller than that restricted comparison. Other pipelines may do better. Preflate plus a domain codec is an especially relevant missing exact comparison. The two West writer misses could spend up to 1,772,460 bytes collectively on wrapper and corrections before losing all benefit from text compression there. Only measurement can resolve that alternative.

**Advance only a reversible trial** if the operator actually needs gzip fidelity, has sufficient scale or bandwidth costs and can meet the restore deadline. Freeze the decoder and writer builds alongside independent source hashes. Verify every restored object before relying on a secondary copy. Monitor byte totals, literal share by writer and actual end-to-end restoration. Stop for any identity failure, missed restore objective or negative all-in economics. For an observation service, directly evaluate default SRNX including indexed reads. This bounded search supports the value of the integrated exact-delivery experiment. It does not establish priority or universal superiority.

## Audit trail

`audit.cjs` uses only synchronous Node built-ins. I joined selections, input manifests, receipts, hashes, method verification statuses, CPU and wall clocks. I compared independently calculated values to released tables, checked 24 transfer repeats, 48 replication and six West cross-platform cases, all five later West literal checks and 87 edge exchanges. The program also rejects seven synthetic receipt errors. The test log is [receipts.txt](receipts.txt). The two bootstrap schemes use a separate deterministic generator. Plan contents match all five stored digests, which alone cannot establish preregistration chronology.

From the package root, run `node --single-threaded --max-old-space-size=144 studies/review/audit.cjs`. For portability the reader now opens the matching records from this package. The independent program originally used a restricted snapshot of the five named studies at `8dea0c2`. No raw GNSS files are needed.

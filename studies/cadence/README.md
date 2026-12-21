# A 2 Mb/s mirror could keep pace if the sample scales

**PROMISING as a model.** The 9,756 names in eight sampled Australian hours account for **10,358,068,642 listed bytes**. At a hypothetical 2 Mb/s, even the smallest quarter would overflow a 15-minute raw-transfer window. Applying the measured rates of eight sampled stations per quarter to the remaining objects, a sender and receiver working concurrently could clear **32 of 32** windows. Serial archive processing clears only three. This is a forecast from 256 measured records, representing **2.53% of listed bytes**. The other 9,500 products were never downloaded.

A small mirror operator should first ask whether other sites can be packed at similar rates and whether the source is ready in time. Leaving all unmeasured files unchanged gives **zero** successful archive windows. Waiting until each recorded S3 modification time gives only **six**. The registered service assumption, available inputs at each close, is central to the favorable result.

The listings and the prior sample come from [Geoscience Australia](https://www.ga.gov.au/scientific-topics/positioning-navigation/positioning-australia/geodesy/gnss-networks/data-and-site-logs), Creative Commons Attribution 3.0 Australia. The [high-rate catalogue](https://data.gnss.ga.gov.au/docs/home/gnss-data.html) describes 15-minute observations at one-second sampling. This design concerns mirroring the listed Australian observations before the next batch. It does not impose a five-minute deadline or include navigation.

## What changes the operating decision?

The raw route gets exact published lengths, no extra framing, no encoding and no recipient CPU. The archive model has one processor for encoding and independent verification, one link, and another processor for recovery. Only one prepared file may wait, and at most two may be sent without completed recovery. The [measurements](basis.json) fix costs on the sample. The other files use the corresponding quarter's assumed compressed fraction and CPU per byte. Every archived file pays another 256 bytes.

| Application rate | Raw quarters on time | Overlapped archive | Serial archive | Full hours cleared, raw | Full hours cleared, overlapped |
|---:|---:|---:|---:|---:|---:|
| 0.5 Mb/s | 0/32 | 0/32 | 0/32 | 0/8 | 0/8 |
| 1 Mb/s | 0/32 | 0/32 | 0/32 | 0/8 | 0/8 |
| 2 Mb/s | 0/32 | 32/32 | 3/32 | 0/8 | 8/8 |
| 5 Mb/s | 32/32 | 32/32 | 32/32 | 8/8 | 8/8 |
| 20 Mb/s | 32/32 | 32/32 | 32/32 | 8/8 | 8/8 |

At 2 Mb/s a perfectly utilized application link can carry **225 MB** in 900 seconds. The actual listed quarters span 303.23–378.78 MB each. The model projects 124.06–179.33 MB each and 4,956,287,615 wire bytes in all, saving **52.15%**. Primary completion times range from 500.43 to 721.15 seconds for the overlapped route and 1,212.93 to 1,515.11 seconds directly. If only a raw copy is available, the minimum application rates rounded up to whole kb/s range from 2.696 to 3.367 Mb/s. In the model they range from 1.105 to 1.599 Mb/s with overlap.

Below this useful range, even perfect overlap cannot compensate for too many wire bytes at the tested sizes. At 1 Mb/s the smallest projected quarter still needs more than 900 seconds just on the wire. At 5 and 20 Mb/s the sender's work is the limiting stage in every modeled archive quarter and the raw route already meets the deadline. The 2 Mb/s rate represents a planning scenario, with no operator bandwidth measurement.

## The eight sampled hours

The main timings are the slowest quarter of each hour with all files ready. The stress column sums the four separately modeled completion times after adding 25% to projected and measured payloads and to both processors' service times. Each sum must be strictly below 3,600 seconds. The last column changes the ready-time assumption to depend on modification labels.

| Day of 2026 | Listed files | Projected wire bytes | Longest archive s | Longest direct s | Stressed sum s | After timestamps, quarters on time |
|---|---:|---:|---:|---:|---:|---:|
| 040 | 1,211 | 640,872,227 | 653.0 | 1,251.1 | 3,224.3 | 2 |
| 054 | 1,201 | 695,035,988 | 721.1 | 1,420.5 | 3,491.9 | 0 |
| 124 | 1,229 | 630,590,745 | 636.9 | 1,254.9 | 3,165.3 | 0 |
| 145 | 1,215 | 607,134,972 | 615.0 | 1,235.5 | 3,051.9 | 0 |
| 181 | 1,219 | 598,215,532 | 605.1 | 1,291.9 | 3,007.2 | 4 |
| 252 | 1,232 | 497,979,828 | 506.1 | 1,252.3 | 2,514.5 | 0 |
| 269 | 1,225 | 573,535,533 | 582.8 | 1,230.1 | 2,880.8 | 0 |
| 347 | 1,224 | 712,922,790 | 719.1 | 1,515.1 | 3,573.8 | 0 |

All four [registered gates](plan.json) passed. The required minima were 30 successful archived quarters, a raw count no higher than 16, at least 35% lower application bytes and all eight stressed sums below one hour. One stressed **quarter** still missed. Day 054 at 13:00 needed 901.36 seconds. Day 347 had just 26.2 seconds to spare in the stressed hourly sum. An hourly average alone can hide a late batch.

## Limits of extrapolation

The measured byte fraction ranges from **2.15% to 2.94%** by quarter. Leaving those records at their measured sizes, unmeasured inputs must save **25.10% to 40.31%** of their bytes simply to fit the 2 Mb/s wire budget. That is a necessary lower bound ignoring some overhead and service constraints. It gives operators a check against local samples. Applying the measured compression and CPU cost only to the 256 actual records gives 1,196.70–1,496.20 seconds per quarter when the rest travel unchanged.

Within each date, the analysis resamples all eight measured station codes with replacement, preserving their four quarters. It refits only the unmeasured workload. All 51,480 weighted station combinations across the eight dates and their exact joint count distribution leave all 32 primary quarters on time. Even the slowest modeled quarter in these resamples finishes within 826.43 seconds. That narrow conditional result cannot cover systematic differences between sampled and unmeasured sites, previously excluded stations, input corruption, unseen writers, different dates or transfer failures. The 25% stress and the unchanged-file comparison address different risks. The [methods](METHODS.md) detail these limitations.

Every selected name has the S source letter, and none has a zero listed size. Waiting the same nominal 120 seconds after each close still permits all 32 archive quarters at 2 Mb/s. In contrast, waiting for the [listed S3 modification times](metadata.csv) would make 3,262 individual objects too late for their 900-second deadlines even with free processing and transmission. Only six entire quarters remain achievable under that assumption, and the archive route reaches all six. A single negative timestamp lag on day 269 was floored to zero. Continuous four-quarter processing with those timestamp waits clears two of eight hours rather than eight.

[Amazon's S3 metadata description](https://docs.aws.amazon.com/AmazonS3/latest/userguide/UsingMetadata.html) permits later replacement and upload initiation timestamps. This exercise cannot infer when each object first became readable, or prove that the relay ever had access to a complete quarter at close. The dates are separate snapshots. Extending them to an uninterrupted day or annual volume would require new evidence.

## Reproduction and effort

The [quarter](by_quarter.csv), [capacity](by_rate.csv) and [continuous](continuous.csv) tables retain the 32 individual cases, speed variations and all 240 hour schedules. [Python](../../tools/cadence_analysis.py) and [Node](../../tools/cadence_audit.cjs) independently checked the [decision](summary.json) and full conditional resampling calculation. The metadata reader used 2.50 seconds. The first model invocation used 73.96 elapsed seconds and 68.38 CPU seconds internally. Rechecking and running the independent audit used another 87.52 seconds. No new object requests, station downloads or paid compute were required. These are engineering estimates with zero new confirmation units.

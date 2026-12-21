# Completed Australian backfill passed. Five-minute delivery failed.

**GO for installed backfill only.** Across 256 new quarter-hour observations from 64 Australian stations, exact archives cut 262,504,896 published gzip bytes to **126,158,323 bytes**, saving 51.94%. The registered serial transfer model saved **36.20%** on a one-off 1 Mb/s transfer and **26.69%** when a previously prepared copy was available for a 5 Mb/s transfer. Both comparisons favored the archive on all eight dates. This result uses a trusted installation at each endpoint.

**STOP for the separate 16.5 kb/s deadline.** Even assuming every observation file was available immediately at the source, only 162 of 256 would arrive within five minutes of the final observation. Sending each original directly would meet 23. Improving 139 cases does not achieve the required 95% service.

Data courtesy of [Geoscience Australia](https://www.ga.gov.au/scientific-topics/positioning-navigation/positioning-australia/geodesy/gnss-networks/data-and-site-logs), Creative Commons Attribution 3.0 Australia. The [methods](METHODS.md) describe eligibility, [public access](https://data.gnss.ga.gov.au/docs/rinex-file-s3/v1.0/s3-access.html), exclusions, availability assumptions and offline replay. These are size and processing measurements with hypothetical link speeds. No field link was measured.

## Backfill from an existing archive

The sender spent 118.36 CPU seconds encoding and another 105.69 checking independent reconstruction. The recipient spent 105.95 CPU seconds recovering the originals. The model adds 256 envelope bytes per archived file, giving 126,223,859 bytes on the link. It gives the direct original free processing and zero extra framing. The one-off case includes the full preparation, verification, transfer and recovery. The prepared case charges transfer and recovery only.

| Application rate | Direct seconds | One-off seconds | One-off gain | Prepared seconds | Prepared gain |
|---:|---:|---:|---:|---:|---:|
| 0.5 Mb/s | 4,200.08 | 2,349.58 | 44.06% | 2,125.53 | 49.39% |
| 1 Mb/s | 2,100.04 | 1,339.79 | 36.20% | 1,115.74 | 46.87% |
| 2 Mb/s | 1,050.02 | 834.90 | 20.49% | 610.85 | 41.83% |
| 5 Mb/s | 420.01 | 531.96 | −26.65% | 307.91 | 26.69% |
| 20 Mb/s | 105.00 | 380.49 | −262.37% | 156.44 | −48.99% |
| 100 Mb/s | 21.00 | 340.10 | −1,519.49% | 116.05 | −452.60% |

The modeled serial crossover is **3.30 Mb/s** for one-off and **10.29 Mb/s** after preparation. At 5 Mb/s, a single use loses about 112 seconds. Two sequential uses just recover the initial preparation cost. At 20 Mb/s even a prepared copy is slower. These are workload-specific thresholds. Slower receivers, installation, storage, queuing and actual network overhead can move them.

The [10,000 nested resamples](summary.json) give percentile intervals of 49.56–54.80% for saving bytes, 33.77–39.09% for one-off time saved at 1 Mb/s and 24.20–29.63% for prepared time saved at 5 Mb/s. Replacing CPU times with measured wall times gives 36.13% and 26.58% at these primary points. The gates required at least 40% total storage saving, at least 10% time saved for each primary scenario, positive gains on at least seven dates each and positive lower time endpoints. All passed.

## What varied by date

Each row comprises four consecutive quarters at eight distinct stations from one hour in 2026. Speed gains include the batch framing above. The three right columns are counts out of 32 on the separate five-minute model.

| Day | Bytes saved | One-off 1 Mb/s | Prepared 5 Mb/s | Direct at source | Archive at source | Archive after timestamp |
|---|---:|---:|---:|---:|---:|---:|
| 040 | 48.18% | 31.72% | 21.99% | 0 | 13 | 0 |
| 054 | 49.80% | 34.19% | 24.38% | 0 | 5 | 0 |
| 124 | 49.64% | 34.26% | 25.10% | 0 | 27 | 2 |
| 145 | 50.62% | 35.73% | 26.85% | 0 | 17 | 0 |
| 181 | 53.23% | 38.01% | 28.92% | 4 | 24 | 0 |
| 252 | 60.14% | 44.39% | 34.79% | 12 | 32 | 0 |
| 269 | 53.01% | 37.38% | 27.77% | 7 | 20 | 8 |
| 347 | 52.82% | 36.01% | 25.97% | 0 | 24 | 4 |

The sites were assigned from names alone before using object lengths, timestamps or codec measurements. No dates or sites overlap the earlier exclusions. Each scheduled hour required four listed names per selected station, so a missing archive could not enter that position. All assigned names were stream-generated S products. This design cannot estimate station uptime or show that the producer was upstream of a field bottleneck.

## Why the shorter deadlines failed

A sender five times slower than the measured CPU must finish encoding and independent verification. Each transfer also pays 1,024 extra bytes, measured receiver CPU, 15 seconds of reserve and the interval since the last observation. This interval was one second in all files. There were 250 complete 900-epoch grids and six partial grids. All 256 had valid final times. The 16.5 kb/s scenario is a design constraint drawn from a separate telemetry example in the methods.

At source the paired gain was +54.30 percentage points, with a nested interval from +36.72 to +71.49. The absolute success fraction was 63.28%, with an interval of 43.36–82.03%. The 95th percentile completion time was **382.16 seconds** against 764.76 directly. The corresponding required rates were **21.39 kb/s** and **43.50 kb/s**. A subset of the application-rate scenarios follows.

| Decimal kb/s | Direct on time | Exact archive on time |
|---:|---:|---:|
| 5.5 | 0 | 4 |
| 11 | 0 | 66 |
| 16.5 | 23 | 162 |
| 22 | 51 | 248 |
| 44 | 246 | 256 |
| 128 | 256 | 256 |

At 16.5 kb/s a sender matching the measured CPU would reach 169. Even relaxing recovery to exact CRX text alone reaches just 169 under the original timing assumptions. A 60-second extra delay reduces the exact count to 86, and 120 seconds reduces it to 56. The primary target required 244. The favorable 22 kb/s sensitivity does not replace the registered rate.

All four quarters passed on 39 codes and none passed on 20. KNDH case 56 required 431.86 seconds despite compression. The two PLMC cases 114 and 115 required 410.99 and 422.57 seconds. The five receiver labels also behaved differently. Counts were 12/12 for LEICA GR30, 20/20 for LEICA GR50, 36/76 for SEPT POLARX5, 90/144 for TRIMBLE ALLOY and 4/4 for TRIMBLE NETR9. Receiver, site, date, observation count and product content are intertwined. Individual disagreements remain in the [quarter table](by_quarter.csv).

## Waiting for a stored object's timestamp

The recorded S3 [last-modified values](stamps.json) ranged from 2 to 673,811 seconds after nominal close, with a median of 129 seconds and a 95th percentile of 89,627 seconds. A relay that waits until those timestamps could meet only **14/256** deadlines with exact delivery and zero directly at 16.5 kb/s. The 14 successes occurred at MTCV, TOOW, KIST, TMBO and JAE1. Shifting that wait 30 seconds earlier yields 27 successes, or 30 seconds later gives six. Even a hypothetical zero-byte, zero-work relay with no reserve could reach at most **136/256** under the unshifted wait assumption.

[Amazon S3 metadata](https://docs.aws.amazon.com/AmazonS3/latest/userguide/UsingMetadata.html) can reflect a later rewrite or an upload's initiation time. A large value may represent reprocessing. None of these values establish first public availability. A source may have held a usable copy much earlier. These figures describe a relay constrained by the recorded metadata clock, independently of the at-source scenario above.

## Integrity and cost

Every original matched its recovered gzip and unwrapped CRX. All 256 used an existing zlib recipe, so the opt-in 128 KiB writer added no coverage. The older writer set produced identical sizes and 162 source-clock successes. Its corresponding 1 Mb/s and prepared 5 Mb/s gains were 36.15% and 26.51%. This study supports completed-file backfill on these inputs without requiring a new decoder feature.

Scoring used 562.06 elapsed and 1,083.66 recorded CPU seconds across two Linux workers from 01:22:44 to 01:32:06 UTC on 21 December 2026. All [64 physical triples](cross/) passed generation on Windows, restoration on native Linux and restoration and regeneration in Node/WebAssembly, taking 189.50, 150.76 and 305.52 seconds internally. The Python and independent Node readers reproduced both decisions and the full resampling sequence. [Measurement receipts](measurements.jsonl) cover every scheduled file. The 16 original inventory responses and 256 observation downloads cost 266,411,702 response bytes in total, taking cumulative field-study and metadata traffic to 794,342,560 bytes. No paid compute was used.

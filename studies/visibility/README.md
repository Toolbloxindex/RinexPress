# Sixteen Australian paths visible at the first check, sixteen unresolved

**INCONCLUSIVE.** A supervised check on 21 December 2026 covered eight previously unprobed Australian station prefixes across four consecutive quarter-hour closes. Four stations returned 200 on all four initial checks. The other four returned 404 on all sixteen of their checks apiece, through the final +600-second window. We saw **zero** cases of a usable 404 followed by a usable 200. Only 16 of 32 assignments had an observed positive, across four of eight stations. This misses the registered coverage requirement of 24 positives on at least six stations.

The practical implication is that an archive operator cannot safely assume every site will deliver a complete file at quarter close. The fast group supplied positive metadata promptly. For the other group, the observer could not establish even metadata availability at any check. The hour supplies no usable estimate of first-publication time or universal service latency.

## The single observed hour

The [methods](METHODS.md) detail calibration, the initial +60-second checks, the +150, +300 and +600 follow-ups and the bounds on the clock readings. These are UTC quarter closes on day 355 of 2026, from 01:15 through 02:00. [Geoscience Australia](https://www.ga.gov.au/scientific-topics/positioning-navigation/positioning-australia/geodesy/gnss-networks/data-and-site-logs) provides these public metadata under Creative Commons Attribution 3.0 Australia. The two-minute filing target is useful context. This one observation point, sampling scheme and choice of names cannot establish service compliance.

| Observation | Result |
|---|---|
| First-check positives | GABO, HUGH, MEDO, STHG, all 16 paths |
| No usable positive | DFRD, MURR, RUTH, SKIP, all 16 paths |
| S3 Last-Modified for observed positives | +10 to +28 seconds, median +23 |
| Upper time of first positive check | +64 to +72 seconds, median +68 |
| Remaining gross time to +300 seconds from close | 228 to 236 seconds, median 232 |
| Lower time of last observed 404 on unresolved keys | +597 to +601 seconds |
| Qualified transitions at 30, 120 and 300 seconds | 0, 0 and 0 |

An early positive does not reveal the first instant the object was available. A late 404 does not establish that it was continuously absent, that the name will eventually resolve, or that another distribution path was unavailable. These were [HEAD](https://docs.aws.amazon.com/AmazonS3/latest/API/API_HeadObject.html) observations on one public endpoint. A body was never requested or validated. The per-key [case table](observed.csv) retains all classifications and limits.

## Collection and checks

The single foreground process ran from 01:01:35 to 02:10:05 UTC and exited successfully after 4,110.01 seconds including scheduled waits. The [request log](requests.csv) has 82 attempts out of 130 permitted, 68.284 seconds of measured request time, zero scheduling misses, zero restarts and zero observation bodies. Both controls returned 200 and announced the expected 1,070,364 bytes. The target checks supplied 16 further 200 responses and 64 404s. The server Date midpoint minus local midpoint ranged from −1.097 to +1.718 seconds. The longest response took 0.969 seconds. No Age was supplied. No cache-hit warning, throttle, denial, response mismatch or clock quality rejection occurred.

The [raw events](events.jsonl), [summary](summary.json) and independent Python and Node audits agree. The receipt commit was `7edab75`. None of the observed paths was queried after this protocol ended. The study consumed zero paid compute and supplied no new codec samples. The eight distinct station codes share an hour and an endpoint, which limits any estimate of uncertainty by station.

## Two descriptive checks after seeing the initial split

Neither check was part of the registered decision. Both use only existing metadata. Neither can establish first publication.

### The same names in eight previous sampled hours

The [earlier public inventory](../australia/inventory.json) established that every prefix occurred four times in each sampled hour. We joined those 256 keys to [their cached S3 modification labels](prior.csv) from the cadence study. The [full per-station results](prior_summary.csv) retain every earlier label. These are signed offsets from nominal close, in seconds.

| Station | Earlier median | Earliest | Earlier labels over 600 s | Current initial 200s |
|---|---:|---:|---:|---:|
| GABO | 68.5 | 9 | 4/32 | 4/4 |
| HUGH | 72 | 6 | 4/32 | 4/4 |
| STHG | 119.5 | 20 | 4/32 | 4/4 |
| MEDO | 122 | 9 | 4/32 | 4/4 |
| DFRD | 1,239 | 458 | 20/32 | 0/4 |
| RUTH | 1,245.5 | 468 | 20/32 | 0/4 |
| MURR | 1,245.5 | 465 | 20/32 | 0/4 |
| SKIP | 1,246.5 | 468 | 20/32 | 0/4 |

Every code in the slower group has an earlier minimum beyond the full five-minute budget. The median above 600 seconds separates these eight codes descriptively. We examined this pattern after observing their current statuses. It does not validate a predictor for other sites. The records also show why modification times alone may mislead. The first four codes each have four labels more than a day late, all on 2026 day 252. The last four also have four each, all on day 347. Batch upload, reprocessing, and other intervening events cannot be distinguished from these timestamps.

### How small would an object have to be?

The [byte limits](posthoc.csv) use the announced size only. This is a deliberately generous calculation for each known positive separately. Allow a full 300 seconds from UTC close with no observation-age charge, no queue, no download from the public endpoint and no sender or receiver CPU. At an assumed 16,500 bit/s, with an added 15-second reserve and 1,024 bytes of framing, the maximum payload is

```text
max(0, floor((300 − wait_seconds − 15) × 16500 / 8) − 1024)
```

Even eliminating the framing and reserve, a direct transfer at close can carry only 618,750 bytes. The table counts files whose announced size, or that size halved and rounded up, would fit with the reserve and framing. A hypothetical halving is a scale comparison only. No observation is fetched, decoded or compressed by this study.

| Start assumption on the 16 known lengths | Payload limit in bytes | Direct fit | Hypothetical half fits | Median required reduction |
|---|---:|---:|---:|---:|
| At quarter close | 586,788 | 0 | 8 | 51.23% |
| At reported modification | 529,038–566,163 | 0 | 8 | 55.33% |
| After first positive check, upper time bound | 438,288–454,788 | 0 | 1 | 62.91% |
| At a fixed +120 seconds | 339,288 | 0 | 0 | 71.80% |

The known lengths span 851,383 to 1,512,986 bytes. Once the first positive check finishes, required reductions span 47.79% to 70.49% under these assumptions. The unresolved sixteen have no reported length, so they have no size estimate and stay blank in this supplement. An earlier check could expose more time for some keys, and real retrieval and receiver work would consume time. This arithmetic neither measures a particular codec on those files nor establishes a live deployment.

The final two supplementary tools replay separately and use only the saved evidence.

```sh
python tools/visibility_history.py --check
node tools/visibility_history_check.cjs
python tools/visibility_budget.py --check
node tools/visibility_budget_check.cjs
```

With a copy of the exact 9,756-row catalogue from the `mirror-cadence` branch at `9fba2a9`, add `--source path/to/studies/cadence/metadata.csv` to the history check. Its SHA-256 is `2c3d7de4cc6efd415a377ab92e12c911902081739607835afb54995d12928812`.

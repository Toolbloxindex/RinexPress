# Can a constrained mirror clear one quarter before the next closes?

This [conditional model](plan.json) concerns distributing a complete listed batch of Australian observation files once they are held at a sender. It asks about keeping pace with a 15-minute product cadence. The earlier studies separately test recovery of individual gzip files and a five-minute deadline from the last observation. This projection contributes no new independent station measurements. The original measurements and their decisions remain unchanged.

## Before the throughput results

The [lock](plan.lock.json) at `3475859` on 21 December 2026 at 00:38:04 UTC preceded Australian codec timing. The 9,756 names in eight public directory hours and the total size of the 256 acquired observations were already known. The full inventory lengths, timestamp distribution and Australian codec results had not been summarized. A 2 Mb/s primary application speed was chosen with that context. At this rate a perfectly efficient link carries 225,000,000 bytes in 900 seconds. The speed is a scenario. No actual user link was measured. Results at 0.5, 1, 5 and 20 Mb/s show how dependent the choice is on capacity.

The [Australian acquisition](../australia/METHODS.md) obtained 16 listing pages under a separate response budget. [Geoscience Australia](https://www.ga.gov.au/scientific-topics/positioning-navigation/positioning-australia/geodesy/gnss-networks/data-and-site-logs) provides these public records under the Creative Commons Attribution 3.0 Australia licence. The [high-rate catalogue](https://data.gnss.ga.gov.au/docs/home/gnss-data.html) lists 15-minute observations at one-second sampling. We use only Australian observation names, with both receiver and stream sources admitted by the filename rule. We make no assertion about every station expected to exist, navigation files or other countries served from the same bucket.

The independent [metadata reader](../../tools/cadence_inventory.py) verifies the original page hashes and lengths, checks page boundaries, re-parses the [S3 listing format](https://data.gnss.ga.gov.au/docs/rinex-file-s3/v1.0/s3-access.html), and requires identity with every earlier inventory filename. It retains all 32 quarters and partial station coverage. For the 256 measured records it checks filename, assigned ID, listed size, acquired size and UTC modification timestamp. All metadata were already held locally. The model requires no new downloads.

## Measuring a subset and projecting the remainder

The [measurement basis](basis.json) records the source digest, exact archive digest, byte length, encoder, sender verification and recipient decode CPU for each measured quarter. The [analysis](../../tools/cadence_analysis.py) checks these against the fixed Australian delivery measurements. Each measured file keeps its actual values. The remaining files have known original lengths, but neither a measured archive size nor known CPU demand. Treating every name as an observation requiring transfer allows exact calculation of raw traffic. It does not show that every unmeasured file could be encoded successfully.

For each date and quarter there are eight measured stations. Divide their summed archive bytes by their summed original bytes. For an unmeasured object, multiply its listed length by this ratio, then round up to a whole byte. Apply the same rule separately to sender CPU and recipient CPU as integer nanoseconds. Sender service is encode plus verification. Recovery is decode. Add a 256-byte envelope per archived file. This includes any measured literal expansions. No software is sent. No navigation processing, station acquisition or installation is included.

A comparison labeled `pass_unknown` sends every unmeasured object as its original file with zero processing and no framing, while preserving measured work on the 256 known files. A separate `supported` comparison bypasses any source letter absent from the eight measured examples. The [per-quarter table](by_quarter.csv) also gives the minimum fraction of unmeasured original bytes that would have to be eliminated merely to fit the 225 MB wire allowance after the eight known files have been encoded. This necessary condition ignores all other costs, including framing on the unmeasured files.

## Three resources

One processor prepares files, one wire serializes them, and a second processor recovers them. The modeled sender may prepare a new object as soon as the preceding send starts. There can be only one prepared object waiting, and no more than two objects may be sent without completed recovery. The [integer recurrence](../../tools/cadence_model.py) uses the following order.

1. Begin preparation no earlier than the file release and the preceding send start.
2. Begin sending when the file is prepared, the wire is free, and the receiver has finished the file two positions back.
3. Start recovery when all bytes have arrived and the previous recovery has finished.

The direct comparator sends the original lengths with **zero extra CPU, framing or acknowledgement cost**. A serial alternative does all preparation, transfer and recovery for each object before proceeding. The lower limit on time for the fixed work is at least the largest of the total sender, wire and recipient demands. This bound ignores release delays. The model includes neither wide-area latency nor operating-system interference. In particular it cannot guarantee a production queue will achieve the calculated rate.

The primary case releases all files at zero, orders by filename, and gives each quarter 900 seconds independently. A finish at exactly 900 seconds succeeds. Continuous [four-quarter schedules](continuous.csv) allow work left over at the next close to carry forward. The first release is at time zero and the last batch is due by 3,600 seconds. The eight sampled dates are disjoint. They do not form a continuous day.

Two delayed-release alternatives use the provider’s nominal two minutes after each quarter close and the recorded UTC object modification timestamps respectively. Negative timestamp differences are floored to zero. Release order is chronological, with stable filename order within each quarter. A timestamp after a deadline would preclude that arrival even with instantaneous processing and transfer **if that timestamp were a required wait**. [S3 timestamps](https://docs.aws.amazon.com/AmazonS3/latest/userguide/UsingMetadata.html) can reflect later replacement, or multipart initiation before completion. They cannot establish first usable arrival.

## Decision and uncertainty

The primary result is at most a promising pilot. All four criteria must pass.

- At least 30 of 32 isolated quarters finish within 900 seconds on the archived route.
- At most 16 of 32 finish on the raw route.
- Aggregate application bytes including usual framing fall by at least 35%.
- On every date, the sum of the four isolated archived completion times remains strictly below 3,600 seconds after simultaneously increasing payload bytes and both CPU demands by 25%. Each quantity rounds up separately. Framing stays fixed.

A missed gate means STOP. Missing measurement identities or incomplete evidence prevent an evaluable decision. The delayed and other-speed scenarios cannot change that verdict.

For each date, resample eight station codes from eight with replacement, preserving their four quarters together. Keep the actual 256 measurements fixed. Refit **only the projection for other objects** in each draw. The 8⁸ ordered samples on each date collapse to 6,435 distinct multiplicity vectors. Each has weight 8! divided by the product of the eight multiplicity factorials. Enumerate the lot, retaining exact 2.5% and 97.5% completion-time quantiles for each quarter. Convolving the eight hour-level count distributions yields all 8⁶⁴ combinations of independent within-date draws. Neither dates nor missing station names are resampled. The [Node audit](../../tools/cadence_audit.cjs) uses a separate enumeration and checks all 51,480 weighted vectors.

This quantifies sensitivity to the observed station mix. It cannot cover a systematically different unobserved population. The original selection required four named quarters and excluded previously probed station codes. The full directory can include other conventions or sites. Commissioning a mirror on this evidence alone would require assuming that the unmeasured files have similar costs and behavior.

## Replay

The following checks need the archived metadata and measurements only. The Python and Node enumerations can each take several minutes on a slower processor.

```sh
python tools/cadence_inventory.py --check
python -m unittest tests.test_cadence
python tools/cadence_analysis.py --check --australia studies/australia
node tools/cadence_audit.cjs
```

If the Australian measurement receipts are in a different checkout, supply that path to `--australia`. Omitting the flag when those receipts are absent still checks the model against the embedded projection basis and reports the limitation. With the original listing page cache, `python tools/cadence_inventory.py --check --pages PATH` independently extracts every byte count and timestamp from the pinned XML. Those pages are unnecessary for the default replay and new provider requests would retrieve a later inventory.

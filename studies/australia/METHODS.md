# Australian backfill and five-minute clocks

## Two independent decisions

The [plan](plan.json) asks whether it is worth preparing and verifying an exact second copy of **completed** Australian gzip observations for an expensive link. It separately asks whether a gateway that already holds each file at quarter close could deliver it within five minutes of the final qualifying observation. The batch comparison uses installed software and charges a 256-byte envelope per archived file. The shorter deadline model uses 1,024 bytes and a slower sender. The timing assumptions and gates differ. A result on one cannot promote the other.

[Geoscience Australia](https://www.ga.gov.au/scientific-topics/positioning-navigation/positioning-australia/geodesy/gnss-networks/data-and-site-logs) provides the data under the Creative Commons Attribution 3.0 Australia licence. Its [catalogue](https://data.gnss.ga.gov.au/docs/home/gnss-data.html) lists 15-minute, one-second observations for a subset of stations. We use the public [S3 index](https://data.gnss.ga.gov.au/docs/rinex-file-s3/v1.0/s3-access.html) for observation-only assignments. Obtain originals directly from the provider. This study includes names, timestamps, lengths and verification receipts without station files. Public high-rate retention is generally one year, so a later exact download may be unavailable.

## Names before lengths and timing

The [lock](plan.lock.json) at `b3f9c28` on 20 December 2026 at 23:57:19 UTC preceded requests for all eight hours. An earlier directory feasibility check touched a different hour on day 350. The [exclusion list](excluded.json) contains 1,664 previously assigned, acquired or prefix-probed station codes and 205 dates. A directory name alone was insufficient to classify a station as previously probed.

The [selector](../../tools/australia_select.py) chose the lowest fixed digest within each successive 42-day range after exclusions, starting from day 12 of 2026. A candidate needs a complete hour with minutes 00, 15, 30 and 45, a common Australian station identifier and the same source letter. If multiple prefixes qualify, the lowest fixed rank is retained. The most constrained dates are filled first. A matching algorithm can reassign earlier positions so long as every date receives eight distinct sites and no site is reused.

| Day of 2026 | Hour UTC | Listed Australian observation names | Eligible complete codes before matching | Assigned files |
|---|---:|---:|---:|---:|
| 040 | 00 | 1,211 | 101 | 32 |
| 054 | 13 | 1,201 | 100 | 32 |
| 124 | 06 | 1,229 | 104 | 32 |
| 145 | 19 | 1,215 | 103 | 32 |
| 181 | 03 | 1,219 | 106 | 32 |
| 252 | 16 | 1,232 | 107 | 32 |
| 269 | 09 | 1,225 | 107 | 32 |
| 347 | 22 | 1,224 | 107 | 32 |
| **Total** | | **9,756** | | **256** |

The [16 listing receipts](listings.json) cost 3,906,806 bytes from 23:59:03 through 23:59:34 UTC. A [names-only inventory](inventory.json) was the sole source of eligible records. Python and the [independent Node selector](../../tools/australia_selection.cjs) agreed on all [256 exact URLs](selection.json), pinned at `98b0e5e`. Only then, on 21 December at 00:00:11 UTC, were [sizes and UTC timestamps](stamps.json) extracted for the chosen observations. These fields had no role in assignment.

The [acquisition ledger](acquisition.json) records 256 admissions in 256 requests from 00:01:16 to 00:06:46 UTC. Every downloaded length matched its listing. The original gzip and CRX identities were distinct from each other within their respective sets and from the 2,318 earlier admitted observations. The [manifest](inputs.json) was fixed at `fdf95e2`. Total response bodies were 262,504,896 bytes for observations, or 266,411,702 bytes including metadata, under the 550,000,000-byte study cap. Combined response bodies were 794,342,560 bytes across the French confirmation, Brazilian study, metadata diagnostic and this trial, under 1.5 GB.

All chosen filenames are marked S, indicating stream-derived observations in the [RINEX naming convention](https://files.igs.org/pub/data/format/rinex305.pdf). Conversion could occur centrally. A completed file might never be present on a remote station’s side of an uplink. Header labels cover 36 TRIMBLE ALLOY, 19 SEPT POLARX5, five LEICA GR50, three LEICA GR30 and one TRIMBLE NETR9 site. A difference by label can reflect station, date, template or product differences. These are associations.

## What was measured

The [driver](../../tools/australia_compare.py) and [analysis](../../tools/australia_analysis.py) were frozen at `dc81418` before scoring. The Linux timing uses the [same trusted local packages](../quarter/METHODS.md) and four installations as the French comparison, with independent senders and receivers for old and opt-in writers. The release ABI 3 regression is separate. Mode 129 is fixed. Each observation cycles through old exact, opt-in exact and CRX-only in a deterministic order. Encoding, verification, receiver recovery and extraction are measured separately. The complete original must be recoverable on both exact routes. Every route must yield the correct CRX payload. We also check the previous default and reject any unexpected legacy change. A new recipe 8 requires an updated receiver, including for extraction.

The [cross-platform schedule](../../tools/australia_exchange.py) covers the first admitted quarter per station plus the first example of each exact recipe missed by that rule. Windows creates each triple. Linux and Node/WebAssembly recover and regenerate them. There are also 19 previously published French control triples. These checks supply no additional statistical units.

## Installed batch

Direct transfer pays only for the published gzip lengths. It incurs zero custom framing, verification or decode cost. The [batch model](../../tools/relay_model.py) compares serial completion time at decimal 0.5, 1, 2, 5, 20 and 100 Mb/s. Archive bytes include any literal expansion. Add a 256-byte envelope per file. A one-off transfer pays measured single-core encode, separate sender verification and receiver recovery CPU. A previously verified copy pays only recipient recovery. No sender work is erased from the cost of making a cache. The separate break-even calculation gives the minimum number of repeated sequential uses needed to recover initial processing. Both endpoints already possess trusted, compatible installations.

The primary batch decision requires at least 40% total archive saving before framing, at least 10% time saved for one-off transfers at 1 Mb/s and prepared transfers at 5 Mb/s, a positive gain on at least seven of eight dates at each rate and a positive lower percentile for each time gain. Raw and packed costs appear separately, along with a wall-time sensitivity, exact legacy comparison, per-date results and individual site results.

## Conditional deadlines

The [IGS guidance](https://igs.git-pages.gfz-potsdam.de/igs-cors-guidelines/en/data/recording/) encourages high-rate files within five minutes of the last recorded observation. This calculation covers observations only, without navigation, prior backlog or competing traffic. It uses CRX2RNX 4.1.0 and the [same epoch rules](../../tools/window_epochs.py) as France. Intervals use integer tenths of a microsecond in the file time system. A complete grid means 900 epochs at the expected offsets. It does not certify observation quality.

The 16.5 kb/s application rate is 75% of a 22 kb/s theoretical IP uplink ceiling in a [remote telemetry study](https://gi.copernicus.org/articles/15/75/2026/). That study describes operational constraints and used another transport. The hypothetical sender here takes five times the measured Linux CPU for encoding and verification. The receiver takes the measured decode CPU. Direct transfer pays no processing. The CRX-only route also pays five times sender gunzip. Charge 1,024 bytes on archived transfers and a common 15-second reserve, plus the time between the last valid epoch and nominal close. Processing and transfer are serial. A finish at exactly 300 seconds counts. Missing products or invalid clocks count as misses.

The distinct service decision requires at least 95% of all assignments on time, an improvement over direct of at least 20 percentage points, a positive lower percentile for that improvement and 40% or greater archive saving. The [model](../../tools/australia_model.py) also varies link rate, sender cost and a common extra delay of 60 or 120 seconds. The provider’s [high-rate timetable](https://www.ga.gov.au/scientific-topics/positioning-navigation/positioning-australia/geodesy/gnss-networks/data-and-site-logs) indicates a nominal two-minute interval after UTC quarter close.

A separate scenario adds the positive part of each recorded UTC object modification timestamp minus the nominal UTC close implied by its filename. Sensitivities shift the difference by 30 seconds in each direction before clipping at zero. [S3 Last-Modified semantics](https://docs.aws.amazon.com/AmazonS3/latest/userguide/UsingMetadata.html) allow an object to be replaced after earlier publication and a multipart creation time to precede completion. These archival fields cannot establish first usable arrival. The zero-cost ceiling retains only the last-epoch age and assumed wait. If those alone exceed 300 seconds, no transfer or compression improvement can rescue that deadline **under the stated wait assumption**.

## Evidence and reproduction

Both decisions require 248 eligible observations, at least 30 per date and at least 60 sites with three admissions. For each of 10,000 nested draws, sample eight dates with replacement, then eight sites within each sampled date, retaining all four quarters per site. The seed is 20261226. Percentile intervals describe this restricted design. Eight dates cannot establish performance in every season. Independent [Node arithmetic](../../tools/australia_audit.cjs) reconstructs the clock differences, the installed transfers and the actual resampling sequence, including packet sizes and strict gate boundaries.

The following offline checks use the archived evidence. They need no acquired station files or native software.

```sh
python tools/australia_select.py --check
node tools/australia_selection.cjs
python tools/australia_refetch.py
python -m unittest tests.test_australia_names tests.test_australia_model
python tools/australia_analysis.py --check
node tools/australia_audit.cjs
```

For separate measurements use the historical branch at the revision containing these methods. Build the two trusted native packages, Windows and WebAssembly engines as in the [French reproduction guide](../quarter/REPRODUCE.md). In a clean cache, optional `python tools/australia_refetch.py --download` requests only the pinned objects, with no substitutes. To check a populated cache use `python tools/australia_fetch.py --offline`. Run the scoring and exchange commands in the [plan](plan.json), then `python tools/australia_analysis.py --out PATH` for fresh timing results. The reference CPU numbers are reproducible from the archived measurements. A later host or load can change measured time.

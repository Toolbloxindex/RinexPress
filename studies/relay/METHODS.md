# Which files and whose time count

A distributor already holds high-rate observation downloads and wants to supply a verified second copy. This [registered pilot](plan.json) asks when sending a smaller reversible representation can save total time after counting work on both computers. It does not measure a new receiver, a radio link or an archive operator’s actual distribution costs.

## Public inventory

The [IGN RGP data service](https://rgp.ign.fr/DONNEES/serveurs.php) offers [high-rate observations](https://rgp.ign.fr/DONNEES/type.php). [IGS data products](https://www.igs.org/data/) provide context for this cadence. The [inventory](inventory.json) covers matching `15M_01S_MO.crx.gz` downloads in eight public day directories in autumn 2026. A calendar bit records whether a station has a particular quarter-hour. The script keeps all off-grid names and checks that expanding the calendars reproduces the full sorted filename hash.

| Day of 2026 | Sites | Files | Nominal GB | Selected UTC hours |
|---|---:|---:|---:|---|
| 293 | 75 | 7,014 | 4.79 | 00 and 12 |
| 300 | 102 | 9,445 | 6.25 | 03 and 15 |
| 313 | 104 | 9,830 | 6.47 | 06 and 18 |
| 323 | 131 | 12,334 | 8.04 | 09 and 21 |
| 330 | 130 | 12,305 | 7.92 | 01 and 13 |
| 339 | 132 | 12,630 | 8.14 | 04 and 16 |
| 346 | 134 | 12,779 | 8.38 | 07 and 19 |
| 351 | 133 | 12,605 | 8.14 | 10 and 22 |

The total is 88,942 filenames and a nominal 58.12 decimal GB. The [parser](../../tools/relay_select.py) treats K, M and G suffixes as binary multiples and allows one displayed digit of error in either direction. That convention gives 57.53–58.71 GB. These are size-label estimates. Only selected files were downloaded. Variations in availability can change apparent day totals. This inventory is not an annual volume estimate.

The first directory raised a parser error on two unusual start times. Before selection, commit `62465b3` allowed those names into the inventory while retaining the fixed schedule for selection. All eight directories together have three off-grid files. Both the failed read and later repeat are included in the acquisition notes.

## Sampling and limitations

The plan was fixed in `2f284df`. Salted hashes select eight previously unseen station codes per date with both complete hours. The [selection](selection.json) at `b0e2264` excludes 1,571 earlier codes, including prefix-only probes. Four quarters per hour give 512 files on 64 distinct codes. A ninth code on four alternate dates supplied a separate [16-file transfer sample](loopback.json). These reserved files never enter the 512-file comparison, even though their earlier measurements informed questions for later demonstrations. The original and CRX [identities](inputs.json) were frozen in `0260e1f`. All 528 source and CRX digests are distinct from each other within each product and from the 926 prior inputs checked.

The main panel has 45 TRIMBLE ALLOY, 16 TRIMBLE NETR9 and one each TRIMBLE NETR8, TRIMBLE SPS855 and LEICA GR25. The 43 codes labeled S are all TRIMBLE ALLOY. The other 21 carry R. [Source conventions](https://epncb.oma.be/_documentation/guidelines/guidelines_station_operationalcentre.pdf#page=18) distinguish stream-generated and receiver products. Sensor hardware, generation path and file layout cannot be treated as independent causes here.

The [size audit](sample_size.json) shows that the 512 sampled downloads average 590,423 bytes, 9.65% below the nominal 653,467 over the full inventory. The study deliberately selects stations publishing both hours, gives each date equal weight and excludes prior codes. The [day projections](../../tools/relay_model.py) scale each day’s measured archive sizes and processing times by that day’s nominal byte volume, using the actual listed file count for framing. They assume the sample ratios and work per byte extend to unsampled records. The size audit makes this assumption questionable. Treat them as conditional examples.

## Products, receiver and costs

The [timing code](../../tools/relay_bench.py) and [serial analysis](../../tools/relay_analysis.py) were fixed at `dd86d50`. Each record ran on a single Linux logical processor, with two disjoint queues on a shared host. All timed stages include local reads, writes where applicable and child CPU. Source and CRX identities are checked before measurement. The test verifies a fresh decoded output at the sender and separately times the recipient decoding from the stored bytes. Reading back the recipient output for the final test check is outside the decode interval. Cold setup is the median of three local unpack, hash, load and import operations.

- **Full gzip recovery** uses mode 129 and v0.5 exact gzip writers. Verification requires the original download and separate recovery of the identical CRX text. The direct alternative sends the existing file with no extra work. Payload-only extraction from the proposed full archive is also measured separately.
- **CRX only** compares the same mode on text, XZ 6 and Zstandard 19. All three charge the sender’s gunzip cost. Direct delivery of the original file charges one gunzip at the receiver to recover the CRX.
- **Observations only** use default [SRNX](https://github.com/entrope/srnx/tree/073cfefda0690195229fc6520d083b8011623e0f) followed by Zstandard 19. Verify both coded and decoded observations against the same input and require exact restoration of the SRNX stream itself. Timed encoding includes gunzip, a successful conversion if needed, and both stages. Verification includes decompression, SRNX decoding and observation checks. The recipient cost adds the two decoded stages on the identical SRNX bytes. Failed reader attempts are excluded from those stage sums. In the timing table the direct comparison for this method is the bare download, with no charge for converting it to observations.

The independent client runs the [local Linux package](../../tools/relay_package.py), 3,354,701 bytes. It contains four Python sources, two C shared objects and four Go helpers. Every installed member is checked against its original digest. The client needs a compatible preexisting runtime. The [packet demonstration](../native-link/RUNTIME.md) charges an additional 7,762 bytes for its packet command. The primary model uses the library interface and charges 256 extra framing bytes per RinexPress file. The primary receiver is a trusted local installation. No software is downloaded from an untrusted sender. Alternatives receive the benefit of preinstalled software and no extra framing.

## Serial model

For a link of *r* decimal Mbit/s, wire time in seconds is 8 times the transmitted bytes divided by 1,000,000 times *r*. Add sender work, setup when required and recipient work to that duration. The cold scenario charges one complete software package per batch, while the installed scenario charges zero software bytes or setup time. A one-off sender pays for encoding and verification. A cache assumes those steps are already complete. The break-even rate uses the saved wire bytes divided by the additional processing time with units converted to Mbit/s. A cold batch larger than the direct originals receives no positive crossover.

The primary [gates](plan.json) require 40% total exact archive reduction and at least 10% serial time saved under each of two conditions. The first is a one-off copy at 1 Mbit/s. The second uses cached archives at 5 Mbit/s. Both have a cold client. Each must have a positive lower percentile for the gain and win on at least seven isolated dates after charging a distinct cold installation for each. Ten thousand draws, seed 20261222, resample dates and sites within each date and keep the eight files at each sampled station together. This describes sample sensitivity. Neither network performance nor other machines are resampled.

A separate [file overlap calculation](../../tools/relay_pipeline.py) at `398eed4` permits parallel work at the sender, on the wire and at the receiver. A file can leave only after verification. The next encoded file waits for a free link. The link waits for a free decoder to hand off a completed file. The model also partitions the main sample into 32 disjoint four-site, 16-file examples. Deploying such overlap would require a suitable framing and release protocol. The physical packet demonstrations process an entire packet separately.

See [replay instructions](REPRODUCE.md) for all measurements and the [single-station model](../window/METHODS.md) for a different use of the same observations.

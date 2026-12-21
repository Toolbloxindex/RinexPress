# When can the link open and still deliver the original file?

The [completed-file trial](../quarter/) assumed the producing computer could access a finished quarter-hour file at the end of recording. A gateway forwarding saved observations must often work that way. A station sending a live feed might already have sent most of the data by then. That difference matters more than a compressor comparison if an unmodified file can make the deadline.

This [locked engineering pilot](plan.json) asks how much access *before* quarter close a producer would need. It reuses all 528 previously measured fresh French files across eleven codes and two dates. They were already known to support the 128 KiB writer. No new observations or independent stations enter this test. A deadline of five minutes after the last recorded observation is a design scenario. [IGN RGP](https://rgp.ign.fr/DONNEES/serveurs.php) makes the observation products available. We did not observe the station making these files, any live epochs, publication times, or a radio transfer.

## Which system does this represent?

* A **completed download** starts transmission only when the whole original is available. The comparison preserves the original study's direct transfer and verified opt-in archive. The first charges the original byte count and no preparation or decoding. The second charges 1,024 additional bytes and its recorded preparation, verification and reconstruction times. Both endpoints already have the required software. Neither path earns credit for pre-close transmission.
* A **live station** might send measurements independent of these files. The [IGS recording guidance](https://igs.git-pages.gfz-potsdam.de/igs-cors-guidelines/en/data/recording/) and [EUREF real-time policy](https://epncb.oma.be/_documentation/guidelines/EPNRT_WhitePaper.pdf#page=8) describe the broader setting. This experiment contains no RTCM traffic or field measurements. An ordinary real-time feed need not reproduce the archived CRX formatting, satellite ordering or gzip bytes.
* An **early file producer** can exploit this pilot only to the extent it already knows final CRX bytes as measurements arrive. The three early routes below make different header assumptions. All require a stable body. [RINEX naming conventions](https://files.igs.org/pub/data/format/rinex305.pdf) distinguish receiver-generated R products and stream-derived S products. An S file may originate at a processing facility downstream of the bottleneck. A source letter alone establishes neither location nor timing. A delayed or changing producer cannot count inaccessible bytes.

## What was replayed

The [replayer](../../tools/early_compare.py) reads the original source and its CRX payload, verifies both SHA-256 identities, applies the CRINEX 3 epoch line edits and records the last byte of each epoch. A compressed timestamp is interpreted on the assigned quarter's clock. Only strictly increasing in-quarter epochs with observations and flag 0 or 1 qualify. The first and last times, count and complete-grid status must agree with the prior independent CRX2RNX expansion. Unsupported clocks count as misses.

The fixed [128 KiB writer](../gzip128/) uses level 6 DEFLATE, a 32 KiB dictionary for every subsequent block, and byte alignment between blocks. The [pigz source](https://github.com/madler/pigz/blob/v2.8/pigz.c) and [DEFLATE specification](https://www.rfc-editor.org/rfc/rfc1951) help explain such a layout. Exact agreement with this local writer does not identify a producer's software. Each nonterminal slice waits until the first following source byte exists. The last slice waits for close. Empty or incomplete observations never advance an assumed clock.

| Route | Early data | What waits for close |
|---|---|---|
| Known headers | The actual gzip prefix, attached to the first block, and every eligible complete DEFLATE block in order | Last block, gzip trailer and final identity checks |
| Held headers, primary | Complete DEFLATE blocks whose data and dictionary lie wholly after a CRX header of stable length | The gzip prefix, every block depending on CRX header bytes, the last block and trailer |
| Unknown header length | Independently zlib-compressed 128 KiB slices starting at the first CRX body byte | Exact gzip and CRX headers and final body slice. The receiver re-creates the entire gzip with the fixed writer |

The held route sends later independent blocks first, so it requires a receiver that can reorder them. The third route needs the compatible writer at the receiver. Neither is simply a stock streaming gzip download. Every transmitted block is physically assembled and checked with 64 bytes of framing. The final block also carries a 1,024-byte verification record. It includes the source and CRX checksums, available only at finalization. Corruption, duplication, reordering on the link or a changed identity triggers rejection. Reassembly must produce both exact byte strings and an independent gzip inflation must agree.

## Timing arithmetic

Each route is measured separately in a rotating order on one Linux CPU. The model multiplies each local producer job's process time by five. That charge includes compression, frame construction and digests. The original source and raw observation series serve as input. Source acquisition, generating CRX from measurements, fixing the late headers and manufacturing an independent source copy for reference are outside the measured job. A producer would need those inputs and final identities on time. Receiver process time is charged once after the final transmitted byte. Every route includes another 15 seconds of reserve. A stable link, unbounded local storage for a single quarter, one uninterrupted opening, and no competing traffic are assumed.

The [scheduler](../../tools/early_model.py) processes ready blocks serially and lets the link operate while more bytes are captured and prepared. For each block, producer start is the later of availability and preceding producer finish. Link start is the latest of the chosen opening instant, that producer finish and preceding link finish. Every wire time rounds upward to a nanosecond. Further sensitivity checks delay each epoch by 30 or 60 seconds. A close-only block always waits until both close and its necessary epochs. Header completion by close remains an assumption.

Openings run from the start of recording to quarter close. The earliest useful completion comes from opening at the start. If this misses the target, an earlier opening offers no remedy. Otherwise the latest feasible opening is the target less total wire time, receiver time and reserve. The [independent Node reader](../../tools/early_audit.cjs) locates the same boundary by forward replay and binary search to a nanosecond. It also checks all 270 counts over three producer routes, five rates, three epoch lags and six openings. These overlapping scenarios provide zero independent confirmation.

The main challenge asks whether a link at 16.5 decimal kb/s available from 120 seconds before close can deliver at least 502 of 528 originals on time in the held-header case and at least 44 of 48 for each of nine of the eleven codes. At least 510 valid comparisons are required, covering all stations and at least 240 files on each day. Earlier service decisions are fixed. More link time can solve a delivery deadline while still costing extra data, airtime and power. This design does not measure station energy use.

## Offline verification

Run in the frozen source-window worktree with Python 3.12 or newer and Node 22. The first two commands use only generated fixtures. The last two read recorded measurements and the original published French study receipts.

```sh
python -m unittest tests.test_early tests.test_early_panel
node tools/early_audit.cjs --self-test
python tools/early_analysis.py --check --check-source
node tools/early_audit.cjs
```

A fresh timing replay requires a separate study checkout with no prior early receipts, Linux and the original privately cached IGN files. Keep those data outside the repository. Use a single pinned processor and do not replace the original receipts with new timings.

```sh
taskset -c 6 python3 -u tools/early_compare.py --input ../RinexQuarter/cache/quarter
python3 tools/early_analysis.py --check-source
```

Clock and process measurements depend on host and library versions. Replaying a different writer is a distinct experiment.

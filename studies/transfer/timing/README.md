# Single-worker repeat

This repeat used the same Linux machine and unchanged executable digests. It scheduled one worker and the two fixed offsets 0 and 5 in each block of eight primary stations. The process took 233.2 seconds. Repeating the encoder produced the same archived hashes on all 24 records and the same verification statuses and file sizes for both SRNX presets. DUBI failed the reference on both runs, leaving 23 speed comparisons.

| Text operation | Median CPU seconds per file | Median wall MB/s of CRX |
|---|---:|---:|
| RinexPress encode | 0.415 | 22.54 |
| SRNX scan (both margins off) encode | 2.481 | 3.93 |
| RinexPress decode | 0.457 | 23.72 |
| SRNX scan (both margins off) decode | 0.157 | 53.58 |

The numerators here are always the expanded CRX bytes, which makes the throughput figures comparable even though the decoded products differ. SRNX returns RINEX observations, and RinexPress returns the original Compact RINEX byte stream. Extracting observations from CRX takes another step. Recreating the outer gzip file also costs an extra encoding pass where a recipe is available. The host was shared and some wall durations were noisy. Treat throughput as a workload estimate.

From the repository root, `python tools/repeat_check.py` recomputes these figures. In the v0.2 build, `python3 tools/compare.py --timing` followed by `python3 tools/repeat_check.py --save` generates new timing records.

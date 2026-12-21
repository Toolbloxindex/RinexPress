# A verified writer hint cut batch delivery time at 8 Mb/s

**PROMISING for three fixed batches on a local link.** Reusing the last successful gzip writer reduced sender CPU time by **31.97–55.61%** and the complete 16-file delivery time by **27.24–35.78% versus direct transfer**. All 96 hinted file deliveries used the same bytes as the ordinary release packer. All 480 deliveries across the five paths restored the exact original downloads.

There is a clear cost to starting. **The first file arrived later than direct in every comparison.** Every timed batch also happened to use one writer throughout. In a separate alternating-writer check, every hint failed and required a full retry. When the first file matters, or the recipient's software is unknown, the original remains the straightforward choice.

This was a native research pipeline on two logical processors, with both endpoints already provisioned. The [earlier measurements](../flow/README.md) informed the choice of 8 Mb/s. All 48 files were reused, with **zero new independent observations**. These measurements do not establish browser, Node, field or live service speeds.

## Which transfers were faster?

Each cell gives the two mirrored runs in seconds. The clock starts before the first source read and ends when the final verified acknowledgement reaches the sender. Each path covers the same original files, digest checks, disk read-back and receipts. See the [locked protocol](plan.lock.json), [methods](METHODS.md), [fixed inputs](inputs.json) and [time and volume table](by_transfer.csv).

| Batch | Direct | Ordinary release | Hinted | Plain Zstd 3 | Plain Zstd 9 |
|---|---:|---:|---:|---:|---:|
| FR · French classic writer | 10.739 / 10.733 | 13.410 / 12.845 | **7.814 / 7.710** | 10.762 / 10.768 | 11.515 / 11.480 |
| AU · Australian zlib writer | 16.797 / 16.795 | 14.280 / 14.308 | **10.787 / 10.833** | 16.849 / 16.856 | 17.479 / 17.445 |
| FX · French 128 KiB writer | 10.278 / 10.284 | 14.390 / 13.661 | **6.731 / 6.737** | 10.314 / 10.310 | 10.945 / 11.005 |

The ordinary release lost to direct on both French batches and beat direct in Australia. A hint changed that decision on both French batches. Even against an ideal direct path charging only the unframed original byte count and no processing time, the smallest hinted gain was 26.90%.

| Batch | Seconds saved vs direct | vs release | vs plain 3 | vs plain 9 | Sender CPU reduction vs release |
|---|---:|---:|---:|---:|---:|
| FR | 2.926 / 3.023 | 5.596 / 5.135 | 2.949 / 3.058 | 3.701 / 3.770 | 44.09% / 43.10% |
| AU | 6.010 / 5.962 | 3.493 / 3.475 | 6.062 / 6.023 | 6.692 / 6.612 | 33.18% / 31.97% |
| FX | 3.547 / 3.547 | 7.658 / 6.923 | 3.583 / 3.573 | 4.213 / 4.267 | 55.61% / 53.25% |

The [registered decision](summary.json) required at least 20% lower sender CPU than the release, identical output, no elapsed regression over 2% against the release, and at least 10% less time than direct and each simpler rival. All six batch-round comparisons passed every condition. No incomplete or invalid transfer was omitted.

## Why this worked and where it fails

All archived objects use the same release decoder. A new batch starts without a hint. After a successful exact check, the [sender](../../tools/dispatch_codec.py) remembers one writer kind and level. It builds a provisional ordinary archive for the next file and runs a complete local decode before allowing transmission. A mismatched writer triggers full release discovery and another check. No station-specific writer table, prepared archive or prior timing result informs the sender. The 128 KiB writer needs prior agreement on recipe 8.

| Batch | Direct wire B | Release and hinted wire B | Plain 9 wire B | Hinted sender CPU s | Hinted receiver CPU s |
|---|---:|---:|---:|---:|---:|
| FR | 10,691,014 | 4,823,238 | 10,410,680 | 6.857 / 6.765 | 5.071 / 5.099 |
| AU | 16,744,911 | 7,809,598 | 16,270,891 | 8.593 / 8.811 | 6.444 / 6.449 |
| FX | 10,237,585 | 4,566,246 | 9,972,694 | 6.039 / 6.024 | 4.223 / 4.175 |

Wire totals include 120 bytes per file for framing and acknowledgement. Plain Zstandard used untransformed Compact RINEX plus enough information to recover the exact gzip. Level 3 could never save bytes here, so all 96 deliveries skipped writer discovery and sent the original. Level 9 saved only 2.59–2.83% on wire volume. Even with the same hint opportunity, level 9 lost on elapsed time. The ordinary and hinted archive paths saved 53.36–55.40% on wire volume.

Across the six hinted transfers, sender CPU totaled 43.090 s and recipient CPU 31.461 s, with 50.612 s of elapsed time. Direct used only 0.986 s of sender CPU and 1.195 s of recipient CPU, with 75.627 s elapsed. The hinted sender used 79.66–89.72% of its assigned processor in each transfer, the recipient 59.54–66.13%. Their work overlaps. Sender CPU remained the largest stage demand throughout. Trading this much processing for less waiting is unattractive when processor time is scarce.

- **First files.** PARD, LETH and ALU2 took 1.452–1.745 s to become available with hints versus 0.686–1.058 s direct. Against direct and plain 3, completed prefixes ending at FR IDs 64–66, AU IDs 0 and 3, or FX IDs 0–2 lagged in both rounds. Each first file also had greater individual latency.
- **Other slow cases.** Against release, FR ID 64 lagged in round two and FX ID 0 in both. AU IDs 160 and 163 had longer individual service latency in round one, despite earlier batch-prefix completion. The [per-file table](by_file.csv) and [paired lists](summary.json) retain the distinctions.
- **Changing writers.** The timed path had six cold discoveries and 90 successful hints. To reverse that favorable condition, the [prespecified control](switches.json) alternated the writers in three separate eight-file sequences, resetting state each time. It rejected 21 of 21 attempted hints. All 24 ordinary retries or cold starts reproduced the expected bytes. This control measured correctness only. No time advantage is claimed for a changing mixture.

## Integrity, pacing and cost

The [software and input identities](start.json) and [end marker](end.json) cover 04:15:13.035–04:21:34.670 UTC on 21 December 2026. The schedule took 381.636 s inside Linux and 382.269 s including host monitoring. The 30 active transfer clocks summed to 364.859 s, with 257.348 CPU seconds across both sides. The separate alternating control took 40.873 s including launch and 39.929 CPU seconds. No observations were acquired for this test.

- The [30 complete receipts](runs.jsonl) cover 376,677,500 verified original bytes and 292,798,898 paced bytes across all repeated paths. Every repeat matched. Each transfer's summed pacing time was 1.00015–1.00212 times the target, inside the registered 0.99–1.15 interval. None of the 14,890 writes finished more than one 20 ms slot late. The maximum recorded lag was 14.529 ms.
- The [191 host samples](windows.json) averaged 28.38% across 12 logical processors and peaked at 73.18%. Available memory stayed above 10.81 GB. Guest counters attributed about 17.77 and 9.35 additional busy seconds to the sender and recipient processors beyond the measured jobs. Virtual CPU mapping, scheduling, cache reuse and system work limit precision.
- We requested a quiet interval. The same computer and underlying storage served both endpoints. These are repeated measurements under controlled pacing. No propagation delay, packet loss, network encryption, recipient installation, interpreter startup or prior publishing delay is covered.

The [reproduction guide](METHODS.md) gives offline Python and independent Node checks. The study uses existing [IGN RGP](https://rgp.ign.fr/DONNEES/serveurs.php) and [Geoscience Australia](https://www.ga.gov.au/scientific-topics/positioning-navigation/positioning-australia/geodesy/gnss-networks/data-and-site-logs) products. Geoscience Australia data are credited under Creative Commons Attribution 3.0 Australia. The records contain measurements and identities only. Consult providers for originals and usage terms.

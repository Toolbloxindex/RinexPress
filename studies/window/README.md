# Would a single station meet a five-minute deadline?

**Stop for original gzip delivery.** On a modeled preinstalled 16.5 kb/s path, 469 of 512 quarter-hours would arrive in time, versus 263 sent directly. That raises the on-time fraction from 51.37% to **91.60%**, a gain of 40.23 percentage points. The registered service level was 95%. It required at least 487 on-time deliveries. The model falls 18 short.

This uses the [same public files](../relay/) and their measured compression times. It adds no independent sites. The [IGS guidance](https://igs.git-pages.gfz-potsdam.de/igs-cors-guidelines/en/data/recording/) encourages prompt high-rate observation and navigation files where applicable. This trial uses observation files alone, timed from their last observation. It measures neither station delays nor real network performance. The [methods](METHODS.md) explain the assumptions, [plan](plan.json) the locked conditions, [summary](summary.json) the results and [arrival table](arrivals.json) every file-level calculation.

## What determined success

The model charges both routes for the age of the final epoch and 15 seconds of other delay. The exact archive adds five times the measured sender CPU for encoding and verification, the measured receiver CPU and 1,024 framing bytes. Communication is serialized with processing, with no competing traffic or previous backlog. Direct transfer gets the original bytes with no custom framing, verification or processing charge.

- All 444 files reproduced with the classic 32K writer meet the deadline. The 68 stored literally meet it 25 times, once fewer than direct. **All 43 misses come from that fallback.** On day 351, every file was stored literally. Only 22 of 64 met the deadline, compared with 23 directly. DHUI at 19:30 on day 346 was the other miss.
- The archive rescues 207 transfers and loses one. BAR2 at 10:00 on day 351 would take 299.60 seconds directly and 301.88 via the exact archive. Using the original when it is smaller can avoid some overhead. A sender still needs time to test for compatibility before the decision.
- For four consecutive quarters at one station, all four arrived within their own deadlines in 111/128 sampled hours, versus 38/128 directly. All eight selected quarters per site succeeded at 55/64 sites versus 7/64 directly. They span two hours twelve hours apart.
- The 168 receiver-generated files rose from 66 to 161 on time. The 344 marked as stream-generated rose from 197 to 308. A stream converted centrally might not be available as a completed file at a remote gateway. The source and receiver groups differ in several ways, so avoid assigning the effect to hardware alone.

Across 10,000 nested date and site resamples, the 95% intervals were 40.04–62.70% for direct, 74.80–100% for exact delivery and 24.61–54.88 percentage points for their difference. The lower limit for the difference was positive and the observed gain exceeded 20 points. Neither passed condition can substitute for the missing service level.

## Rate and interruption sensitivity

| Application rate | Timely direct | Timely exact |
|---:|---:|---:|
| 5.5 kb/s | 4 | 23 |
| 11 kb/s | 19 | 437 |
| 16.5 kb/s | 263 | 469 |
| 22 kb/s | 498 | 512 |
| 44 kb/s | 512 | 512 |
| 128 kb/s | 512 | 512 |

The empirical application rate needed by at least 95% of these files is 21.15 kb/s directly and 17.73 kb/s with the archive. At the primary rate, the 95th percentile arrival time falls from 380.00 to 321.07 seconds. The reference modem’s nominal ceiling of 22 kb/s leaves little allowance for overhead. Actual throughput, power draw and airtime costs would require field measurement.

A one-minute interruption with all earlier progress retained leaves 29 direct and 438 exact arrivals on time, and raises the 95% service rates to 26.81 and 22.52 kb/s. Two minutes leave 16 and 385 successes. A receiver needing the full Linux software over the same slow path misses every deadline. Replacing stage CPU seconds with measured wall seconds leaves 469 on time. Changing the sender factor to 1, 20 and 100 times measured CPU gives 469, 462 and 444 timely exact deliveries.

## Changing the recovery requirement

The smaller CRX-only archive would meet all 512 deadlines at 16.5 kb/s and need 9.93 kb/s to meet 95%. The same text with XZ 6 would meet 406 deadlines and with Zstandard 19 would meet 397. A default SRNX plus Zstandard 19 stack meets 497 of 504 verifiable observation cases. The eight unavailable EXL2 cases are separate. The alternative products would require agreement to accept CRX or equivalent observations in place of the original gzip.

An independent [epoch audit](epochs.json) using CRX2RNX 4.1.0 found every file ending at second 899. Of the 512 files, 510 contained all 900 expected seconds. BOVE and DOCX on day 339 at 16:45 contained 742 and 741 observation epochs respectively. Both still have valid end times. Meeting a delivery deadline does not guarantee complete or usable observations.

The audit ran on one Linux logical processor on 20 December 2026 from 22:28:57.337 to 22:31:08.524 UTC, taking 131.186 seconds elapsed including invocation and 121.051 CPU seconds in the recorded checks. A [separate Node calculation](../../tools/relay_audit.cjs) reproduced all 1,024 primary arrival decisions and verified exact boundary, identity mismatch and missing-time examples. [Replay instructions](../relay/REPRODUCE.md) cover the analysis and the actual epoch checks. No new station downloads or billed resources were used.

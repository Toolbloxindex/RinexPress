# When an ordinary producer can beat a completed archive

**The early-source challenge passed.** Given stable observation bytes, a known header length and access to the link two minutes before quarter close, a producer could deliver the ordinary gzip file on time in **508 of 528** modeled cases. That clears 95% overall and the site requirement. With 145 seconds of advance access, all 528 could meet five minutes from their last observation. A station that already has these bytes and enough airtime may have little need for another archive format to meet that deadline.

The conclusion changes if an operator has only **completed files**. At the same 16.5 kb/s application rate and a hypothetical handoff at quarter close, sending the original directly delivered 285 of 528 on time. The earlier opt-in archive delivered 528, using 55% less wire data than the early producer. Starting later in the publishing chain can invalidate all of these live-service estimates. Waiting for the final packaging clocks on these files leaves only **48** possible successes even with instantaneous transport.

These are separate decisions under different availability assumptions. This is a physical byte reconstruction and a scheduling model on existing [IGN RGP](https://rgp.ign.fr/DONNEES/serveurs.php) records. No live station, radio, public release time or new independent station sample was measured.

## Which route should an operator consider?

| Available material | Earliest action supported by this analysis | Main limitation |
|---|---|---|
| A stable body, known Compact RINEX header length and an active connection | Send complete independent DEFLATE blocks while recording. Hold the prefix and dependent blocks until close. | The receiver must reassemble indexed blocks. A changing body can prevent exact recovery. |
| A stable body but uncertain header length | Send independent compressed body chunks, then the exact prefix. Recreate the original gzip at the receiver. | Requires the compatible writer at the receiver. With a 120-second lead, 501 met the deadline, one below the 502-file requirement. |
| An already finished file on a slow link | Consider the [verified exact archive](../quarter/README.md) from the actual handoff time. | The relay cannot count pre-handoff airtime. The earlier five-minute result assumed immediate availability. |
| A station whose users need live measurements only | Evaluate an existing [real-time distribution route](https://epncb.oma.be/_documentation/guidelines/EPNRT_WhitePaper.pdf#page=8) for that application. | A measurement stream alone need not reproduce the archived file. This experiment measured no such traffic. |

## Physical reconstruction and deadline counts

The [methods](METHODS.md) and [locked plan](plan.json) describe the two dates, eleven sites, three early implementations and exact per-job charges. All 528 source gzip and Compact RINEX byte strings matched earlier identities on all three routes. Each reconstructed gzip independently inflated to the correct compact bytes. All clocks agreed with the independent earlier CRX2RNX expansion. There were 525 complete grids and three partial grids, all retained. With 15 seconds of reserve and the earlier fivefold sender CPU assumption, the following are counts reaching the deadline out of 528. A lead of zero still charges the early protocol's own framing and receiver checks.

| Early producer assumption | Lead 0 s | 30 s | 60 s | 120 s | 300 s | 900 s |
|---|---:|---:|---:|---:|---:|---:|
| All headers known | 281 | 403 | 451 | 508 | 528 | 528 |
| Hold header-dependent blocks, primary | 281 | 403 | 451 | 508 | 528 | 528 |
| Unknown header length | 257 | 389 | 445 | 501 | 528 | 528 |

The primary threshold required 502 on time and at least 44 of 48 at each of at least nine sites. Ten met the site condition. MELS accounted for 18 of 20 misses and HOLA for the other two. All nine other sites met every deadline. HOLA and MELS reached 44 and 25 respectively when header length was unknown. That version's **STOP** remains visible in the [full summary](summary.json). The fixed-header and held-header results were **PROMISING**.

The primary held route reached 251 of 264 on day 352 of 2026 and 257 of 264 on day 353. These were 336 of 336 stream-derived S files and 172 of 192 receiver-derived R files. The indicated receivers were TRIMBLE ALLOY, 412 of 432, and TRIMBLE NETR9, 96 of 96. Effects of site, data volume, generation method and hardware are intertwined. There is no independent receiver comparison here.

### How early must the link open?

The [per-file windows](windows.csv) list the minimum lead for the five-minute deadline and, separately, for equality with each archived arrival. The following lead times in seconds are calculated from the measured byte counts and jobs. Values are rounded for display. Round up for a whole-second operational allowance.

| Target and route | Median rank | 95th percentile | Maximum |
|---|---:|---:|---:|
| Five minutes, held headers | 0.00 | 115.43 | 144.88 |
| Five minutes, unknown header length | 0.41 | 121.19 | 150.83 |
| Match the completed archive, held headers | 151.30 | 206.12 | 221.22 |
| Match the completed archive, unknown length | 155.39 | 212.22 | 227.17 |

At the chosen 120-second lead, the primary producer met its deadline in 508 cases, yet beat or tied the completed archive's arrival in just 54. At a 222-second lead it could beat or tie all 528. The worst primary case, MELS ID 221 at 05:15 on day 352, has an 882,284-byte original. With framing the early path needs 884,524 bytes and 428.86 seconds of wire time. The corresponding completed archive needs 414,579 bytes with framing. The early route would be 24.88 seconds late with a 120-second lead. The archive would arrive in 223.66 seconds from the last observation.

| Route | Total wire bytes | Aggregate occupancy at 16.5 kb/s |
|---|---:|---:|
| Direct originals | 309,457,473 | 41.68 h |
| Completed archive with framing | 140,938,809 | 18.98 h |
| Early held headers with framing | 310,424,833 | 41.81 h |
| Early uncertain header length with framing | 315,007,612 | 42.43 h |

The primary route sends 2.20 times as many bytes as the completed archive. Occupancy sums across individual files and sites. It does not imply those stations shared a radio or could be served simultaneously. These are elapsed channel demands with no energy measurement.

### Dependence on link capacity

Counts below hold the original zero additional readiness lag fixed. All rates are assumed application capacities in decimal kb/s. The first two columns start only at close.

| Rate | Direct complete | Archived complete | Held, 120 s early | Held, 300 s early | Held, 900 s early |
|---:|---:|---:|---:|---:|---:|
| 5.5 | 0 | 48 | 0 | 48 | 456 |
| 11 | 48 | 497 | 194 | 486 | 528 |
| 16.5 | 285 | 528 | 508 | 528 | 528 |
| 22 | 473 | 528 | 528 | 528 | 528 |
| 44 | 528 | 528 | 528 | 528 | 528 |

The model also delays each incoming epoch by 30 or 60 seconds. Neither changes the six primary counts at 16.5 kb/s. At 5.5 kb/s, full-quarter access falls from 456 to 452 and 439 successes. This test assumes the final header is ready at close. The next comparison relaxes that assumption.

## Can early body transmission rescue late packaging?

The [separate bound](FINALIZATION.md) was specified after inspecting the embedded clock evidence and before this replay. It allows each independent job to transmit as early as its assigned epochs permit. Only dependent and final records wait for header completion. The instantaneous ceiling assumes no transmission duration, framing, processing or reserve once the required final information exists. All entries use the original 528 assignments. The two early columns in each pair use 120 and 900 seconds of pre-close access.

| Final information ready | Instant ceiling | Whole direct | Whole archive | Held 120 | Held 900 | Unknown 120 | Unknown 900 |
|---|---:|---:|---:|---:|---:|---:|---:|
| At close | 528 | 285 | 528 | 508 | 528 | 501 | 528 |
| +30 s | 528 | 136 | 528 | 508 | 528 | 501 | 528 |
| +60 s | 528 | 53 | 528 | 508 | 528 | 501 | 528 |
| +120 s | 528 | 19 | 450 | 508 | 528 | 501 | 528 |
| Program UTC in either spelling | 384 | 216 | 384 | 366 | 384 | 361 | 384 |
| Compact conversion minute as if UTC | 48 | 0 | 0 | 30 | 48 | 25 | 48 |
| Gzip MTIME | 48 | 0 | 0 | 30 | 48 | 25 | 48 |
| Gzip MTIME with another 60 s of favorable error | 48 | 0 | 0 | 30 | 48 | 25 | 48 |

**One site can be rescued.** Only MELS has gzip labels within this five-minute window. After subtracting two seconds for uncertainty, these fall 181–185 seconds after close. A held-header producer with 120 seconds of advance access is still fast enough on 30 files. The other 18 need more lead. With 145 seconds of advance access all 48 MELS cases have enough time, as their independent-block minimum leads are no more than 144.88 seconds and the shortest tolerated final delay on any held route with early access is 234.84 seconds. The [file-by-file bounds](finalization.csv) give both limits.

**The other ten sites face a source constraint.** Their earliest gzip label after the same allowance is +1,386 seconds. If these markers really gate access to indispensable final bytes, no throughput increase can bring 502 assignments to the deadline. The alternative UTC spelling used in the program row was recognized in a prior post hoc audit. Conversion labels have minute resolution with an unconfirmed zone. Gzip MTIME can reflect later processing of older observations. No row proves the source was absent before the self-reported time. The [matched labels](finalization-labels.csv) permit independent checking. This evidence supports timing an archive mirror from receipt of usable files and testing any proposed live feed at the actual producer.

## Audit

One Linux CPU completed the 528 original cases from 02:37:39 to 02:44:12 UTC on 21 December 2026. The invocation took 393.34 s wall and the measured process used 379.22 CPU seconds. There were no new requests or paid compute. Primary evidence was committed at `78df00f`. Python and independent Node arithmetic checked all 1,584 windows and 270 schedule counts. The additional replay checked 2,112 maximum finalization waits and all 56 paired cells in [the supplement](finalization.json).

```sh
python tools/early_analysis.py --check --check-source
node tools/early_audit.cjs
python tools/early_finish.py --check
node tools/early_finish_check.cjs
```

For the additional label-source check, supply `--stamps path/to/studies/stamps/labels.jsonl` to the third command, using the `header-clocks` branch at `23fc3f7`. All four recorded checks work without station downloads.

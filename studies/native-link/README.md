# Which native packet transfers finished sooner?

**For a prepared packet and a compatible preinstalled reader, 1 and 5 Mbit/s passed. The full first-use case stopped.** At 1 Mbit/s the same 16 original files took about 86 seconds directly and 45 seconds as a verified copy. Sending the full software as well and preparing the copy from scratch brought first use to **86.29 seconds**. At 20 Mbit/s even the prepared packet took almost twice as long as direct transfer.

These are real paced TCP transfers on one machine. They measure implementation overhead with no service interruptions, Internet path, propagation delay, packet loss, radio or remote computer. They use the 16 known [quarter-hours](../relay/loopback.json) from four sites, disjoint from the [512-file study](../relay/) but repeated from the earlier Windows trial. This is a comparison of implementations on one packet with zero new statistical units.

| Measured condition | Original seconds | Packet seconds | Time saved | Decision |
|---|---:|---:|---:|---|
| 1 Mbit/s, direct first | 85.948 | 45.018 | 47.62% | Pass |
| 1 Mbit/s, packet first | 85.862 | 45.239 | 47.31% | Pass |
| 5 Mbit/s, packet first | 17.481 | 14.300 | 18.20% | Pass |
| 5 Mbit/s, direct first | 17.597 | 14.804 | 15.87% | Pass |
| 20 Mbit/s, diagnostic | 4.662 | 9.195 | −97.24% | Direct faster |
| 1 Mbit/s, full first use | 85.948 and 85.862 | 86.291 | −0.40% and −0.50% | **Stop** |

The [plan](plan.json) required at least 20% saved on each warm 1 Mbit/s repetition, 10% on each warm 5 Mbit/s repetition and 10% in both comparisons with a single complete first use. Warm preparation was already complete. All pacing ratios were within 0.020% of their nominal byte durations. The [summary](summary.json) retains the full precision. The last row compares one cold repetition to both directs and is not two separate cold transfers.

## What traveled and what ran

The original 10,689,094 bytes became a 4,825,954-byte packet with 4,636 metadata bytes. All 16 files compressed. The measured wire lengths were 10,690,422 bytes direct, 4,826,892 prepared and 8,189,459 with software. Each transmitted file has a name, size and digest frame. Setup assumes an existing compatible [runtime](RUNTIME.md). The native receiver ZIP and packet command add 3,362,463 software bytes before framing.

Preparation, including independent recovery and verification, used 13.948 elapsed and 13.231 CPU seconds. After the wire transfer, the median prepared receiver time over five runs was 6.616 elapsed and 5.721 CPU seconds, including process startup and disk work. The direct medians were 0.376 and 0.110 seconds. In the first-use run, the wire took 65.516 seconds. The receiver took 6.820 elapsed and 5.597 CPU seconds. Its measured transfer total was 72.344 seconds before adding sender preparation.

All original digests matched after writing and rereading each restored file. The recipient compared incoming software as inert bytes with the trusted local ZIP and command. It loaded only the separately pinned local software. This charges package bytes and a real local load without demonstrating secure software distribution. Keep an independent index digest and originals. The [command](../../tools/native_copy.py) is intended for trusted local files.

## The earlier Node result differs at 5 Mbit/s

The source and packet wire hashes and index hash match the [earlier Windows experiment](../link/), registered at `af1ca20` with results in `e89e9de`. Its packet path used 10.06–10.89 seconds of receiver wall time. It passed at 1 Mbit/s but lost 2.74% and 5.88% at 5 Mbit/s. Its 5,314,600 software bytes before framing, plus 20.12 seconds of sender preparation, brought first use at 1 Mbit/s to 111.45 seconds. Both implementations lost the fast case. The operating system, filesystem, native libraries and runtime all changed, so the timings cannot isolate one cause.

At 5 Mbit/s the exact reduction in wire volume buys about 9.38 seconds of work. The native implementation’s observed extra warm receiver time fit inside that budget. The Node implementation’s did not. The separate [receiver selection experiment](../receiver/) tests whether software volume can also change the first-use result. It cannot change this trial’s decision.

## Verification

The [runner](../../tools/native_link.py) and [pacing code](../../tools/native_pacing.py) were frozen at `194e38a` after protocol `f0d98ac`. It sends the same alternating schedule on an IPv4 loopback connection with 20 ms target chunks and `TCP_NODELAY`. The two sides share one Linux logical CPU. Each transfer uses a new destination. A synthetic corruption control precedes the run. The [environment](environment.json) lists software, ABI, wire and packet digests. The eleven separate receipts `r00.json` through `r10.json` contain the measured timing and restored identity of every file.

The Linux run on 20 December 2026 started at 22:31:24.276 UTC and exited at 22:38:34.494 UTC. The wrapper measured 430.215 elapsed seconds, of which 412.874 were in the transfer sequence. Recorded receiver CPU totaled 35.701 seconds across the eleven runs, apart from preparation and pacing. No paid resources were used.

Run `python tools/native_link.py check` to validate the archived decisions without sockets. The [replay guide](../relay/REPRODUCE.md) gives complete build and timing commands.

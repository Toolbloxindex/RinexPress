# Sending the required decoder for one backfill packet

**PROMISING for this one packet with a prebuilt catalog.** On a paced local 1 Mb/s connection, sending only the required native Linux software cut total elapsed time from 85.87 to 58.07 seconds in the first pair and from 85.84 to 58.16 in the second. Both totals include preparing and verifying the packet. All 16 files required the same optional gzip writer, so the two selected packages were unusually small. This is a sensitivity test on four known stations with zero new sites.

The [previous full-software trial](../native-link/) missed its cold-start threshold. Its result remains unchanged. This separate [registered pilot](plan.json) asks whether software selection changes the practical outcome. It assumes the receiver has a compatible Python 3.14 installation, system libraries and a separate trusted source of the required decoder. See the [runtime evidence](../native-link/RUNTIME.md). A receiver starting without the runtime has additional costs.

## All six transfers

The same 16 original gzip files and packet as in the earlier Node demonstration were used. Their framed direct and packet digests and the packet index digest match the earlier Windows values. The [sender](../../tools/native_copy.py) packed all 10,689,094 source bytes into 4,825,954 packet bytes, including 4,636 metadata bytes. No compressed object was larger than the corresponding original. Each route included file names, lengths and digests. Both software routes charged two extra framing records.

| Order | Route | Wire B | Wire s | Receiver s | Sender s | Total s |
|---:|---|---:|---:|---:|---:|---:|
| [1](r00.json) | Direct | 10,690,422 | 85.524 | 0.333 | 0 | 85.867 |
| [2](r01.json) | Full software | 8,189,459 | 65.516 | 6.347 | 12.868 | 84.738 |
| [3](r02.json) | Selected software | 4,894,797 | 39.159 | 5.900 | 13.007 | 58.070 |
| [4](r03.json) | Selected software | 4,894,797 | 39.159 | 5.996 | 13.007 | 58.164 |
| [5](r04.json) | Full software | 8,189,459 | 65.516 | 6.218 | 12.868 | 84.605 |
| [6](r05.json) | Direct | 10,690,422 | 85.524 | 0.304 | 0 | 85.836 |

Sender preparation took 12.858 seconds once and is charged in full to every software transfer. Selecting and verifying software added 0.149 seconds for the selected route or 0.010 for the full route. Total uses the measured complete transfer plus the applicable sender work, including small socket and timer overhead outside the rounded columns. The receiver checks the wire, writes and reads back the files, and installs and runs the required **local** trusted copy for software routes. The software arriving over the connection is compared byte for byte and discarded. No received code is executed.

All 96 file deliveries matched their independently pinned originals. Each measured wire time was within 0.001% of its target. The two selected routes were 32.37% and 32.24% faster than sending directly, and 31.47% and 31.25% faster than full software. Both pairs exceeded the registered 10% thresholds. The [decision](summary.json) also requires selected software no larger than 25% of full. Here it occupied 2.02%.

## What the software costs

The [selector](../../tools/receiver_choice.py) checks a separately retained packet index digest and every object. It maps verified recipe labels to five optional local writers. A trusted catalog for this historical build covers all 32 combinations. Each variant includes the base codec. The complete set must exactly reproduce the original 3,354,701-byte ZIP. Each size below includes the 7,762-byte copy command before framing.

| Helper set | Software B |
|---|---:|
| Base only | 31,698 |
| Classic 32 KiB only, used here | 67,801 |
| Go 1.26.12 only | 835,261 |
| Go 1.27.5 only | 842,201 |
| Parallel 1 MiB only | 875,437 |
| KP 1.20.4 only | 868,555 |
| All five | 3,362,463 |

[Artificial controls](checks.json) recovered six gzip families with the matching software. Removing each required helper caused the corresponding full recovery to fail. All six still yielded their original CRX text using the base codec. Corrupt packet objects, an extra object and a wrong recipe were rejected. A correctly matched package for a different packet could be as large as the full one. Compatibility with later experimental recipe numbers is outside this pilot.

**The one-time catalog cost matters.** Constructing all variants consumed 19.266 elapsed seconds and 19.104 CPU seconds. Their ZIPs totaled 54,058,192 bytes. Charging that entire build to one selected transfer gives 77.34 and 77.43 seconds, just 9.94% and 9.79% faster than direct. This falls short of a 10% threshold under that separate assumption. The primary result applies to a distributor holding a prebuilt trusted catalog.

## When the link is faster

A [post-trial calculation](sensitivity.json) subtracts each direct transfer’s measured non-wire work from the corresponding software route. With the prebuilt catalog, the selected route needed 18.57 and 18.69 extra seconds, inside the 46.365-second wire saving available at 1 Mb/s. Holding that work fixed gives modeled break-even throughputs of 2.50 and 2.48 Mb/s, falling to 1.23 and 1.22 if one transfer pays for building the entire catalog. The full route had only 20.008 seconds of wire advantage and broke even near 1.06 Mb/s. These are modeled crossings based on this packet. Only 1 Mb/s was tested here. [Estimate another packet](BUDGET.md) from verified local objects and measured work.

This trial used TCP on 127.0.0.1 with TCP_NODELAY and nominal 20 ms chunks. It measures local processing and imposed application throughput. Real outages, retransmission, radio overhead, contention, energy costs and software trust arrangements are outside the trial. The order was fixed, the selection and preparation costs were measured once, and all repetitions share one machine and one packet. The earlier full-software cold run took 86.29 seconds, whereas this pair finished near 84.7 seconds. A small full-software gain is sensitive to host timing.

## Audit and replay

The protocol was locked in `2844243` and trial code frozen in `063ad8d`. [The six-run harness](../../tools/receiver_trial.py) used one Linux logical CPU and one Go execution thread, starting at 23:03:57.730 and ending at 23:11:18.828 UTC on 20 December 2026. Other single-thread work remained on the shared machine. Total wall was 441.10 seconds including 406.47 for the paced sequence. The measured catalog, sender, selection and transfer stages used 55.62 CPU seconds. Earlier synthetic controls used 21.54 CPU seconds. No new observations or billed resources were used.

The [environment](environment.json), six receipts, negative controls and primary result were committed in `003903d`. The separate [sensitivity replay](../../tools/receiver_sensitivity.py) at `2c87d6c` also checked that the budget utility reproduced the actual framed counts for both software routes and the 4,826,892-byte packet with software already installed. Check the calculations without a network or compiled artifacts.

```sh
python tools/receiver_trial.py check
python tools/receiver_sensitivity.py --check
```

For a new local measurement, use an isolated checkout with the same [trusted runtime](../native-link/RUNTIME.md), binaries and [pinned 16-file subset](../relay/loopback.json). Build and verify the full receiver as in the [high-rate instructions](../relay/REPRODUCE.md). Keep historical receipts in a different checkout. The controls and trial create new work files and fail on an existing destination.

```sh
taskset -c 6 python3 tools/receiver_trial.py test
taskset -c 6 python3 tools/receiver_trial.py run --cache cache/relay
```

Keep originals and independent trusted references. The measured packet and catalog are local research artifacts. Compiled packages and station observations are excluded from this repository.

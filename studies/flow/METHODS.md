# Acknowledged, bounded transfers

This [engineering pilot](plan.json) asks whether overlap still helps when the sender starts with original gzip files, verifies each newly prepared archive, and needs evidence of recovery at a second endpoint. The receiver writes every recovered file and checks it before acknowledging receipt. The simplest competitor sends each original with exactly the same message checks, recipient writes and acknowledgements. Both may overlap work. A separate serial archive comparison isolates overlap itself.

The [preregistration](plan.lock.json) at `553623b` on 21 December 2026 at 00:07:23 UTC preceded Australian codec measurements. The [manifest](inputs.json) was pinned at `1479b12`. All 32 files already belong to other studies. Their use here supplies **zero independent confirmation units**.

| Packet | Source | Composition | Original bytes |
|---|---|---|---:|
| FR | [IGN RGP](https://rgp.ign.fr/DONNEES/serveurs.php) | Earlier [16-file transfer packet](../relay/loopback.json), four stations and four dates | 10,689,094 |
| AU | [Geoscience Australia](https://data.gnss.ga.gov.au/docs/home/gnss-data.html) | First and fourth quarter of the first assigned station on each of eight dates | 16,742,991 |

Geoscience Australia makes these records available under the [Creative Commons Attribution 3.0 Australia licence](https://www.ga.gov.au/scientific-topics/positioning-navigation/positioning-australia/geodesy/gnss-networks/data-and-site-logs). Retrieve data directly from the providers. Only names, digests and evidence are included. No acquisition traffic is charged again.

## Compared routes

- **Direct** reads each original, checks the independent size and SHA-256, sends it and requires the same checks, file write, readback and acknowledgement as the archive. Direct preparation and delivery can overlap.
- **Serial** reads and checks each original. It encodes using mode 129 from the preinstalled, opt-in release candidate with `gzip128=True`. A separate decode must reproduce every source byte. Send the archive only if strictly smaller. A tie or expansion uses the original, after paying for preparation. The next file cannot start preparation until the preceding acknowledgement has been received and verified.
- **Pipeline** uses exactly that encoding and smaller-only rule. It may start preparing the next file when the current packet enters its wire slot. At most one prepared object can wait. At most two packets can be in flight without a verified acknowledgement.

All routes start with the original on disk for every run. The [endpoint code](../../tools/flow_endpoint.py) uses a separate Linux process for the recipient, with only the trusted sequence of file numbers, lengths and digests, its empty output directory and its installed software. No source path is supplied to the recipient. The sender and transport threads share logical CPU 0. The recipient reader and verification threads share logical CPU 2. Child helpers inherit these placements and `GOMAXPROCS=1`. Installation, interpreter startup and socket establishment precede the timing. There is no software transfer, prepacked data cache or code execution from incoming bytes.

The [wire format](../../tools/flow_wire.py) runs on local TCP at 127.0.0.1 with TCP_NODELAY. An 84-byte header carries magic, sequence, format flag, file number, original and wire lengths, and two digests. The 36-byte acknowledgement carries the file number and independent source digest. Thus every packet pays exactly 120 bytes in addition to its body, or 1,920 bytes per sixteen-file batch. Data cannot choose a destination path or an executable. A local handshake outside timing associates the two processes. The pilot has no network-facing service.

The paced application writes in nominal 20 ms slots at decimal 1, 5 or 20 Mb/s. Each chunk has an absolute deadline from the packet start, computed from cumulative bytes. The last slot also reserves the acknowledgement’s wire bytes. That budgeting simulates a common throughput ceiling. The actual acknowledgement is sent only after successful readback. The model adds no wide-area propagation, encryption, TCP retransmission, radio overhead or congestion. All chunk completion lags are retained. The end-to-end clock starts before the first source read and ends after verification of the last acknowledgement. Active pacing uses the sum of all packet writing spans divided by the summed byte-time allocations. Preparation or recovery stalls outside those spans stay in wall time.

The recipient rejects incorrect ordering, lengths and hashes. For archived data, it decodes with the installed receiver and verifies the expected original. Every output uses exclusive creation, flush, fsync, close, reopen and readback. The disk, file-system and OS cache remain shared, and readback can use cached data. A separate final comparison on the sending side reads the original and the recovered file byte for byte after the clock stops. The [receipts](runs.jsonl) cover the included checks and those external comparisons individually.

## Gates and interpretation

The exact schedule is FR at 1, AU at 5, FR at 5 and AU at 1 Mb/s. In each block run direct, serial, pipeline, pipeline, serial and direct. The first and last three comprise separate paired rounds. Then run one direct, serial and pipeline transfer at 20 Mb/s on FR and then AU. No reordering, adaptive repetition or result-based selection.

For each panel and each primary speed, **both rounds** must show at least 10% less pipeline wall time than both comparisons. Total sender plus receiver CPU must be at most 125% of serial CPU in both. Each adequate miss stops that panel and speed. Only four passes can support an overall promising result. Incorrect bytes stop the affected claim. Missing runs, invalid placement or an active pacing ratio outside 0.99–1.15 make that comparison inconclusive. The 20 Mb/s readings are descriptive. Two rounds per speed cannot quantify production variability.

The [report](../../tools/flow_report.py) separates time from first read to verified receipt, cumulative time from batch start to each receipt, and the latency of each individual object from its own preparation start. A file can arrive earlier in the batch while taking longer on its own. No single result is assumed to apply to every file.

Three additional comparisons have no effect on a decision.

1. The bare original timing uses only original bytes divided by the nominal application rate. This ideal direct sender pays no checks or processing.
2. If the measured sender CPU, receiver CPU and scheduled wire demand stay fixed, elapsed time cannot go below the largest of the three under perfect overlap on these two processors. For a smaller wire payload, the ideal parity speed against direct framed wire time equals direct framed bits divided by the larger endpoint CPU time. The 10% ceiling uses nine tenths of that speed, provided the wire saving itself reaches 10%. These bounds apply to the observed work. Optimizing software, using other machines or changing the contract could alter them.
3. A tighter illustrative calculation gives each file its measured preparation and recovery stage CPU times, replaces active wire spans by scheduled ones and allows no scheduling or disk stalls. Each send waits for the previous wire completion, that file’s preparation and the recovery two places back. A preparation may start when the previous send begins. The recipient works serially. The reported bound also retains the aggregate work floor.

[Linux guest counters](by_transfer.csv) cover activity on the two assigned logical CPUs over each transfer. Busy seconds less measured endpoint CPU form a rough signed residual with finite counter precision. The [Windows monitor](windows.json) independently samples total logical-processor use and available memory approximately every two seconds over the whole invocation. It does not enumerate other processes. These measurements include experiment activity and cannot isolate a particular source of interference. WSL logical CPU indices do not identify dedicated physical cores.

## Verification and reproduction

In a checkout containing the final evidence, no binary or original file is needed to audit the receipts.

```sh
python -m unittest tests.test_flow
python tools/flow_report.py --check
node tools/flow_audit.cjs
```

The Python and [Node](../../tools/flow_audit.cjs) implementations independently reconstruct frame lengths, digests, ordering, flight limits, timing allocations, CPU and paired thresholds. This verifies consistency of the evidence. It does not recreate a transfer. The extra `--check-source` flag requires the exact historical timing scripts.

For a new experiment use an isolated copy of the historical branch with no prior `cache/flow` receipts. Use only a trusted local build from `b273ca3d2b3a0381af2c68d8379c6e0a4be5c420`. The [input list](inputs.json) records the source and six Linux binary hashes. The native codec uses ABI 3 and the system Python 3.14 Zstandard binding. The measured libraries are glibc 2.43, zlib 1.3.1 and Zstandard 1.5.7. Reproduction insists on the exact hashes. Never load software obtained with a station packet. Place verified originals in `cache/relay` and `cache/australia` according to their source filenames. On the measured Windows and WSL setup these commands use Ubuntu for the recipient, sender and synthetic checks and an installed Windows Python with psutil for all-host monitoring.

```sh
wsl.exe -d Ubuntu --exec python3 -u tools/flow.py test
python tools/flow_host.py --fr cache/relay --au cache/australia
python tools/flow_report.py --out PATH
```

The host wrapper invokes the registered Linux run once. A Linux-only replay of `python3 tools/flow.py run --fr cache/relay --au cache/australia` can produce per-run evidence but lacks the Windows monitor required for an identical full report. Never overwrite the original timing receipts. The test ceiling is 90 minutes from the first scheduled invocation, excluding synthetic checks. New timing will vary by host and system load.

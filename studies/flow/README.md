# Faster verified copies on a constrained link

**PROMISING for installed endpoints at 1 and 5 Mb/s on two complete batches.** A sender can prepare the next archive while the current one is in transit. With this overlap the receiving endpoint confirmed all 16 originals **22–23% sooner on the French packet and 40% sooner on the Australian packet at 5 Mb/s**. Sequential encoding and transfer lost to direct on both. At 1 Mb/s the overlapped route saved 52–54%. At 20 Mb/s the checked direct route won easily.

These are elapsed times on a paced **localhost** connection. The sender started from original files already on disk. Two endpoints had trusted, compatible software preinstalled. Each file was re-encoded from scratch and verified before release, written and read back at the recipient, then acknowledged. The comparison allows direct transfer the same overlap and file checks. There was no advance archive cache, software download, real external link, station publication observation or new independent station sample.

## Decisions a mirror can make

For a backlog on a very slow connection, overlapping sender, link and recipient work can preserve much of the reduction in bytes as saved wall time. Check sender capacity before applying this to a faster link. At 5 Mb/s the measured French sender already consumed about 12 CPU seconds to save under four seconds of elapsed time. The Australian batch saved about eleven seconds. The first file arrived later in both batches. A user prioritizing just that file should send it directly at that speed.

The direct sender pays for local identity checks and feedback. Even against an ideal direct copy that pays for **only the original bytes at line rate**, observed pipeline gains at 5 Mb/s were 22.03% and 22.56% on France, 39.41% and 40.18% on Australia. All four 1 Mb/s gains against this stronger bound exceeded 52%.

### Measured elapsed time

Each cell gives seconds. Repetition order was reversed in the second round. The final column compares the overlapped route with the equally checked direct path. Negative gains mean a slower transfer. The [full table](by_transfer.csv) also gives active pacing, CPU, throughput and individual timing limits. The [plan](plan.json) required at least a 10% gain over **both** direct and serial in both rounds with no more than 25% extra CPU relative to serial.

| Packet | Mb/s | Round | Direct | Serial archive | Overlapped archive | Gain vs direct |
|---|---:|---:|---:|---:|---:|---:|
| France | 1 | 1 | 85.571 | 55.556 | 39.786 | 53.50% |
| France | 1 | 2 | 85.577 | 56.265 | 39.745 | 53.56% |
| Australia | 1 | 1 | 134.012 | 82.990 | 63.792 | 52.40% |
| Australia | 1 | 2 | 134.009 | 82.577 | 64.037 | 52.21% |
| France | 5 | 1 | 17.147 | 24.954 | 13.335 | 22.23% |
| France | 5 | 2 | 17.158 | 25.252 | 13.243 | 22.81% |
| Australia | 5 | 1 | 26.840 | 33.105 | 16.230 | 39.53% |
| Australia | 5 | 2 | 26.842 | 32.404 | 16.024 | 40.30% |
| France | 20 | Single comparison | 4.326 | 18.935 | 13.200 | −205.13% |
| Australia | 20 | Single comparison | 6.746 | 22.810 | 14.372 | −113.04% |

Across the eight primary triples, overlap saved 22.45–50.97% relative to serial. Sender plus recipient CPU ranged from 97.64% to 106.10% of serial. The cost compared with direct was substantial. Overlap used 16.23–16.90 additional CPU seconds on the French batch and 19.07–19.84 additional CPU seconds on the Australian batch. Direct used much less CPU and did no re-encoding. An operator with little CPU or inexpensive high throughput may prefer direct. No energy or monetary cost was measured.

### What was sent

| Source | Original bytes | Packed body bytes | Direct wire bytes | Packed wire bytes | Wire reduction |
|---|---:|---:|---:|---:|---:|
| [IGN RGP](https://rgp.ign.fr/DONNEES/serveurs.php) | 10,689,094 | 4,821,318 | 10,691,014 | 4,823,238 | 54.89% |
| [Geoscience Australia](https://data.gnss.ga.gov.au/docs/home/gnss-data.html) | 16,742,991 | 7,807,678 | 16,744,911 | 7,809,598 | 53.36% |

The application pays 84 bytes of packet header and 36 bytes of feedback per file. Each path is limited to one waiting preparation and two packets without acknowledgement. All 32 files used the smaller packed body. Mode 129 and the opt-in v0.6 receiver were installed. The French packet used the classic 32 KiB writer. The Australian packet used the zlib writer. Neither exercised the newer 128 KiB recipe. All 480 delivered files were identical to the expected originals in separate byte comparisons, covering 411,481,275 original bytes with repetitions. Geoscience Australia supplies these data under [Creative Commons Attribution 3.0 Australia](https://www.ga.gov.au/scientific-topics/positioning-navigation/positioning-australia/geodesy/gnss-networks/data-and-site-logs). Original station files are excluded from this evidence.

### Where direct still wins

At 5 Mb/s the first French file, PARD ID 64, was 0.600 and 0.516 seconds later on the overlapped route. Its second cumulative acknowledgement, ID 65, still lagged by 0.284 and 0.228 seconds. The third, ID 66, was ahead in both rounds. The first Australian file, LETH ID 0, lagged by 0.392 and 0.397 seconds, then the second, ID 3, was already ahead. The [per-file table](by_file.csv) distinguishes each file's own latency from its place in a transfer. At 20 Mb/s **every** acknowledgement lost to direct on both packets. At 1 Mb/s every acknowledgement was earlier with overlap.

Only 1, 5 and 20 Mb/s were measured. The observed sign changes between 5 and 20 Mb/s do not identify an exact crossover. Holding measured endpoint work fixed gives tighter physical limits against even the framed direct wire time. At 1 Mb/s wire demand dominated. At 5 and 20 Mb/s sender CPU demand dominated on both panels.

| Workload | Pipeline sender CPU s | Pipeline receiver CPU s | Highest possible 10% gain rate, Mb/s | Ideal parity ceiling, Mb/s |
|---|---:|---:|---:|---:|
| France | 11.95–12.48 | 5.16–5.50 | 6.17–6.44 | 6.85–7.16 |
| Australia | 13.40–14.30 | 6.63–7.06 | 8.43–9.00 | 9.36–10.00 |

These are optimistic resource bounds for **the measured work on this host**. They assume full overlap with no startup, tail or feedback penalty. The measured pipeline wall times were only 0.030–0.296 s above a tighter [ordered estimate](METHODS.md) using each file's measured CPU, nominal pacing and the two-packet limit. Additional overlap alone has little room here. To move the boundary, reduce sender work or use a faster source machine.

## What if the recipient is remote?

A [separate calculation](SENSITIVITY.md) added latency and slower endpoint service in a queue replay. With no change to the measured stages the model understated wall time by 1.29–17.02 ms, at most **0.079%** across all 30 comparisons, meeting the 2% [calibration rule](calibration.csv). The accurate local reconstruction does not establish accuracy on external networks.

With a hypothetical extra 100 ms round trip and twice the measured receiver service time, gains at 5 Mb/s were 19.81–20.40% in France and 30.73–31.91% in Australia. Instead doubling the sender's work at 100 ms made the worse French round **48.9% slower** and the worse Australian round **8.4% slower** than direct. At 1 Mb/s all 200 tested conditions per packet still cleared the 10% timing threshold against direct and serial. At 5 Mb/s just 25 of those conditions met it on France and 85 on Australia. Neither packet met it at 20 Mb/s. These are counts on a deliberately constructed grid, with no probability interpretation or extra CPU claims. See the [complete modeled cases](sensitivity.csv) and [summary](sensitivity.json).

## Timing quality and reproduction

The single Linux schedule ran from 02:15:07 to 02:36:30 UTC on 21 December 2026. The Windows wrapper took 1,283.44 s. The 30 active transfers totaled 1,266.84 s and 382.12 endpoint CPU seconds. All 30 met the 99–115% active pacing requirement at 100.002–100.250% of nominal byte time. Of 51,890 paced writes, one Australian 5 Mb/s pipeline write in round one finished over a full 20 ms slot late, by 23.94 ms relative to its target. This record remains included.

We requested a quiet window but the host was shared. The [640 Windows samples](windows.json) across twelve logical processors averaged 26.74% activity, with one sample at 88.31%. At least 6.01 GB was reported available. The guest counters on the two assigned logical processors recorded about 95.69 sender-side and 54.35 receiver-side busy seconds beyond attributed endpoint CPU across all runs. The counter precision, virtual CPU placement and OS work prevent assigning those residuals to a particular cause. Timing used one machine and two mirrored rounds, with a single fast counterexample per packet. Do not treat 480 repeated deliveries as independent evidence of field performance.

The [frozen measurements](runs.jsonl) and [decision summary](summary.json) were committed at `3349097`. The [methods](METHODS.md) document checks, installed dependencies, source hashes and timing boundaries. The following commands verify the complete receipts without original files or network access. The last two commands independently replay the supplementary arithmetic.

```sh
python -m unittest tests.test_flow
python tools/flow_report.py --check --check-source
node tools/flow_audit.cjs
python tools/flow_sensitivity.py --check
node tools/flow_sensitivity_check.cjs
```

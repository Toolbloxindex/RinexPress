# Transfer time on a slow link

**Only the preinstalled, prepacked 1 Mb/s case passed.** The 16 files took just under 50 seconds to transfer and restore at 1 Mb/s. Sending the existing downloads took nearly 86 seconds. At 5 and 20 Mb/s it was faster to send the originals. If the receiver also needed the software and the sender had to prepare the packet, the 1 Mb/s trial took 111.45 seconds. Use this prototype only as a second copy, and keep the regular download option.

| Link and setup | Direct transfer with verification | Packed transfer with recovery | Decision |
|---|---:|---:|---|
| 1 Mb/s, prepared | 85.79 and 85.73 s | 49.42 and 49.51 s | Promising, 42.40% and 42.25% saved |
| 5 Mb/s, prepared | 17.31 and 17.31 s | 17.79 and 18.33 s | Stop, 2.74% and 5.88% slower |
| 20 Mb/s, prepared | 4.47 s | 12.49 s | Slowdown observed |
| 1 Mb/s, prepare and send software | 85.79 and 85.73 s | 111.45 s | Stop, about 30% slower |

## Interpretation

Four previously unused French stations each contributed four 15-minute observations at 1 Hz. Each station was on a different date. The [manifest](loopback.json) was reserved outside a 512-file comparison before timing. Each repetition transferred the same 16 files. Repeats estimate run variation on the same host. They supply no additional stations.

On one Windows host a Python sender and receiver used a local TCP pair and paced 20 ms chunks at the selected speed. All transfers physically moved the data and verified every original digest on disk. A synthetic integrity test rejected a deliberate frame change before the trials. The 1 and 5 Mb/s comparisons were repeated in reverse order. Achieved transmission durations were within 0.03% of the specified times. The measurements include framing, local I/O and, for the packed arm, serial WebAssembly restoration in Node 22.17.1. The source observations occupied 10,689,094 bytes, the packet 4,825,954 including its index, and the optional application and helper 5,314,600. The [environment record](environment.json) lists actual wire totals. For safety the cold test checks transferred software against the trusted local files and runs that local copy.

The trial omits wide-area latency, TLS negotiation, packet loss, network congestion and overlap between transfer and decoding. The cold test assumes an existing Node installation and omits operator setup. It adds 20.12 seconds of sender preparation. These are measurements of a controlled serial workflow. They leave actual GNSS user demand unresolved.

Check the [decision file](summary.json) with `python tools/link.py check`. The [plan](plan.lock.json) and test implementation at `af1ca20` preceded measurement. For new timings in a clean checkout, use the browser engine in the package at `3ecc8b6`. Supply a directory containing the exact public downloads in the manifest, then run `python tools/link.py run --cache PATH`. The original source SHA-256 values must match. See the [copy guide](../../docs/copy.md).

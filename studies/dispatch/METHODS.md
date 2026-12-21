# Can a sender reduce repeated work without changing a trusted receiver?

The [plan](plan.json) was [locked](plan.lock.json) at 02:42:06 UTC on 21 December 2026 in `5f5d2cd`. The [earlier paired study](../flow/README.md) already showed faster checked copies at 5 Mb/s on two batches. Its French sender used about twelve CPU seconds, including the cost of reproducing the gzip stream while selecting a writer and again when verifying the archive. Holding that work fixed made a 10% time gain over direct framed wire impossible above about 6.17–6.44 Mb/s. More overlapping work would not suffice. The decision here is whether doing less work per file changes the outcome at **8 Mb/s**. This speed was deliberately chosen after studying those earlier observations.

## Prior evidence and feasibility

These are completed files already measured in prior engineering studies. There are **zero new independent units**. The first two packets keep exactly the sixteen earlier files and their order. The third takes the first hour at the first four assigned fresh sites from day 352 of the French challenge. It consists of IDs 0–3, 24–27, 48–51 and 72–75. Selection uses only assignment order. No source body or software is downloaded.

| Packet | Source | Earlier writer | Direct wire, B | 90% of direct wire time, s | Archive wire time, s | Earlier sender verification, s | Earlier receiver CPU, s |
|---|---|---|---:|---:|---:|---:|---:|
| FR | [IGN RGP](https://rgp.ign.fr/DONNEES/serveurs.php) | Classic 32 KiB | 10,691,014 | 9.622 | 4.823 | 4.727 | 5.158 |
| AU | [Geoscience Australia](https://data.gnss.ga.gov.au/docs/home/gnss-data.html) | zlib | 16,744,911 | 15.070 | 7.810 | 6.237 | 6.629 |
| FX | IGN RGP, 18 December 2026 at 04 UTC | 128 KiB dictionary | 10,237,585 | 9.214 | 4.566 | 4.648 | 4.518 |

The [feasibility screen](inputs.json) uses decimal 8 Mb/s, exactly one million bytes per second. It credits the fastest aggregate verification wall time and fastest recipient CPU from the earlier five pipeline repetitions separately on FR and AU. The FX packet uses the single [earlier observations](https://rgp.ign.fr/DONNEES/serveurs.php) with their frozen encode-check and decode costs. The three stage demands are assessed separately under ideal overlap. All are below the corresponding target. That permits a test without predicting a winner. It ignores other encoder work and startup or final acknowledgement stalls. CPU and elapsed times can change with the host. Geoscience Australia provides the data under [Creative Commons Attribution 3.0 Australia](https://www.ga.gov.au/scientific-topics/positioning-navigation/positioning-australia/geodesy/gnss-networks/data-and-site-logs). Original station files are excluded.

## Five transfer paths

Each starts anew with original files on disk and no writer hint, encoded archive or retained prefix. All use the same [recipient](../../tools/flow_endpoint.py), fixed format, independently supplied source sizes and digests, checked disk readback and identity acknowledgement. The original software is the trusted installed v0.6 candidate at `b273ca3d2b3a0381af2c68d8379c6e0a4be5c420`, ABI 3. Both ends explicitly support the 128 KiB writer. No executable arrives over the link. Ordinary installations and defaults are unchanged.

1. **Direct** sends each original with no recoding.
2. **Release** runs the unmodified packer with mode 129 and `gzip128=True`, reopens every archive with the ordinary decoder, checks the entire result against the input and sends the smaller of the two.
3. **Hinted** uses that release packer on the first file. Its [batch packer](../../tools/dispatch_codec.py) remembers only the most recent writer kind and level that have already recovered every byte. When available, it creates a provisional ordinary archive from the new compact data, actual gzip prefix, and previous writer choice. A complete unmodified decode and byte comparison must succeed before the result is returned. A source digest mismatch caused by a stale writer triggers the full release encoder and another exact check. The rejected attempt stays in the timed cost. Other unexpected decode failures and a returned byte mismatch halt that claim. An unprofitable candidate uses the original.
4. **Plain 3** compresses the untransformed Compact RINEX bytes at Zstandard level 3 in the existing literal mode 255. It uses the same exact gzip wrapper, writer lookup, stored option, smaller-only selection and verification.
5. **Plain 9** uses the preceding literal method at Zstandard level 9.

The literal alternatives bypass the observation transform altogether. They also bypass writer discovery whenever their already compressed frame plus mandatory headers cannot win. They still retain the release's stored representation locally and verify it before sending the unchanged source. When there is a size opportunity they may use the same writer hint and fallback. A literal CRX transmission without exact wrapper recovery would provide a different product, so it receives no credit as an original-file transfer. No timed method uses the per-file winning writer from a prior receipt.

## Timing and decisions

FR, AU and FX each run in the five listed orders followed by the reverse order, for 30 transfers. Sender and transport work share Linux logical CPU 0. The installed recipient uses logical CPU 2. Child helpers inherit placement and `GOMAXPROCS=1`. Both ends use the same shared host and storage. The [endpoint](../../tools/dispatch_endpoint.py) keeps the earlier transmit loop and its two-packet acknowledgement limit. The [8 Mb/s wire](../../tools/dispatch_wire.py) charges 84 bytes of application header and 36 bytes of receipt per file and schedules writes in nominal 20 ms slots. The elapsed clock starts before the first source read and ends after verification of the final acknowledgement. Interpreter startup, socket setup and software installation precede this clock. As a separate final check the sender later reads and compares every delivered file byte by byte. There is no wide-area propagation, encryption or packet loss model.

The [tests](../../tests/test_dispatch.py) compare the syntax trees of the new and original paced writers, transmit loops, wire intervals, timing audits and host samplers. A separate [artificial byte test](../../tests/test_dispatch_codec.py) exercises exact reproduction, benign writer changes, refusal of corruption, older receiver agreement, unprofitable output and unsupported gzip data. These tests run on artificial input only.

Every packet must meet all of the following in **both** rounds to be PROMISING. The overall direction must pass all three packets. Ties at defined thresholds pass.

- Hinted sender CPU including helper processes is at most 80% of the release sender CPU.
- Every transmitted byte matches the release output. The check compares exact payload lengths and SHA-256, frame and acknowledgement digests per file.
- Hinted elapsed time is at most 102% of release elapsed, allowing a 2% noise margin.
- Hinted elapsed time is at most 90% of the direct elapsed and each literal elapsed separately.

An adequate miss or wrong byte results in STOP. Missing data, out-of-range active pacing, invalid placement or an incomplete schedule can make a comparison INCONCLUSIVE. Acceptable active pacing is 99% to 115% of the exact byte budget. The [monitor](../../tools/dispatch_host.py) samples Windows host activity and available memory approximately every two seconds across the invocation. Guest counters include other work and no process attribution is attempted. No scored timing is repeated, and no outcomes are read before all attempts end.

## Auxiliary writer changes

The registered control is a separate **subset alternating two writers**. An early draft used all three in one cycle. Before any real-data run, revision `8ff9b65` aligned the auxiliary program with the written rule. The timed routes and their decisions were untouched. Use three disjoint eight-file sequences, resetting hints between sequences. FR alternates with AU at zero-based packet positions 0 through 3, AU with FX at 4 through 7, and FX with FR at 8 through 11. The [switch check](../../tools/dispatch_switch.py) compares each original and each wire output with the earlier ordinary release, recording successes or rejected hints. There is no network timing or speed claim in this check. It requires the complete primary schedule first.

## Verification

With recorded measurements these checks use the saved evidence, no original files or network. A checkout containing the exact historical scripts can retain `--check-source`.

```sh
python -m unittest tests.test_dispatch
python tools/dispatch_plan.py
python tools/dispatch_report.py --check --check-source
python tools/dispatch_switch.py --check
node tools/dispatch_audit.cjs --switches
```

The previous flow receipts are required by the screen. To compare the FX projection against the full earlier quarter manifests, supply `--quarter path/to/studies` to `dispatch_plan.py`. The Python and [independent Node reader](../../tools/dispatch_audit.cjs) reconstruct frame and feedback identities, stage order, pacing, writer state and paired decisions from recorded values. This verifies consistency. It cannot prove the elapsed times independently of the host.

A fresh experiment requires a separate isolated historical checkout, the original independently verified data and the trusted local Linux software with matching hashes. The measured stack uses Python 3.14, zlib 1.3.1 and Zstandard 1.5.7 on Linux. For a Windows host with Ubuntu WSL, set up Windows Python with psutil as in the [original experiment](../flow/METHODS.md). Use a new directory without prior score or switch receipts. Never replace historical timing records. After controls, the Windows monitor invokes the sole Linux timing schedule. Only after it exits can the final lines run.

```sh
wsl.exe -d Ubuntu --exec taskset -c 6 python3 -m unittest tests.test_dispatch_codec
wsl.exe -d Ubuntu --exec python3 -u tools/dispatch.py test
python tools/dispatch_host.py --fr cache/relay --au cache/australia --fx cache/quarter
python tools/dispatch_report.py --check-source
node tools/dispatch_audit.cjs
wsl.exe -d Ubuntu --exec python3 tools/dispatch_switch.py --fr cache/relay --au cache/australia --fx cache/quarter
```

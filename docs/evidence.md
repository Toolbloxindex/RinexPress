# Development record and earlier comparisons

[Return to the current recommendation](../README.md) · [Decision guide](copy.md) · [Reproduction](reproduce.md)

These earlier stages explain how the format evolved. Run all commands from the repository root. Read the [source clock study](../studies/stamps/) before interpreting any simulated deadline.

RinexPress is an experimental lossless compressor for archived satellite observations. It restores the bytes of a Compact RINEX observation file, down to missing values, spacing and quality flags. The default command preserves the exact download. A matched gzip recipe can recreate it from the CRX bytes. Otherwise the archive stores the input as-is.

**Version 0.6 adds an optional writer.** Leave it off unless the receiver supports recipe 8. In the application try the larger synthetic file to compare. For a compatible recipient, `python rxp.py pack original.crx.gz copy.rxp --gzip128` or `node tools/copy.cjs prepare originals packet --gzip128` enables it. Unpacking is automatic. An earlier decoder rejects the new archive type.

**Recovery checks.** The [version 0.6 regression](../studies/receiver6/) used 299 archive cases on each of Windows, Linux and WebAssembly. There are 121 distinct source files and 288 distinct archives. All cases recovered the intended bytes. Of the 179 checks that also repacked a file, every result matched. The older native decoders rejected all 46 new recipe 8 objects.

**Try it offline.** Open `RinexPress.html` in the extracted ZIP for the working compressor and field results. Run `python tools/verify_evidence.py` from this folder to recompute the comparisons. The [reproduction guide](reproduce.md) explains how to rerun an earlier build and what the optional Node audit tests.

**Copy a folder.** The ZIP includes a [Node command](copy.md) that runs without compiling the codec. A [24-file exercise](../studies/packet/) reproduced all downloads in Windows and Linux. It saved 45.56% including the index, or 35.94% charging the decoder and command once. The sample was reused, with three deliberately hard cases.

**Check the link speed.** A separate [paced transfer of 16 fresh files](../studies/link/) cut total time about 42% on a 1 Mb/s connection with advance preparation and the receiver already installed. At 5 and 20 Mb/s the existing downloads arrived sooner. Sending the application and including preparation also lost at 1 Mb/s.

**Test a slow uplink.** On [528 new French station files](../studies/quarter/) over two dates, the 128 KiB writer reduced 309,457,473 original bytes to 140,398,137. At 16.5 kb/s with five times the measured sender CPU and a ready receiver, all 528 met the modeled five-minute deadline. Direct transfer met 285. The older writer met 276. A separate set at familiar sites met 127 of 128, including one unavailable file in the denominator. This assumes a gateway that starts promptly at the source. It does not measure when a public archive first made the file available.

**Include receiver setup.** A second [eight-run experiment](../studies/demand/) revisited the earlier 16-file packet with trusted local runtimes on both ends. At a paced 1 Mb/s the full receiver took 86.20–86.25 seconds against 85.89 direct. Building and transferring just the required software took 60.63–60.90 seconds, including preparation and reconstruction. The matching installed GNU gzip route performed similarly. The one-packet result does not cover other writer mixtures.

## Daily evidence

**Consider a limited trial for a verified second copy. Keep the originals.** On 292 new station files, the latest daily study passed both of its targets for BKG and Australia. It stopped in Brazil, where even 59 exact wins in 60 files fell short of the required median improvement. These networks differ in sampling rate, receiver mix and processing.

| Locked study | Samples | Decision | Key observation |
|---|---:|---|---|
| [Transfer · v0.2](../studies/transfer/) | 156 | Stop | The primary 96 delivered files saved 21.00%, below 30%. |
| [New dates and operators · v0.3](../studies/replication/) | 192 | Stop | The 144 BKG deliveries saved 28.00%, below 45%. Their CRX payloads beat the strongest tested comparison for 129 sites, with 11.75% median savings. |
| [Two difficult patterns · v0.4](../studies/edges/) | 87 selected, 192 controls | Go for the specific changes | 32/32 padded and 7/7 zero-heavy payloads improved. Most other inputs were unchanged in length. |
| [European networks · v0.4](../studies/west/) | 144 | Go for the registered test | 53.67% saved on downloads. The 1.13% aggregate lead over the strongest tested alternatives is sensitive to which providers are represented. |
| [Historical writers · v0.5](../studies/writers/) | 192 reused | Development | Two more writers and mode 129 recover all 192 previous downloads. The old decisions stand. |
| [Eight years and two external networks · v0.5](../studies/history/) | 292 | Stop the broad claim | Exact savings versus best comparison had medians of 9.61% at BKG, 13.00% in Australia and 4.52% in Brazil. Only BKG and Australia passed both modes. |

All 784 measured downloads appear in the evidence explorer. Each historical build has its own recovery capabilities. Each set of results describes exactly the revision tested. See the [recovery specification](format.md) and [browser build](offline-demo.md).

The [independent review](../studies/review/) found only a 1.15% aggregate European saving against a practical fixed comparison, SRNX default with Zstandard 19. Full delivery recovery used 8.77 times its measured decoding CPU. The products differ in fidelity and access. A small offsite archive can save too little to justify engineering work.

## Transferring an archive

[High-rate backfill](../studies/relay/README.md) measured 512 quarter-hour files from French stations across eight dates. A serial model including CPU and software transfer saved 25.94% at 1 Mb/s. In the [five-minute deadline test](../studies/window/README.md), at 16.5 kb/s, 469 original downloads would arrive on time compared with 263 direct. That missed the 95% target. All 64 objects on the last date required literal storage. The [native transfer](../studies/native-link/) and [smaller receiver](../studies/receiver/README.md) experiments use the same separate 16 files, with paced localhost traffic. The smaller receiver won at 1 Mb/s with a prebuilt trusted catalog. Charging the full build to this one shipment reduced the advantage below the 10% target.

The [independent fallback study](../studies/preflate/README.md) rechecked 327 exact reconstructions using generic DEFLATE corrections and their storage cost. Without custom writer helpers, every observation text survived a 162-file drill. Recovering the original downloads required GNU gzip for 139 cases. Twelve still needed a matching writer or a backup. A separate [mode 130 trial](../studies/tracks/README.md) improved all eight new mixed-order text files but fell short on effect and specialist wins. This release keeps mode 129.

## Try a local file

After building, use new destination names. The commands work offline.

```sh
python rxp.py pack station.crx.gz -o station.rxp
python rxp.py inspect station.rxp
python rxp.py verify station.rxp --against station.crx.gz
python rxp.py unpack station.rxp -o restored.crx.gz
```

Enable optional writers using `python tools/build.py --gzip --gzip27` with `GO` and `GO27` set to the Go 1.26.12 and 1.27.5 executables. `python tools/build_compat.py` builds the optional classic writer from pinned zlib. `python tools/build_writers.py` adds the two pinned historical helpers. Use `--payload-only` deliberately if the desired data product is the text inside gzip. A missing helper or unrecognized gzip stream can make the default output 88 bytes larger than the original. Check the recipe. See [format and recovery](format.md) and [cross-build checks](../studies/portability/README.md).

## Initial development study

**Development result.** The initial mode 15 prototype ran on six tuning station-days from the [International GNSS Service at BKG](https://igs.bkg.bund.de/root_ftp/IGS/obs/2025/100/). These took 12,243,551 bytes in this format. The smaller of two [Succinct RINEX](https://github.com/entrope/srnx/tree/073cfefda0690195229fc6520d083b8011623e0f) configurations per file took 13,830,989 bytes combined. The original downloads took 23,447,628 bytes. Median paired savings against the specialist were 10.17%. The six examples informed development. They cannot establish performance on other receivers or dates.

## Reproduce the development measurement

Use Python 3.12 and a C99 compiler. From the project root on Linux, run

```sh
python -m pip install -r requirements.txt
python tools/build.py
python -m unittest discover -s tests
python tools/replay_development.py --ablate
```

On Windows install `ziglang==0.14.1` in the same environment and use `python tools/build.py --zig`. Add `--gzip` at build time with **Go 1.26.12** to check gzip recreation. Go 1.27 changed its [DEFLATE output](https://go.dev/doc/go1.27#compressflate). The replay reads six public files, checks both source and payload hashes, repeats the transform and compares with the recorded sizes in [studies/development](../studies/development/). Use `--offline --cache PATH` for pre-existing files. No user data leaves the machine.

## What the codec does

The [Hatanaka format](https://www.gsi.go.jp/common/000045517.pdf) already represents many fields as high-order differences. RinexPress parses those integers directly. It estimates shared motion across satellites at the same epoch and scales phase and Doppler predictions to other frequencies. It detects receiver signal-strength grids, including two distinct rounding rules. It predicts recurring masks and quality flags and records literal exceptions. Each numerical prediction is reversible. An adaptive range code represents the residual magnitude class. Lower bits bypass the model. Zstandard handles the remaining text.

## Limits

This is a research prototype for trusted inputs. Keep original data. The core assumes an in-memory block of at most 256 MiB. It has no random-access index. Succinct RINEX supports indexed access and a different fidelity contract. Both programs exploit cross-frequency prediction. The result here concerns exact CRX bytes and whole-file size. Timing from the Windows development run and Linux comparator run cannot be compared directly. The later transfer and replication studies report CPU and wall separately, with expensive stacked competitors given full credit for smaller output. These results concern a specific server sample and are not an operational guarantee.

Raw station files and external implementations are excluded. [IGS](https://igs.org/data/) and the station operators provide the observations, with distribution by [BKG](https://igs.bkg.bund.de/access). Refer to the source records for data use and acknowledgments.

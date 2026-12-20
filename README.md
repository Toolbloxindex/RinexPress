# RinexPress

RinexPress is an experimental lossless compressor for archived satellite observations. It restores the bytes of a Compact RINEX observation file, down to missing values, spacing and quality flags. The default command preserves the exact download. A matched gzip recipe can recreate it from the CRX bytes. Otherwise the archive stores the input as-is.

## Try a local file

After building, use new destination names. The commands work offline.

```sh
python rxp.py pack station.crx.gz -o station.rxp
python rxp.py inspect station.rxp
python rxp.py verify station.rxp --against station.crx.gz
python rxp.py unpack station.rxp -o restored.crx.gz
```

For the six development files build with `--gzip` and **Go 1.26.12** to enable exact delivery compression. Use `--payload-only` deliberately if the desired data product is the text inside gzip. A missing helper or unrecognized gzip stream can make the default output 88 bytes larger than the original. Check the recipe. See [format and recovery](docs/format.md) and [cross-build checks](studies/portability/README.md).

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

On Windows install `ziglang==0.14.1` in the same environment and use `python tools/build.py --zig`. Add `--gzip` at build time with **Go 1.26.12** to check gzip recreation. Go 1.27 changed its [DEFLATE output](https://go.dev/doc/go1.27#compressflate). The replay reads six public files, checks both source and payload hashes, repeats the transform and compares with the recorded sizes in [studies/development](studies/development/). Use `--offline --cache PATH` for pre-existing files. No user data leaves the machine.

## What the codec does

The [Hatanaka format](https://www.gsi.go.jp/common/000045517.pdf) already represents many fields as high-order differences. RinexPress parses those integers directly. It estimates shared motion across satellites at the same epoch and scales phase and Doppler predictions to other frequencies. It detects receiver signal-strength grids, including two distinct rounding rules. It predicts recurring masks and quality flags and records literal exceptions. Each numerical prediction is reversible. An adaptive range code represents the residual magnitude class. Lower bits bypass the model. Zstandard handles the remaining text.

## Limits

This is a research prototype for trusted inputs. Keep original data. The core assumes an in-memory block of at most 256 MiB. It has no random-access index. Succinct RINEX supports indexed access and a different fidelity contract. Both programs exploit cross-frequency prediction. The result here concerns exact CRX bytes and whole-file size. Timing from the Windows development run and Linux comparator run cannot be compared directly. The independent, cost-matched test is pending.

Raw station files and external implementations are excluded. [IGS](https://igs.org/data/) and the station operators provide the observations, with distribution by [BKG](https://igs.bkg.bund.de/access). Refer to the source records for data use and acknowledgments.

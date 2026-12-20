# Verify the high-rate studies

## Recompute existing results offline

Run the following from the root of a result-bearing checkout. There is no need to download any station data, start a socket or build a codec for these checks.

```sh
python tools/relay_select.py --check
python tools/relay_inventory_check.py --check
python tools/relay_analysis.py --check
python tools/relay_pipeline.py --check
python tools/window_analysis.py --check
node tools/relay_audit.cjs
python tools/native_link.py check
python tools/receiver_trial.py check
```

These checks recompute the decisions from recorded measurements and check the recorded identities. They cannot establish that the hardware or data are still available. To repeat the measurements, use a separate checkout with no prior measurements or build artifacts. Commit `9fc219e` contains all four protocols, input manifests, the size audit and analysis tools before any main-panel timing. Never use a fresh run to replace a published receipt.

The [Node check](../../tools/relay_audit.cjs) is a second implementation for the serial exact-delivery point estimates on the whole panel and each date, plus every primary five-minute arrival. It includes the exact 300-second boundary, missing observations, altered digests and failed text extraction as artificial tests. It reads the stored interval endpoints. Only the Python checks repeat the bootstrap. Use `--serial` for the serial comparison alone or `--test` for the artificial checks.

## Build the measurement system

The measured system used CPython 3.14.4 under Linux x86-64, GCC 15.2.0, GNU binutils, an AVX2-capable host, and [these runtime libraries](../native-link/RUNTIME.md). Keep package sources and compilers separate from the station files. Use the same binary versions for the strict comparisons. Place these source checkouts beside the RinexPress checkout.

- [SRNX](https://github.com/entrope/srnx/tree/073cfefda0690195229fc6520d083b8011623e0f) as `../srnx`
- [BLAKE3](https://github.com/BLAKE3-team/BLAKE3/tree/df610ddc3b93841ffc59a87e3da659a15910eb46) as `../blake3`

Set `GO` to the Go 1.26.12 executable and `GO27` to Go 1.27.5. The [writer builder](../../tools/build_writers.py) fetches the two pinned Go module sets. The [classic writer](../../tools/build_compat.py) and [independent CRX converter](../../tools/crx_reference.py) fetch and check their source archives. Use the scripts' offline or archive options with previously verified caches if needed.

```sh
python3 tools/build.py --gzip --gzip27
python3 tools/build_writers.py
python3 tools/build_compat.py
python3 tools/crx_reference.py
bash tools/build_reference.sh
PYTHONPATH=tools python3 -c 'from pathlib import Path; from compare_headers import build; print(build(Path("../srnx").resolve(), Path("../blake3").resolve()))'
python3 tools/relay_package.py
python3 tools/relay_compare.py --smoke
```

The reference build also rebuilds the native transform with `-march=native`. Keep that order. The optional corrected loader changes one condition for the continuation of an observation-type line. Its use is recorded per case.

## Repeat the main comparison and the independent epoch audit

The [IGN RGP](https://rgp.ign.fr/DONNEES/serveurs.php) listings and selection are frozen. The fetch checks 528 named files against the [pinned identities](inputs.json), including 16 reserved for the last two experiments. It can stop if public data have moved or changed. Use `--offline` to verify an existing complete `cache/relay`. The two-worker comparison uses only the 512 main records. It saves completed checkpoints in `cache/scores-relay`.

```sh
python3 tools/relay_select.py --check
python3 tools/relay_fetch.py
python3 tools/relay_compare.py --jobs 2
python3 tools/relay_analysis.py
python3 tools/relay_pipeline.py
taskset -c 6 python3 tools/window_epochs.py
python3 tools/window_analysis.py
```

The [epoch check](../window/METHODS.md) expands the original files independently of the timed compressor. It uses the same 512 observations for a separate time target. Neither this model nor the illustrative file-by-file overlap calculation changes the main gates.

## Repeat the two local transfer sequences

These scripts require a matching complete software package SHA-256 of `46526979610426f5e63c3f8ec1435f4137ffef2d813e243c1c03452e4bd3cdd6`. The first experiment uses that complete package. The second builds all 32 compatible writer subsets locally. It verifies the complete subset against the same pin. Both commands restrict TCP to 127.0.0.1. Received software is accounted for, compared to trusted bytes, and never executed. Only an independently trusted local copy supplies code.

```sh
taskset -c 6 python3 tools/native_link.py test
taskset -c 6 python3 tools/native_link.py run --cache cache/relay
taskset -c 6 python3 tools/receiver_trial.py test
taskset -c 6 python3 tools/receiver_trial.py run --cache cache/relay
```

The original timing used logical CPU 6 alone. On a different system, record the available processor used. Both runners require fresh destinations. They save the time series, environment and decisions in `build/native-link` and `build/receiver-study`. For the offline checks on a fresh replay checkout, copy only the top-level JSON files from those directories into `studies/native-link` and `studies/receiver` respectively. Keep the two original source directories, all raw data, binaries and transfer objects outside version control.

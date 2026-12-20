# Stronger reference methods and replay

The embedded [panel](selection.json) takes the first originally assigned file on each of 32 [West](../west/) and 64 [historical](../history/) dates. The first three dates within each of the eight services also receive the expensive controls. All five West literals are measured separately with those controls. There are 101 distinct site codes. Every record is from an earlier study. This experiment supplies a robustness check for a particular claim about exact CRX text size, with no new geographical or temporal evidence.

The [plan](plan.json) predated the historical results. The [selection code](../../tools/rival_select.py) and [input manifest](selection.json) were frozen at `d85683b`. The timing and analysis tools were frozen at `5446512` and `3ba80f4`. The natural mixed-order study uses the same standard controls on its separate panel.

## What each reference can recover

**Original delivery** preserves the entire published gzip file. The no-work baseline keeps that file. RinexPress delivery additionally verifies extraction of the exact CRX bytes. **Text** preserves the bytes produced by gunzip. Generic encoders and the RinexPress text modes operate on those bytes. **Observation equivalence** uses [SRNX](https://github.com/entrope/srnx/tree/073cfefda0690195229fc6520d083b8011623e0f). Both the encoded stream and its decoded RINEX output must pass the pinned observation comparator. SRNX can preserve observation content while changing text format. Its indexing is available on direct output. An outer compressor must first be removed to regain that access.

The reference receives the smallest verified object for each file, ignoring method tags, software, overhead for discovering the winner and any stricter delivery contract. Thus a loss against the minimum need not imply a better way of supplying an original gzip copy. A win does not imply a better choice for a reader needing fast access or only individual observations.

## The comparison sets

| Level | Cumulative choices | Increment |
|---|---:|---|
| Prior | 16 | Published gzip, gzip 9, XZ 6, Zstandard 9 and 19 and Brotli 9 on CRX, two direct SRNX presets and four stacks on each |
| Orders | 21 | A third direct SRNX stream with all eligible SOC2 orders and its four stacks |
| Standard | 25 | PPMd on CRX and on each of the three SRNX streams |
| Deep | 37 | XZ 9 extreme, Zstandard 22 and Brotli 11 on CRX and on each of the three SRNX streams |

The four basic stacks apply XZ 6, Zstandard 9 or 19, or Brotli 9. [PyPPMd 1.3.3](https://pypi.org/project/pyppmd/1.3.3/) uses variant I, maximum order 8 and 64 MiB. The [build script](../../tools/rival_build.py) verifies the exact Linux wheel digest and extracts a local copy. Every stacked stream must decompress to its exact SRNX input. The original source and text identities are independently checked for each file.

The two upstream encoders use the default and `--order-search=scan --order-margin=off --pred-margin=off`. The [upstream scan code](https://github.com/entrope/srnx/blob/073cfefda0690195229fc6520d083b8011623e0f/bin/rnx2srnx.c) can stop after two successive non-improving orders. The third encoder is an experimental local build. Its sole order-search change raises that cutoff to eight in the first scan loop within `rice_select_order`. The loop cannot reach eight non-improvements among orders 1 through 7. Other conditions, including the available sample count, still apply. The change concerns SOC2. It leaves the alternate SOCD search alone and makes no claim to a globally optimal SRNX encoding.

The [reader fallback](../../tools/rival_bench.py) tries both upstream presets together on original CRX. If necessary it next tries CRX2RNX 4.1.0 expansion with space-padded satellite numbers normalized. Only when both routes fail can it retry with the [local header continuation correction](../../tools/compare_headers.py). The first fully successful pair determines the common loader and input for all three SRNX encoders. Failed attempts remain in the records.

Every control at a level must verify to count as a complete pair. The [analysis](../../tools/rival_analysis.py) includes incomplete cases in the denominator of the strict win requirement. Size effects require complete pairs. The incremental results compare successive levels on exactly the same eligible rows. In addition to original source digests, the analysis compares mode 129 archive digests and every previously available specialist size against the old measurements.

## Time and verification

One worker runs all methods sequentially on each file and rotates the order of the candidate, reference and generic blocks. Two Linux workers process disjoint queues on separate logical processors, with a two-GiB address space limit per worker. The script sets Go’s process count to one. Each timed codec call uses a 120-second soft alarm. The registered elapsed limit for the full reference panel is seven hours. A terminal candidate error prevents resumption. Only fully written, matching prior receipts can be reused after interruption.

Stage costs include temporary-file operations and child CPU. Sequential stacks add the measured work of both stages and successful input conversion on encode where used. They omit the cost of unsuccessful attempts and of choosing the smallest compressor. Extraction of exact CRX from a delivery archive is timed as a separate path. The whole worker duration includes reference checks. Timings are descriptive on a shared host.

## Verify the archived results

These commands read existing measurements. A combined checkout needs both previous measurement files. In an isolated branch use `--history-study PATH_TO_HISTORY` on the second command to supply a directory containing its `measurements.jsonl`.

```sh
python tools/rival_select.py --check
python tools/rival_analysis.py --check
```

## Run again from the frozen build

Use a fresh checkout of `3ba80f4` on Linux x86-64 with AVX2, CPython 3.14 and the same compiler, libraries and Go versions. Set `GO` to Go 1.26.12 and `GO27` to Go 1.27.5. Place [SRNX](https://github.com/entrope/srnx/tree/073cfefda0690195229fc6520d083b8011623e0f) and [BLAKE3](https://github.com/BLAKE3-team/BLAKE3/tree/df610ddc3b93841ffc59a87e3da659a15910eb46) at those revisions in sibling directories named `srnx` and `blake3`. Preserve the reference repositories’ Git metadata. Use the original local cache or reacquire the registered original files from the earlier manifests, subject to availability.

```sh
python3 tools/build.py --gzip --gzip27
python3 tools/build_compat.py
python3 tools/build_writers.py
python3 tools/crx_reference.py
bash tools/build_reference.sh
python3 tools/rival_build.py
python3 tools/rival_compare.py --smoke
```

The build’s first run can fetch public dependencies. For a cached wheel under `build/vendor`, use `python3 tools/rival_build.py --offline`. The build logs included a possible formatting truncation warning from the upstream comparator. As a safeguard, check both coded and decoded status for every specialist record. An early synthetic smoke run rejected misplaced version text in the artificial CRINEX header. The corrected synthetic fixture passed all 40 paths before real measurements. No station data were edited.

For the trial, use the directory containing each set of original downloads, and the historical results directory containing its existing measurement file. The final command creates a new set of results outside the original study. CPU and elapsed times will differ.

```sh
python3 tools/rival_select.py --check
python3 tools/rival_compare.py --jobs 2 --west cache/west --history cache/history
python3 tools/rival_analysis.py --history-study PATH_TO_HISTORY --out build/rival-replay
```

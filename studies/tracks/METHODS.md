# Finding natural mixed-order inputs before measuring them

The [pilot](../orders/) isolated a size inversion on mixed-order [Compact RINEX](https://www.gsi.go.jp/common/000045517.pdf#page=8) records. A lower-order numeric channel can accumulate very large residuals if integrated as though it had order three. Mode 130 reads the order declared at an arc reset. It handles orders zero through three explicitly and retains the reversible legacy path for larger orders. The encoder has no list of favored stations or receivers.

The implementation was fixed at `0687adf`. The [registered confirmation](plan.json) asks whether **new** codes with mixed reset declarations reproduce an effect as large as the Spanish repair. It also checks that ordinary codes retain their compression and that legacy text mode 129 is unchanged. Mode 129 remains the default in the measured build.

## Selection

We used public filenames from [RGAPA](https://rgapa.cartografia.asturias.es/postproceso.html), [ERGNSS](https://www.ign.es/web/gds-gnss-datos-rinex), [ITACyL](https://ftp.itacyl.es/Red_GNSS/Informacion/ayuda_descarga_ftp_RINEX_v3.pdf), [ISPRA](https://gnss.isprambiente.it/handbook-cli/) and [GRAFCAN](https://gnss.grafcan.es/RNX3/). Each eligible product is a daily RINEX 3 observation file sampled every 30 seconds. Directory availability and a schedule fixed in [the selector](../../tools/track_select.py) limit the geographic and seasonal scope. Earlier listing checks also found FReDNet and SPIN inaccessible at the time. This is a targeted test of file layouts.

The plan and date schedule were locked in `29c035a`, before observing any of these files. The [screening list](screening.json) excluded 1,455 earlier codes, including prefix-only probes, and 151 prior dates from new-site selection. For each of five providers, salted hashing assigned at most 64 unseen station codes and one specific date for each code. Three earlier Spanish codes were assigned up to four additional dates as a separate transfer check. [The inventory audit](INVENTORY.md) records the absent SPAB date and five unavailable directories. No replacements were allowed.

For each of 116 new and 11 repeated station-days we read the first 32,768 compressed bytes. We counted numeric observation resets in the first epoch only. Clock and flag fields were excluded. The frozen [prefix records](prefixes.json) give all counts and the identity of each prefix. Each candidate for a new mixed case needed at least 24 numeric reset declarations, including at least eight at order three and eight at lower orders. Ordinary required at least 24 declarations, all at order three. We accepted up to 24 mixed, up to six ordinary per provider, up to eight other lower-order and all repeated station-days by a fixed rule. No compressor or compressed-size threshold entered selection.

| First-epoch category | Fresh screened | Fresh retained | Repeated retained |
|---|---:|---:|---:|
| Mixed | 8 | 8 | 9 |
| Ordinary | 108 | 30 | 2 |
| Other or unusable | 0 | 0 | 0 |

All 127 range requests returned 206, totaling 4,161,536 bytes. The [49 selected files](selection.json) were frozen in `e6ef3ee` and their [input hashes](inputs.json) in `ea08a30`. Both downloads and CRX texts were new against 877 previous complete records. All prefixes were checked again against the full downloads. No temporal example enters the new-site decision. The [signal diagnostic](CHANNELS.md), specified after selection and before timing, illustrates exactly how the two mixed groups differ.

## Products, controls and thresholds

The [Linux scorer](../../tools/track_compare.py) measures mode 129 and 130 on CRX and mode 130 on the original download with v0.5 writer support. All are verified byte for byte. Every exact archive must also return its CRX text. The pre-change mode 129 implementation from `98bf1fb` is compiled under a separate module name. On every record, the scorer compares its text archive digest with that from the newer implementation forced to mode 129.

Each record receives the [25-choice standard comparison](../rivals/METHODS.md), including two upstream SRNX presets, an experimental SOC2 order search and a PPMd stack on each stream. Only fully verified comparisons qualify as pairs. Incomplete pairs remain in the denominator of the win requirement. The analysis uses the smallest eligible alternative without any selection cost and also reports default SRNX followed by Zstandard 19.

The [registered decision](../../tools/track_analysis.py) needs at least four fresh mixed sites across three dates, at least 20 fresh ordinary controls, and at least 90% complete pairing among mixed cases. To pass, at least 75% of all fresh mixed cases must cut text size by half compared with mode 129. No fresh mixed or ordinary text archive may increase in size. Paired text archives must beat the minimum in total and win strictly on at least 75% of all fresh mixed sites. The exact delivery decision additionally requires at least 40% total saving against published gzip and a positive total margin over the paired minimum. The sample is too narrow for a general population estimate.

The [exchange subset](../../tools/track_exchange.py) takes the first mixed and ordinary fresh examples in each service where present, and the first assigned file for each repeated code. Windows creates both mode 130 archives for all nine selected entries. Linux and Node/WebAssembly restore the actual files and regenerate identical archives. Each must agree with the Linux scoring digests. Native and WebAssembly paths share the underlying C codec.

## Reproduce

Use a combined checkout with the measured results to verify the selection and calculations offline. The first command uses the archived inventory and prefix records when present.

```sh
python tools/track_select.py
python tools/track_analysis.py --check
```

For a new measurement, use an isolated checkout of `3f3db24`. Follow the [common reference build](../rivals/METHODS.md) through `python3 tools/rival_build.py`. Use the same versions of Go, C compilers, Linux CPython and native dependencies. Fetch only the pinned input files. The legacy build reads the original source through Git. Alternatively pass `--legacy-source PATH_TO_98BF1FB` to `--prepare`.

```sh
python3 tools/track_fetch.py
python3 tools/track_compare.py --prepare
python3 tools/track_compare.py --smoke
python3 tools/track_compare.py --jobs 2
```

Build both Windows native and browser versions, sharing files with Linux. Use Zig 0.14.1 and the same two Go versions. Then create the physical archives on Windows.

```sh
python tools/build.py --zig --gzip --gzip27
python tools/build_compat.py --zig
python tools/web_compile.py
python tools/build_writers.py --web
python tools/track_exchange.py
```

Restore and regenerate on Linux with `python3 tools/track_exchange.py --restore`. Run these last commands on Windows, preserving the original receipts in a different checkout.

```sh
node --max-old-space-size=150 tools/track_exchange.cjs
python tools/track_analysis.py --out build/tracks-replay
```

The timing budget is four hours from first panel launch, with two single-CPU workers. Timing, compilation, exchange and verification costs are distinct. Raw observations, local compiler caches and binaries are excluded from this repository.

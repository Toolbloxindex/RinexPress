# Historical writer challenge · methods and replay

## Inputs

The [locked plan](plan.lock.json) and [selection](selection.json) predate inspection of the selected files. [Public file lists](inventory.json) supplied the names. The [selection routine](../../tools/history_select.py) ranks eligible names by salted SHA-256, with a fixed set of exclusions for earlier diagnostics and no repeat of a four-character site code. It rejects previous test dates. Listing availability and the choice of dates can affect the sample.

| Distributor | Product | Allocation | Prior site exposure |
|---|---|---|---|
| [BKG IGS archive](https://igs.bkg.bund.de/access) | Daily 30-second observation files | 4 sites on each of 40 days, 5 dates per year from 2019 through 2026 | 124 full files on other dates, 35 screened prefixes, 1 new |
| [Geoscience Australia](https://data.gnss.ga.gov.au/docs/home/gnss-data.html) via [public S3](https://data.gnss.ga.gov.au/docs/rinex-file-s3/v1.0/s3-access.html) | Daily 30-second observation files | 6 sites on each of 12 dates in 2024–2026 | 72 new |
| [IBGE's Brazilian RBMC](https://www.ibge.gov.br/geociencias/metodos-e-outros-documentos-de-referencia/outros-documentos-tecnicos-geo/16258-rede-brasileira-de-monitoramento-continuo-dos-sistemas-gnss-rbmc.html) via the [RINEX 3 archive](https://geoftp.ibge.gov.br/informacoes_sobre_posicionamento_geodesico/rbmc/dados_RINEX3/) | Daily 15-second observation files | 5 sites on each of 12 dates in 2024–2026 | 60 new |

The two external sets exclude all 1,322 previous site codes, including prefix-only probes. The BKG set measures transfer across dates. All 292 [input records](inputs.json) have unique original and CRX identities, with no digest shared with the 585 earlier files examined. A site code is an operational identifier. Independence of equipment, ownership or physical location would require additional evidence. Data providers and station operators retain responsibility for the original observations. This experiment distributes no station files.

## Products, references and costs

**Exact delivery** requires recovery of every original gzip byte and also the exact underlying [Compact RINEX text](https://www.gsi.go.jp/common/000045517.pdf). A verified matching writer lets the encoder retain the original gzip header plus compressed CRX. Otherwise it keeps the complete original and adds an 88-byte frame. This version adds two [historical writers](../writers/). A match records byte equality for that file without identifying which program the distributor ran.

**Text only** means exact CRX bytes after gzip expansion. **Observation equivalence** uses the upstream [SRNX](https://github.com/entrope/srnx/tree/073cfefda0690195229fc6520d083b8011623e0f) comparator on both the encoded observations and the independent decoder's output. No extra bytes are charged for reproducing CRX layout or the original delivery in this comparison. Direct SRNX also supports indexed access. A whole-file second pass adds a decompression step.

The per-file minimum gives alternatives the benefit of the smallest verified size among the existing download, gzip 9, XZ 6, Zstandard 9 and 19 and Brotli 9 on CRX, two direct SRNX presets and four further non-gzip passes on each SRNX stream. Both direct presets must verify for a paired comparison. Missing pairs cannot count as wins. The locked plan uses the word “exhaustive” for the second preset. The actual command uses `--order-search=scan --order-margin=off --pred-margin=off`. The [pinned code](https://github.com/entrope/srnx/blob/073cfefda0690195229fc6520d083b8011623e0f/bin/rnx2srnx.c) can stop after consecutive non-improvements. This is the upstream scan preset.

The reference first tries the unmodified reader directly, then CRX2RNX 4.1.0 expansion with space-padded satellite numbers normalized where necessary. Only if both routes fail to verify the pair can the [loader correction](../../tools/compare_headers.py) retry them. The correction terminates the header continuation check when the last observation type fills slot thirteen. The [scorer](../../tools/west_compare.py) retains rejected attempts. Original downloads and the RinexPress input are unchanged.

Each timed record runs on one logical CPU. Two workers split IDs by parity. CPU includes child processes. Full worker timing includes verification and comparison work. The registered speed checks use wall time on CRX byte counts, in decimal MB/s. The registered cost ratio divides delivery encode CPU by the upstream scan encode CPU. Conversion costs are excluded from that ratio. Methods rotate across records.

## Uncertainty and supplemental comparisons

The primary [analysis](../../tools/history_analysis.py) resamples dates and then sites within provider 10,000 times, with seed 20261221. The reported intervals are percentile ranges. There is no adjustment for multiple narrower decisions. Every provider must qualify for a broad pass. A passing text result by itself cannot support a claim about exact gzip delivery.

The [supplement](../../tools/history_sensitivity.py) has no effect on a registered gate. Its simpler observation competitor applies default SRNX followed by Zstandard 19, summing both measured encoding and decoding stages. Successful conversion overhead is recorded separately. It also examines keeping the smaller of an archive and existing download, reports per-model results, and repeats date and site resampling for total byte differences. The sensitivity excluding the local compiler window uses each successful worker start, recorded to one-second precision, plus its measured duration and up to one extra second to include possible overlaps. Shared-host activity outside that period remains possible.

## Reproduce

From a checkout with the recorded results of both the West and historical studies, run the two commands below. The checks use stored measurements only.

```sh
python tools/history_analysis.py --check
python tools/history_sensitivity.py --check
```

With a separate West checkout, give the second command `--west-study PATH_TO_WEST_RESULTS` pointing to its `studies/west` directory. For new measurements, use a separate checkout at `c63c988` with the original v0.5 build, Linux and Windows sharing the project files. Use the pinned [SRNX](https://github.com/entrope/srnx/tree/073cfefda0690195229fc6520d083b8011623e0f) and [BLAKE3](https://github.com/BLAKE3-team/BLAKE3/tree/df610ddc3b93841ffc59a87e3da659a15910eb46) repositories as siblings. Set `GO` to Go 1.26.12 and `GO27` to Go 1.27.5. Use the Python and compiler versions in the recorded host environment.

```sh
python3 tools/build.py --gzip --gzip27
python3 tools/build_compat.py
python3 tools/build_writers.py
python3 tools/crx_reference.py
bash tools/build_reference.sh
PYTHONPATH=tools python3 -c 'from pathlib import Path; from compare_headers import build; print(build(Path("../srnx").resolve(), Path("../blake3").resolve()))'
python3 tools/history_select.py
python3 tools/history_fetch.py
python3 tools/history_compare.py --jobs 2
python3 tools/history_analysis.py
```

The fetch validates the manifest and can stop if public files have moved or changed. For the physical exchange, build Windows native libraries and both browser and native versions of the optional writers. The browser build additionally requires Zig 0.14.1 and Node. Run the first five lines on Windows and the final restore on Linux against the same generated archives.

```sh
python tools/build.py --zig --gzip --gzip27
python tools/build_compat.py --zig
python tools/web_compile.py
python tools/build_writers.py --web
python tools/exchange.py --study history
python3 tools/exchange.py --restore --study history
```

Finally run `node --max-old-space-size=150 tools/exchange.cjs history` on Windows. The registered exchange compares one station per date and both archive forms. The Windows and Linux paths use the same Python logic. WebAssembly has independent JavaScript framing but shares C prediction code.

# New years, stations and operator · v0.3

**Stop for the combined decision.** The branch correctly restored all 192 delivered files and every underlying Compact RINEX (CRX) file. The proposed second Go writer covered only part of the [BKG sample](https://igs.bkg.bund.de/root_ftp/IGS/obs/). Across 144 sites, 545,041,700 bytes became 392,433,998. The 28.00% reduction missed the 45% gate. A two-stage bootstrap over dates and sites gave a 95% interval of 15.67% to 40.73%. All results in this study use the original mode 127 even if a later release can compress the same files better.

## Where the archive fails

The program regenerated 36 BKG deliveries with Go 1.26.12 and 40 with Go 1.27.5. It kept the other 68 literally and charged 88 extra bytes apiece. The non-literal share was 52.78%, below 85%. Coverage varied sharply by year.

| BKG year | Recreated gzip streams | Literal copies |
|---|---:|---:|
| 2023 | 1 | 31 |
| 2024 | 11 | 21 |
| 2025 | 32 | 0 |
| 2026 | 32 | 16 |

Against the best verified comparison per file, the median BKG delivery was **37.93% larger**. Volume was 44.13% larger. Just 68/144 files and 9/18 date medians won. ALAC was the worst delivery, 146.89% larger. The 95% resampling interval for the median saving was −90.76% to +9.50%. The sign is uncertain but the decision under the recorded thresholds is clear.

The external [Geoscience Australia](https://data.gnss.ga.gov.au/docs/rinex-file-s3/v1.0/s3-access.html) sample matched a zlib writer at all 48 sites. Exact volume fell from 179,423,773 to 82,240,680 bytes, a 54.16% saving. It beat the best comparison for 44 files with a 12.30% median gain and a positive median on each of six dates. These delivery outcomes were exploratory. The registered GA gates concerned the payload.

## Where the observation text wins

The payload archive restores every byte of the CRX text. It does not promise to recreate the outer gzip stream. The comparison chooses the smallest of the downloaded object, five generic alternatives on that text, two [SRNX](https://github.com/entrope/srnx/tree/073cfefda0690195229fc6520d083b8011623e0f) presets and eight combinations of those presets with further compression. Recovered observations from both SRNX presets had to pass the upstream comparator. Nine BKG and three GA files needed a converted input for the reference. We gave the reference full credit for its smaller output without charging it for conversion, text layout or gzip recovery. Direct SRNX also supports random access, an important advantage. Compressing the whole SRNX stream a second time generally requires another decompression step before such access.

| Provider | Wins / pairs | Median saving vs best | Date/site 95% interval | Total saving | Median vs direct SRNX | Median vs generic incl. original |
|---|---:|---:|---:|---:|---:|---:|
| BKG | 129 / 144 | 11.75% | 9.49% to 13.93% | 10.79% | 15.37% | 48.10% |
| GA | 44 / 48 | 12.30% | 6.25% to 20.74% | 11.43% | 15.94% | 48.96% |

Every date had a positive payload median. With only direct reference inputs, the median gain was 12.59% on 135 BKG pairs and 12.46% on 45 GA pairs. All twelve converted inputs were losses. The worst text results were USN9 at BKG (49.25% larger) and HKCL at GA (51.69% larger). These are different from some delivery losses. In the summary JSON the field `worst` identifies the worst *delivery* site, and `worst_payload_gain` is the minimum over text sizes independently.

| Provider | First receiver field | Files | Gzip recreated | Delivery wins | Payload wins | Median payload saving |
|---|---|---:|---:|---:|---:|---:|
| BKG | SEPT | 67 | 25 | 25 | 66 | 12.97% |
| BKG | TRIMBLE | 31 | 24 | 16 | 22 | 3.49% |
| BKG | JAVAD | 21 | 13 | 13 | 19 | 12.69% |
| BKG | LEICA | 20 | 11 | 11 | 18 | 13.13% |
| BKG | CHC | 1 | 1 | 1 | 1 | 6.17% |
| BKG | NOV | 1 | 0 | 0 | 0 | −49.25% |
| BKG | PANDA | 1 | 1 | 1 | 1 | 10.93% |
| BKG | STONEX | 1 | 1 | 1 | 1 | 11.94% |
| BKG | TPS | 1 | 0 | 0 | 1 | 3.33% |
| GA | TRIMBLE | 19 | 19 | 16 | 16 | 5.96% |
| GA | LEICA | 17 | 17 | 16 | 16 | 12.78% |
| GA | SEPT | 9 | 9 | 9 | 9 | 12.31% |
| GA | TPS | 3 | 3 | 3 | 3 | 19.29% |

A four-character station code is a proxy for an independent unit. The 192 codes and 24 dates differ from earlier experiments. Some sites may share equipment, data paths or local conditions. Bootstrap intervals describe this sample. Single-site results support no brand-wide claim.

## Speed and costs

Median BKG wall throughput on the original CRX byte count was 23.22 MB/s encode and 25.00 decode in text mode, or 13.76 and 16.82 in delivery mode including fast literal copies. Median CPU seconds per BKG text were 0.375 and 0.345 versus 2.182 and 0.150 for the SRNX scan preset with both margins off. The median paired delivery-encoder CPU ratio to that preset was 0.297. This does not imply a universal speed advantage, especially on restore or random reads. Computer load was shared.

Source acquisition took 201.16 seconds, 724,465,473 bytes. The two-worker Linux comparison first ran 193.84 seconds until a host memory guard paused work. It resumed on the same nine complete receipts with the normal 1536 MiB floor and ran another 3858.65 seconds. No incomplete attempt contributed a result. Filtering to first attempts gives the same figures. Summed method CPU on completed receipts was 7962.27 seconds, excluding acquisition, compilation and cross-checks. **0 Colab CU**.

## Audit

The [protocol](plan.lock.json) was committed at `1cd1134` before acquisition, the encoder at `806b7ae`, selection and analysis at `133953b`, and the [input manifest](inputs.json) at `0eeb80b` before comparison. The first complete [table](by_site.csv), [measurements](measurements.jsonl), [summary](summary.json) and independent [audit](audit.json) are at `f31d285`. Run the following from the root with Python and Node.

```sh
python tools/replication_analysis.py --check
node tools/audit.cjs replication
```

For a new measurement, use a separate checkout with the v0.3 encoder and both pinned Go builds. Never replace the original receipts with the results of a newer implementation.

## Physical file exchange

We fixed the first and sixth station in each date before examining scores (commit `a541d0d`). A Windows build regenerated both the archived delivery and the archived CRX payload for each of the 48 sites. Linux unpacked those 96 files. The browser engine running in Node decoded the same files and independently regenerated identical compressed bytes. The sample includes 16 literal copies, 10 Go 1.26.12 streams, 10 Go 1.27.5 streams and 12 zlib streams. This is cross-platform agreement with shared algorithm code. It does not substitute for an independent implementation of the prediction model. The [receipts](cross/) can be reconciled with `python tools/cross_audit.py replication`. The three passes used 160.42, 96.98 and 263.76 seconds of wall time respectively. Native parent CPU excludes subprocesses.

# Testing two rare observation patterns

**Both targeted changes passed the registered primary test.** All three encoders reproduced each of the 87 CRX payloads. These comparisons concern the inner lossless representation. They do not measure replication of the outer gzip stream.

| Input stratum | Test | Files | Dates | Smaller | Median bytes saved | Resampled 95% interval | Total before → after |
|---|---|---:|---:|---:|---:|---:|---:|
| Space-padded ID | 129 vs 128 | 32 | 13 | 32 | 29.11% | 27.20 to 30.70% | 68,553,605 → 48,669,129 |
| Frequent explicit zeros | 128 vs 127 | 7 | 4 | 7 | 30.22% | 26.93 to 36.88% | 16,414,023 → 11,270,913 |
| Neither pattern in prefix | 129 vs 127 | 48 | 16 | 3 | 0% | 0 to 0% | 78,015,115 → 78,010,493 |

The padding change lets the predictor use a satellite name written with a blank instead of a leading zero. The epoch text never changes. The numeric change avoids treating repeated explicit zeros as useful anchors for predicting nearby channels. No observation is dropped. See the [earlier zero pilot](../sparse-zero/summary.json) and [space pilot](../space-ids/summary.json).

## What the sample represents

We used one public daily 30-second mixed observation file at each of 824 previously unused four-character codes across 18 new dates. The sources are BKG [IGS and EUREF](https://igs.bkg.bund.de/) and [Geoscience Australia](https://data.gnss.ga.gov.au/docs/home/gnss-data.html). Date and station selection and all primary decisions were committed before inspecting a fresh prefix. On 20 December 2026, every requested 32 KiB of compressed input was available. Of the 824 prefixes, 45 had space-padded satellite numbers, seven were rich in explicit zero resets, 551 met the ordinary-control criteria and 221 fell in between. None had both patterns. See [frozen protocol](plan.json), [classified prefixes](prefixes.json) and [selection](selection.json).

The hash-ranked sample deliberately overrepresents uncommon formats. It does **not** estimate average gains across an archive. All padded examples in the test came from Trimble receivers, including 21 in Australia, seven IGS and four EUREF. The smallest improvement was 2.05% at MAN2. The seven zero-rich records came from five Trimble and two Leica receivers. Their worst improvement was 25.59% at VARS. Only four dates contribute to that interval. The 48 controls covered six manufacturers. Three were slightly smaller, 45 tied and none grew. A prefix cannot rule out problems later in a file.

Windows single-worker CPU time including restoration was 1.112 times the previous mode on padded stations, 0.962 times on the zero-heavy group and 1.000 times on controls. All 317,055,944 input bytes and 814,327,772 underlying payload bytes are represented by hashes. No station data is redistributed here.

## Replay

From the repository root, recompute decisions from the retained receipts with `python tools/edge_analysis.py --check`. To repeat the measurements in the original environment, build the codec at revision `e1a82e2661e82426f53503ce3975a7f2a4ba8e2c` and run the commands below. Exact source, payload and compressed archive sizes are auditable. Machine timings vary.

```sh
python tools/edge_select.py
python tools/edge_fetch.py
python tools/edge_test.py
python tools/edge_analysis.py
```

The selector replays the cached classifications by default. On an empty local cache, `python tools/edge_select.py --recheck` will also re-read the prefixes. Full retrieval validates the original hashes and each prefix. Study files at this revision preserve the initial run. The separate delivery comparison uses its own unchanged version 0.3 bytes and thresholds.

## Secondary sample and default choice

**Go for both predictor changes.** After closing the separate 192-site [replication study](../replication/), the preset secondary comparison restored every input in both modes. All 192 mode 127 compressed-file hashes from the Windows run matched the Linux originals. Neither service exceeded the preset 0.1% inflation tolerance.

| Service | Files | Smaller / tied / larger | Before → after in bytes | Total saving | Worst growth | Encode + decode CPU ratio |
|---|---:|---|---:|---:|---:|---:|
| BKG | 144 | 15 / 120 / 9 | 242,912,452 → 237,893,228 | 2.066% | 0.0033% | 1.016 |
| GA | 48 | 6 / 40 / 2 | 82,240,200 → 80,636,924 | 1.950% | 0.00005% | 1.014 |

Most files were unchanged in length. The two settings used 339.89 CPU seconds and 345.93 wall seconds together on Windows. The [secondary table](secondary_by_site.csv) covers the whole earlier panel, independently of the prefix sample. Running `python tools/edge_analysis.py --secondary --check` reconciles the results. A descriptive join to the prior specialist comparison puts the newer payload below the previous minimum on 137/144 BKG files and 46/48 GA files. This secondary join does not replace the earlier measured contest.

Separate cross-platform checks for the 87 primary files passed. Use `python tools/edge_bridge.py`, `node tools/edge_bridge.cjs` and `python tools/edge_bridge.py --restore` with the original code, data and web build to repeat physical file transfers. The native and browser implementations share the numerical C predictor.

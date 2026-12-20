# Historical writers · 292 daily downloads

**The broad claim stops.** On Geoscience Australia’s 72 previously unseen sites and BKG’s 160 older and newer station files, both the text and exact-delivery tests pass. On Brazil’s 60 previously unseen RBMC sites, the text archives beat the per-file minimum 60 times and exact delivery wins 59 times. Yet the median savings there fall short of the required effects. This failure stands even though exact copies use about half the original download volume for all three services.

Choose the product first. The exact archive recreates the original gzip object and the CRX text. The text archive preserves only the latter. An archive that needs observations alone has a strong, substantially faster-to-read alternative in default SRNX followed by Zstandard 19.

See the [registered plan](plan.json), [methods and reproduction](METHODS.md), [site table](by_site.csv), [measurements](measurements.jsonl), [decision calculations](summary.json) and [supplemental checks](sensitivity.json).

## Registered tests

All 292 files restored exactly in both forms. Each came from a distinct station code. The comparison gives competing formats the smallest verified size per file, including observation-equivalent SRNX outputs. They are allowed to lose original text formatting and gzip bytes. Against this demanding reference, a positive percentage means a smaller RinexPress result. Wins use all acquired stations as denominator, including the unpaired site. Medians and total comparisons against the minimum use verified pairs only. The gross download comparison includes every station.

| Exact delivery | BKG, 30 s | GA, 30 s | RBMC, 15 s |
|---|---:|---:|---:|
| Original bytes | 581,634,148 | 279,291,394 | 266,449,064 |
| Archive bytes | 268,502,668 | 125,271,313 | 129,973,440 |
| Gross saving | 53.84% | 55.15% | 51.22% |
| 95% interval | 51.52–55.62% | 54.11–56.42% | 47.73–53.21% |
| Recreated without a literal copy | 153/160 | 72/72 | 59/60 |
| Verified comparison pairs | 159/160 | 72/72 | 60/60 |
| Median vs minimum | 9.61% | 13.00% | **4.52%** |
| 95% interval | 7.08–12.61% | 7.51–21.65% | 3.78–4.91% |
| Total saving vs minimum | 8.86% | 13.49% | 2.15% |
| Strict wins | 140/160 | 70/72 | 59/60 |
| Dates with positive median | 37/40 | 12/12 | 12/12 |
| Median encode CPU / SRNX scan CPU | 0.631 | 0.582 | 0.645 |
| Decision | Pass across dates | Pass on new sites | **Stop** |

| CRX text only | BKG | GA | RBMC |
|---|---:|---:|---:|
| Uncompressed CRX bytes | 1,445,546,643 | 709,459,057 | 690,342,659 |
| Archive bytes | 258,735,210 | 125,270,593 | 127,165,356 |
| Median vs better direct SRNX | 14.54% | 18.50% | **6.55%** |
| Median vs minimum | 10.37% | 13.00% | **4.52%** |
| 95% interval vs minimum | 7.36–12.64% | 7.51–21.65% | 3.79–4.92% |
| Total saving vs minimum | 12.19% | 13.49% | 4.27% |
| Strict wins | 146/160 | 70/72 | 60/60 |
| Dates with positive median | 39/40 | 12/12 | 12/12 |
| Median encode / decode, MB/s | 22.58 / 22.35 | 22.09 / 22.17 | 22.53 / 22.27 |
| Decision | Pass across dates | Pass on new sites | **Stop** |

Brazil misses the 10% median text reduction versus direct SRNX and the 5% median reductions versus the full minimum for both products. Even the upper endpoints of both median intervals against that minimum are under 5%. An exact-delivery pass also requires a text pass. No other numerical condition failed. All intervals in these tables resample dates and sites 10,000 times within provider. The narrower decisions are specified in advance without adjustment for multiple comparisons.

The 160 BKG codes include 124 used on earlier dates and 35 seen in prior prefix screening. Their paired aggregate exact savings were 9.00% and 10.30% respectively. The only fresh code, ANKR, required literal storage. This result supports transfer across dates. The GA and RBMC stations are separate tests of new codes. Station identifiers do not establish independence of hardware or operations.

## What an archive operator would see

The measured BKG recipes were 78 classic 32K, 27 Go 1.26.12, 23 Go 1.27.5, 21 parallel 1 MiB, 4 KP 1.20.4 and 7 literals. All GA objects reproduced through zlib. RBMC had 59 classic and one literal. A byte match does not identify a distributor’s software.

If storage allows both types side by side, keep the smaller of the exact archive and original after a verified trial. Here that keeps ANKR, TOW2, MAT1, OWMG, MARS, TONG, GODS and ITAI untouched. It removes only the 88-byte outer frame on each. All other exact archives are smaller than their downloads. The eight literals total 23,624,887 framed bytes. Even an impossible zero-byte rescue would reduce this study’s downloaded volume by only 2.10 additional percentage points. Neither this calculation nor the following sensitivity checks changes a gate.

- At **BKG**, ANKR was 129.88% larger than the minimum despite a 9.13% text saving. YEBE lost 20.62% even for text. For exact delivery, the aggregate saving was 4.52% on 2019–2022 files and 12.31% on 2023–2026 files. Omitting the SEPT receiver family reduces the overall gain to 2.59%. A date split alone cannot establish that the writer or receiver caused the difference.
- At **GA**, MOOG and HKSS were the two losses, 2.16% and 0.91% larger in exact form. Both used verified gzip recipes. Successful reproduction alone does not ensure the smallest size.
- At **RBMC**, ITAI used 5,277,208 bytes against 2,560,268. Its text archive used 2,472,015 bytes and won by 3.45%. Even removing ITAI would leave only a 4.28% aggregate exact improvement. BATF had the smallest positive text margin at 0.78%. By receiver model, aggregate exact savings were −4.34% for TRIMBLE ALLOY (15 sites, including ITAI), 4.81% for TRIMBLE NETR9 (27), 2.64% for SEPT POLARX5S (10) and 6.48% for LEICA GR50 (8). These are descriptive splits.

Removing any single date leaves paired exact savings of 8.47–9.62% at BKG, 13.11–14.00% at GA and 1.83–4.28% at RBMC. As a separate diagnostic, 95% date-and-site intervals for **total** exact gains are 4.14–12.31%, 11.45–15.78% and −4.53–4.76% respectively. The RBMC total is vulnerable to repeated sampling of a large literal.

### A simple observation pipeline is competitive

Default SRNX followed by Zstandard 19 nearly matches the per-file minimum. The table uses paired records only. The West row reuses the [earlier v0.4 European measurements](../west/) and is separate from this v0.5 study. CPU figures are sums in seconds. Fixed encode adds successful conversion where needed. Decode includes decompression of the second pass. Verification, failed reader attempts and compilation are outside these stage sums.

| Sample | Fixed bytes | Above minimum | Fixed encode + conversion / decode | Text encode / decode | Exact encode / decode |
|---|---:|---:|---:|---:|---:|
| BKG, 159 | 293,608,590 | 150,581 | 196.26 + 7.49 / 29.88 | 65.55 / 65.94 | 201.83 / 180.70 |
| GA, 72 | 144,869,679 | 63,870 | 99.81 + 5.51 / 15.41 | 32.37 / 32.42 | 100.72 / 97.50 |
| RBMC, 60 | 132,857,961 | 26,660 | 92.56 + 0 / 13.01 | 31.26 / 31.66 | 123.76 / 112.41 |
| West v0.4, 144 | 151,117,042 | 44,116 | 91.66 + 10.12 / 14.15 | 34.58 / 35.45 | 147.17 / 124.10 |

For West, exact archives use 149,371,897 bytes, 1.15% less than this fixed pipeline. Their measured full restoration cost is 8.77 times its observation decode cost. A reader who needs just the observations may prefer the simpler pipeline. It cannot certify original gzip bytes, and the outer Zstandard step must be removed before SRNX’s indexed features are available.

## One unresolved pair

There were 12 BKG and five GA converted routes, including the unpaired BKG record. TOAY used the corrected loader on original input. Restricting to the unmodified reader and original input leaves 147 BKG, 67 GA and 60 RBMC pairs with 9.10%, 14.12% and 2.15% total exact gains respectively.

[NRMD on day 004 of 2020](https://igs.bkg.bund.de/root_ftp/IGS/obs/2020/004/NRMD00NCL_R_20200040000_01D_30S_MO.crx.gz) is the sole missing comparison. The [post hoc replay](dissent.json) found that direct and CRX2RNX-expanded inputs agree with each other. The pinned SRNX comparison flags differences against both the encoded observations and decoded text on either route. A same-date control, MARS, passes. NRMD stays in acquired denominators and gross comparisons, earns no win, and has no imputed competitor size.

NRMD alone among the 292 headers repeats the QZSS labels C1C, L1C and S1C twice each. A [first field-by-field check](duplicates.json) matched just 5,596 of 11,516 satellite epochs using literal timestamps because date formatting varied. [Matching timestamps numerically](duplicates-numeric.json) aligns all 11,516. The first occurrence of each label is preserved. Each formerly empty duplicate differs in 11,509 epochs. In an artificial copy with exactly three header characters altered to make the second labels unique, both comparator checks pass and no matched slot changes. The observation body was untouched. This isolates ambiguity at the repeated labels. It does not determine the intended signals, establish general reader failure or justify editing an observation file.

After building the pinned tools, replay [the comparison](../../tools/history_dissent.py) and [the field check](../../tools/history_duplicate.py) with new output names.

```sh
python3 tools/history_dissent.py --out build/check-nrmd.json
python3 tools/history_duplicate.py --out build/check-labels.json
python3 tools/history_duplicate.py --numeric --out build/check-epochs.json
```

## Checking the run

Linux scoring ran on two logical CPUs, 0 and 2, from 20 December 2026 20:01:45.604 UTC to 22:01:21.767 UTC. The wrapper recorded 7,176.123 seconds wall. All 292 [first attempts](attempts.json) completed. The summed worker intervals were 14,328.775 seconds, including 14,248.773 CPU seconds with child processes. Acquisition took 276.192 seconds separately. There was no billed compute.

On this shared host, 23 BKG intervals could overlap local compilation during 20:09:42–20:19:00 UTC. Omitting these gives text wall medians 22.65 / 22.47 MB/s and encode CPU ratio 0.623, compared with 22.58 / 22.35 and 0.631 originally. Other host activity remains possible. The wall speeds describe this build and machine.

[Windows native](cross/generate.json) created 128 real archives on the first site assigned to each of 64 dates. [Linux](cross/restore.json) restored every original and payload. [Node and WebAssembly](cross/web.json) read those same archives, restored both targets and regenerated every archive byte for byte. All digests match the independent Linux scoring receipts. The exchange covers 30 classic, 12 zlib, six of each Go version, six parallel, one KP and three literal cases. Wall times were 312.20, 185.11 and 509.10 seconds respectively. These perform different operations and share codec logic. They test interoperability.

Eight synthetic decision and sensitivity tests and three writer tests passed on Windows. The latter exercise missing helpers, changed writer output, invalid levels, extra data and payload-only recovery. For details see [decision tests](../../tests/test_history.py), [sensitivity tests](../../tests/test_history_sensitivity.py) and [writer tests](../../tests/test_writers.py).

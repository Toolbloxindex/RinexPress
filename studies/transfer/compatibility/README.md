# Accounting for the ten rejected reference files

The preregistered result is unchanged. This **post-study sensitivity analysis** holds RinexPress v0.2 outputs fixed and gives the reference two additional ways to succeed. Every new SRNX file and its decoded RINEX passed the reference comparison to its respective input. All stacked layers also reproduced their input bytes. These comparisons grant the reference free conversion and no storage charge for recovering original presentation details.

| Cohort | Original pairs | Additional pairs | Revised wins | Median saving | Gross saving |
|---|---:|---:|---:|---:|---:|
| Daily BKG | 90 | 6 | 86/96 | 11.80% | 11.07% |
| 1 Hz BKG | 24 | 4 | 24/28 | 11.66% | 11.15% |

The six new daily comparisons are all losses. This is a material source of selection bias in an analysis restricted to compatible files. Across all daily BKG files the recovered comparison occupies 192,649,987 bytes versus 171,332,404 for RXP text mode. The full source archive still needs 303,446,589 bytes.

## Diagnostic A

GOP7, JPRE, LCK4, MSSA, DRDN and GOPE contain one-digit satellite IDs padded with spaces. We expanded the payloads using CRX2RNX 4.1.0, then replaced the padding by zero only in the ID field of counted observation rows. Satellite counts, epoch types, duplicate IDs and record counts are checked. The comparison to SRNX then succeeded in all six cases. The original source stays unchanged. All six were losses for the v0.2 encoder, which retained these data as literal text inside the layout stream.

## Diagnostic B

DUBI, SIN1, UCAL and CUUT each have at least one group of 13 observations in the header. In the [pinned SRNX loader](https://github.com/entrope/srnx/blob/073cfefda0690195229fc6520d083b8011623e0f/rinex/rinex_load.c#L192) the loop can advance past the last full line for a system and advance again, losing the next system. A separate local build now follows a continuation only when an observation remains. All four original CRX inputs converted and passed both equivalence checks on this copy. Both preset sizes on M0SE, SUTH and LICC were unchanged. This is a diagnostic on a pinned source revision. No change was made to the upstream repository.

Run `python tools/compatibility.py` from the repository root to verify the recorded comparisons. For a fresh rerun follow the original build and fetch instructions, then use Linux and run these commands from the same directory.

```sh
python3 tools/crx_reference.py
python3 tools/check_incompatibility.py
python3 tools/compare_headers.py
python3 tools/compatibility.py --save
```

[Measured receipts](receipts.json) and [per-site effects](summary.json) include the control results. Commercial deployment or long-term preservation would require independent review of the format and the preserved writers.

# Initial transfer test · v0.2

**Stop for the combined decision.** The daily BKG archive fell from 384,119,267 to 303,446,589 bytes. The 21.00% reduction missed the 30% requirement. All 156 downloads were recovered byte for byte. Of the 96 BKG daily files, 38 had a reproducible gzip stream and 58 required an exact literal copy. All three other cohorts required literal copies for this version. Each literal adds 88 bytes. The transfer result remains fixed even if later versions support more files.

## The two jobs have different answers

A mirror must preserve the precise gzip download. A scientist who only needs the identical text inside may use an explicit payload mode. The table compares that **text mode** to the per-file minimum among the original delivery, five generic compressors on the text, two verified [SRNX](https://github.com/entrope/srnx/tree/073cfefda0690195229fc6520d083b8011623e0f) presets and four further compression passes on the SRNX scan preset with both margins off. SRNX preserves observation semantics and offers indexed access. The comparisons give it full credit for a smaller file without charging for recovery of the original text or gzip envelope.

| Cohort | Acquired | Verified pairs | Payload wins | Median saving | Total saving on pairs |
|---|---:|---:|---:|---:|---:|
| [BKG daily](https://igs.bkg.bund.de/root_ftp/IGS/obs/) | 96 | 90 | 86 | 12.15% | 12.72% |
| [NSGI daily](https://gnss-data.kadaster.nl/data/daily/) | 24 | 24 | 23 | 7.44% | 8.35% |
| [IGN hourly](https://rgpdata.ign.fr/pub/data/) | 8 | 8 | 8 | 23.31% | 23.34% |
| [BKG 1 Hz](https://igs.bkg.bund.de/root_ftp/IGS/highrate/) | 28 | 24 | 21 | 13.35% | 12.98% |

In the primary cohort 161,971,526 archived payload bytes beat 185,573,392 comparator bytes on the 90 paired records. The best comparator was SRNX in scan mode followed by Zstandard 19 on 68 files and XZ 6 on 22. All 12 date medians were positive. Resampling dates and then sites yielded a 95% percentile interval of 8.84% to 15.35% for the median. Omitting one date at a time gave 11.93% to 12.26%. Omitting one receiver family gave 9.39% to 12.82%. These are sample summaries. A station code does not establish physical independence and the networks share equipment.

Six daily BKG files and four high-rate files failed the direct reference comparison. They remain in the full-file totals and count as zero wins in a conservative 86/96 daily calculation. The external daily sample covers two dates. The hourly and high-rate records are stress tests with particularly little date diversity.

## Receiver breakdown for BKG daily text

| First receiver field | Acquired | Pairs | Wins | Median vs full comparison |
|---|---:|---:|---:|---:|
| SEPT | 47 | 47 | 46 | 13.18% |
| TRIMBLE | 24 | 18 | 16 | 7.36% |
| JAVAD | 11 | 11 | 11 | 9.45% |
| LEICA | 11 | 11 | 11 | 8.44% |
| ALERTGEO | 1 | 1 | 1 | 23.31% |
| CHC | 1 | 1 | 0 | −68.03% |
| TPS | 1 | 1 | 1 | 15.72% |

Only one CHC receiver was sampled here. Its loss at LICC is important and cannot establish a manufacturer-wide disadvantage. Other losses were SYOG, GOP6 and GRAS. The six daily comparison failures were all TRIMBLE.

Removing common motion added 4.55 MB on the 90 pairs. Disabling the online correction added 6.30 MB and disabling layout prediction added 15.66 MB. The effects overlap. Removing all optional predictors added 58.26 MB. The text encoder used 0.454 s CPU per file at the median versus 2.563 s for SRNX in scan mode. Its median text decoder consumed 0.416 s versus 0.192 s for the same SRNX preset. Full gzip recovery incurs another compression pass. Exact timings depend on this shared machine.

## Reproducibility

The original encoder was pinned at `889a9030d6aca1135fd00e5848879565c781d581`. The selection was frozen in `7d2a3b03ed7b7477a5babb73280a5fb3abb96512`. The comparison and per-source hashes were committed before scoring at `73f86fa287cd6092f07a1a14f2681fd33ed3210f`. The analysis script was implemented during measurement and tested on synthetic receipts before analysis of real scores. The decision thresholds were recorded before data acquisition. See the [locked protocol](plan.lock.json), [per-site table](by_site.csv), [receipt stream](measurements.jsonl), [analysis](summary.json) and [independent Node audit](audit.json).

Two interruptions on the shared Linux host required retries. Segments lasted 1,851.52, 2,131.22 and 490.43 s. The last segment ended 75.6 minutes after scoring began. Only missing complete records were retried, with no method or time-limit changes. Dropping CIBG and REDU leaves 84/88 daily BKG payload wins, the same median and 21.59% total exact savings including literals on the remaining 94 files. Dropping WIL2 and LITH leaves 21/22 Dutch wins. Compiling software and other workloads affected elapsed measurements. Some exploratory smoke tests overlapped late stress records only. Summed method CPU on completed records was 6,063.86 s, excluding independent checks and interrupted work. No billed compute was used.

From the repository root, recompute the statistics with Python 3.11 or later and run the independent cross-check with Node.

```sh
python tools/analyze.py --source studies/transfer --check
node tools/audit.cjs transfer
```

For a new measurement of v0.2 use the frozen source revision above or its packaged copy, with Go 1.26.12. Do not mix later writers into this experiment. Public services may revise records. The archive comparison requires the exact recorded digests.

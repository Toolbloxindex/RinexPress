# Verify a smaller candidate before choosing it

**STOP for automatically skipping any record with mixed numeric orders.** A first-epoch screen found all 12 text expansions in this replay. It would also have discarded eight legitimate savings between 23.08% and 33.27%. The useful protection is simpler. Keep the published gzip unless an accepted and independently verified candidate, including its extra transport bytes, is strictly smaller.

The [read-only helper](../../tools/guard.py) implements that choice for locally held files. It does not write, transmit or delete either file. Existing encoders, receiver defaults and the earlier [mixed-order decision](../tracks/) are unchanged.

## How to use the check

For a quick advisory, the command below reads at most 32 KiB of a local gzip. It needs only the Python standard library. The result describes the first ordinary epoch when available. It cannot certify integrity or predict whether encoding will help.

```sh
python tools/guard.py station.crx.gz
```

For the actual decision, use an existing local RinexPress candidate and the installed, trusted Python decoder with its native library. Confirm the recipient accepts the proposed recipe, product and fallback. The example charges 1,024 extra bytes only to a candidate. Use the actual difference in transport overhead, or leave out that option if both paths share the same framing.

```sh
python tools/guard.py station.crx.gz --candidate station.rxp --product original --receiver-compatible --extra 1024
```

* Use `--product original` when the entire published gzip must survive. Use `--product crx` only if exact Compact RINEX text after gunzip is enough. An unchanged gzip requires the recipient to gunzip for the latter request.
* Omit `--receiver-compatible` if there is any uncertainty about that receiver. The command keeps the original and labels the candidate unverified. An ordinary gzip receiver must still be able to receive the original.
* A successful check prints `send`, `receiver`, byte counts and hashes for dispatch and recovery. Confirm those identities at transfer. A verification failure exits without approving a candidate. Keep a known-good original. Never execute software from an archive.
* This assumes a single complete gzip member within the decoder's local size limit, a trusted local input, and transport metadata that identifies the selected format. The helper does not estimate delay, negotiate a receiver or authenticate remote files.

For a compatible verified candidate of length C with extra framing H and an original of length G, the policy charges the smaller of G and C + H. It chooses the original on ties. For unsupported receivers it always charges G. This bounds delivered bytes against simply forwarding the original. It makes no promise against another compressor, setup or processing time.

## What the preflight missed

The [retrospective plan](plan.json) reused all 101 records from the stronger rival test at `8a4ad8e` and 49 separate earlier order-screen records at `ef7c0d5`. The inputs have 150 distinct source digests. These observations were already known before locking the policy. There are zero new independent units.

The existing [declaration rule](../../tools/track_select.py) reads at most 262,144 inflated bytes. It flags at least 24 numeric declarations including at least eight of order 3 and eight below order 3. A mandatory bypass had to identify at least 90% of expansions while losing no saving of 10% or more. It caught the three earlier Spanish failures and nine more dates from their same stations. All eight other flags were the mixed ISPRA files ACSA, ANCM, CAFA, CATM, PAC1, SBDT, SCA1 and SERB. Bypassing them forfeits **3,924,114 bytes** of legitimate savings. The observed 60% precision depends on the deliberately enriched mixture of cases.

Each row below concerns an exact CRX recipient who also accepts ordinary gzip. The protected column chooses a verified mode 129 archive or unchanged original. The last column credits the smallest alternative on each file, including observation-only SRNX routes that may change the exact text. Positive values mean the protected result was smaller.

| Panel | Files | Published gzip bytes | Mode 129 bytes | Protected bytes | Saving vs reference minimum |
|---|---:|---:|---:|---:|---:|
| Earlier dates | 96 | 319,535,334 | 142,549,310 | 142,549,310 | 9.07% |
| Deep subset of those dates | 24 | 62,147,821 | 27,894,937 | 27,894,937 | 7.23% |
| Five selected literals | 5 | 11,516,924 | 15,026,092 | 9,744,464 | −97.53% |
| Prior fresh mixed | 8 | 12,875,407 | 8,951,293 | 8,951,293 | −50.50% |
| Prior fresh ordinary | 30 | 66,274,606 | 30,157,405 | 30,157,405 | 3.52% |
| Repeated sites, mixed | 9 | 24,670,046 | 40,067,453 | 24,670,046 | −136.97% |
| Repeated sites, ordinary | 2 | 5,878,974 | 2,081,919 | 2,081,919 | 12.75% |

For the 96-date row the calculation here takes all available controls, including 37 on the 24 deeper dates. The original [selection](plan.json) for this policy thus uses a slightly stronger comparator than the 25-control flat panel in the earlier rival test. The 24 are never counted twice in totals.

Across the 150 distinct files, the CRX check cut 238,833,472 candidate bytes to **218,154,437**, or 218,295,749 with 1,024 additional bytes on each of 138 selected candidates. The full-gzip contract was available for 101 files. Of those, 93 candidates shrank the original and eight were literal copies. Keeping those eight originals saves just **704 bytes** compared to wrapping everything. The selected full transfer uses 157,671,429 bytes before framing, 157,766,661 with framing and 331,052,258 if every original is sent.

### What about better alternatives?

For the five selected literals, checking against the original cuts the excess over the observation minimum from 204.59% to **97.53%**. The protected total still exceeds fixed PPMd on raw CRX by 7.71%. On SMDV it still reaches 2.44 times the size of the observation-only winner. The size cap is a defense against a poor dispatch decision. It does not repair mixed-order compression.

As an additional CRX-only calculation, try a fixed generic codec solely on the 12 files that did not shrink. Retain the smallest accepted text-preserving representation. These routes need a separately supported decoder. The read-only helper does not implement these alternate encoders.

| Choice after a nonshrinking text result | All 150 bytes | Five stress bytes | Extra encoder CPU s | Generic decoder CPU s |
|---|---:|---:|---:|---:|
| Send unchanged gzip | 218,154,437 | 9,744,464 | 0 | Existing gunzip needed |
| Try Zstandard 9 | 217,578,149 | 9,600,434 | 6.47 | 0.40 |
| Try PPMd I order 8 | 211,600,390 | 8,088,671 | 45.78 | 60.75 |

The extra CPU columns use the original case records and omit an additional sender verification. The last route ends only 100,000 bytes below the observation minimum aggregated over this selected collection, yet remains 63.96% larger on the five stress cases. Receiver support and the intended fidelity determine which comparisons are meaningful. A fast link may favor raw transfer even when a smaller representation exists.

## Verification, cost and reproducibility

The Linux [prefix replay](../../tools/guard_compare.py) measured opening the cached originals, reading 4,915,200 compressed bytes across the panel and classifying the first epoch. That part took 0.273 CPU seconds and 1.837 elapsed seconds. The full run, including checking existing input and CRX identities, took 16.75 seconds to invoke on one CPU. Existing measurement records imply a forced bypass would save 5.53 of 55.07 historical encoding CPU seconds before charging preflight, at the loss of those eight opportunities. This is a calculation across separate runs. No new acquisition, timing of full codecs, paid compute or field traffic was needed.

Python and [Node](../../tools/guard_audit.cjs) agreed on 251 size decisions, 12 nonshrinking cases and eight missed opportunities. [Per-file results](by_case.csv), [declarations and CPU](prefixes.jsonl), [summary](summary.json) and [environment](environment.json) retain the evidence. Synthetic CLI tests on Windows and Linux checked an exact 40,600-byte original against a 19,853-byte original-recovery candidate and a 19,843-byte CRX-only candidate. Both smaller objects were verified. A CRX-only candidate failed an exact gzip request. Neither original nor candidate was modified.

For offline validation use Python 3.12 or newer and Node 22. In a combined checkout with the rival study under `studies/rivals` omit the `--rivals` arguments. The CLI smoke needs the locally built native decoder. Other replay checks do not require observation downloads.

```sh
python -m unittest tests.test_guard tests.test_guard_cli
python tools/guard_analysis.py --rivals ../RinexRivals/studies/rivals --check --check-source
node tools/guard_audit.cjs --rivals ../RinexRivals/studies/rivals
```

For a new timed run, start from `61dd4c9` plus the original private cache folders named in the [replayer](../../tools/guard_compare.py). Preserve existing receipts. A new measurement cannot replace this decision.

```sh
taskset -c 6 python3 -u tools/guard_compare.py --rivals ../RinexRivals/studies/rivals --originals ..
python3 tools/guard_analysis.py --rivals ../RinexRivals/studies/rivals --check-source
```

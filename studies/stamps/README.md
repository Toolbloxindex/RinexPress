# Readiness can consume the entire transfer window

**The defensible use is backfill from completed files.** The 528 new French observations fit the earlier five-minute model only when the producer has the right bytes in time. Their final gzip and Compact RINEX labels point to substantially later processing. Waiting for either of those markers would leave **zero** of 528 modeled arrivals on time, even with an extra minute of clock uncertainty in the sender's favor. Neither marker identifies first public availability. A producer able to supply a separate, earlier original would need to demonstrate that workflow directly.

**The registered program-clock challenge is INCONCLUSIVE.** Only 384 of 528 original program labels used the exact specified UTC form, covering eight sites. The [plan](plan.json) required at least 476 labels on at least ten sites. Zero of those 384 timing estimates crossed the deadline under the lower delay assumption. An additional 144 labels explicitly end in UTC but punctuate time differently. The separate post hoc check accepts that spelling. It changes the practical interpretation without changing the registered verdict or the earlier completed-file result.

## One set of files, different points in production

[IGN RGP](https://rgp.ign.fr/DONNEES/serveurs.php) supplied these observations on days 352 and 353 of 2026. Each French site contributed 48 quarters. There are five distinct markers in this audit, as detailed in the [methods](METHODS.md). A program date can reflect the start of recording. Compact conversion, gzip wrapper and S3 object modification may each occur later, including on reprocessing.

| Program on these 528 observations | Count | Signed generation time relative to close | Interpretation |
|---|---:|---|---|
| TPP 5.3.0 | 336 | −902 to −900 s | Times are consistent with starting near the beginning of the quarter |
| Alloy 6.60 | 48 | +69 s throughout | A short positive reported delay at MELS |
| ConvertoCpp v10220 | 144 | +1,386 to +5,234 s | FILF, HOLA and MICH all have later labels in the alternate UTC spelling |

The alternate field is exactly `YYYYMMDD HH:MM:SSUTC`, compared to the registered `YYYYMMDD HHMMSS UTC` based on [RINEX 3.05 §5.2.2](https://files.igs.org/pub/data/format/rinex305.pdf#page=23). These 144 appear as unparsed in [the frozen analysis](summary.json). The [supplement](posthoc.json) handles the alternate form separately.

The 528 Compact RINEX labels are from RNX2CRX 4.2.0. They have minute resolution and no zone. If interpreted as UTC, all 528 associated nonzero gzip MTIME values fall in the matching conversion minute, 3 to 53 seconds after its start. Gzip MTIME ranges from **183 to 13,012 seconds after close**, median 10,278 seconds. The 336 TPP records show a gap exceeding one hour between the program and wrapper clocks. This is compatible with later conversion. Shared or copied metadata need not be independent clocks. [RFC 1952](https://www.rfc-editor.org/rfc/rfc1952.pdf#page=7) associates MTIME with the original input's modification or compression start. Observing it in a historical file cannot prove that the bytes were absent before then.

## Which five-minute claims survive?

The table keeps the earlier 16.5 kb/s application rate and fivefold sender CPU model. For each timestamp, add the optimistic nonnegative lag after allowing two seconds of clock tolerance to the previous transfer calculation. The instantaneous ceiling pays only the time from the final observed epoch and the assumed wait. It charges no transfer, CPU, reserve or framing. The full scheduled service target is 502 of 528.

| Readiness assumption | Files with that marker | Instantaneous ceiling | Direct originals | Exact archives |
|---|---:|---:|---:|---:|
| Original registered availability at close | 528 | 528 | 285 | 528 |
| Canonical program UTC, covered subset only | 384 | 384 | 216 | 384 |
| Program UTC including the extra spelling, post hoc | 528 | 384 | 216 | 384 |
| Compact conversion minute, as if UTC | 528 | 48 | 0 | 0 |
| Gzip MTIME | 528 | 48 | 0 | 0 |

The table shows why a program date alone cannot establish that the final file was ready. With the extra spelling, even a zero-cost path reaches at most 384 under that wait. With either packaging marker even perfect transfer cannot rescue 480 of 528. Allowing an additional 60 seconds of clock error in the favorable direction leaves the same zero completed transfers for both markers. The two markers need not represent a universal release gate. The evidence supports a conditional engineering result and supplies **no live-service demonstration**.

A producer with stable header contents or a stable header length and ready body might exploit earlier transmission. That is a separate counterfactual. This timestamp evidence cannot establish early access to exact body bytes. A public download relay should use measured availability and begin its service estimate when usable inputs actually exist.

## Cross-checks in other previously measured products

The [complete case table](clocks.csv) retains every original assignment, timing disagreement and missing row. Counts of generation labels below include the specifically identified post hoc spelling, with no imputation of missing zones. Late means at least 300 seconds after nominal close after subtracting two seconds.

| Cohort | Admitted | Program UTC interpretable | Late program labels | Gzip MTIME available | Within compact minute if UTC |
|---|---:|---:|---:|---:|---:|
| Earlier IGN main | 512 | 496 | 152 | 64 | 64 |
| Earlier IGN transfer controls | 16 | 16 | 7 | 0 | — |
| New IGN primary | 528 | 528 | 144 | 528 | 528 |
| New IGN repeated sites | 127 | 127 | 16 | 127 | 127 |
| IBGE observations | 209 | 209 | 144 | 209 | 209 |
| IBGE navigation | 206 | 206 | 144 | 206 | — |
| Geoscience Australia | 256 | 256 | 0 | 0 | — |

**Brazil.** The [IBGE RBMC](https://www.ibge.gov.br/geociencias/metodos-e-outros-documentos-de-referencia/outros-documentos-tecnicos-geo/16258-rede-brasileira-de-monitoramento-continuo-dos-sistemas-gnss-rbmc.html) observation program lags range from −918 to +104,120 seconds. All 209 observation gzip times fall within the corresponding unzoned conversion minutes interpreted as UTC. Each is at least 21,366 seconds after nominal close. Navigation carries no compact conversion label. In 25 navigation files, MTIME precedes the reported program date beyond clock and resolution allowances. These reversals illustrate why the time sources cannot be combined into an unquestioned history.

**Australia.** All 256 [Geoscience Australia](https://www.ga.gov.au/scientific-topics/positioning-navigation/positioning-australia/geodesy/gnss-networks/data-and-site-logs) program labels precede close by 841 to 917 seconds. All gzip MTIME values are zero, so none can supply a packaging time. Assuming UTC for the unzoned compact field gives 24 records in which the S3 modification time precedes conversion and 36 in which it follows by more than an hour. Source zones, clock error, upload semantics or later processing could produce such patterns. The original catalogue timestamps cannot alone determine first availability. Geoscience Australia provides the data under Creative Commons Attribution 3.0 Australia.

No admitted object carried one of the explicit reprocessing words checked by the limited header-comment rule. Absence of that wording cannot rule out reprocessing. None of the clock observations establishes an actual broadcast or parallel distribution time.

## Audit

There were 2,112 scheduled objects, 1,854 cached originals with both hashes verified, and 258 previous misses. A single Windows worker took 43.78 seconds elapsed and 29.08 CPU seconds in the recorded extraction. All station data were already held locally. There were zero new station queries, zero paid compute and zero new independent observations. The strict files were committed as `3304173` before the supplemental parser. The [Python](../../tools/stamp_context.py) and [independent Node reader](../../tools/stamp_context_check.cjs) checked the one alternate UTC spelling and all 84 supplemental timing counts. Reproduce the original and extended analyses separately using the [methods](METHODS.md) and these two additional commands.

```sh
python tools/stamp_context.py --check
node tools/stamp_context_check.cjs
```

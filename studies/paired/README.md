# Missing Brazilian file pairs prevent a service claim

**INCONCLUSIVE.** Only 206 of the 336 assigned quarter-hours yielded both required files. Even instantaneous transmission of every available pair would reach **61.31%** of assignments. The service target was 95%. The [locked plan](plan.json) required at least 310 pairs and 13 stations supplying at least 20 each. Eight reached that station minimum.

The relevant user question is whether a small link could deliver a completed observation file **and** the corresponding navigation file within five minutes of the final observation. This replay measures file sizes and processing costs. Link rate, immediate source availability at quarter close and sender speed are assumptions. The official [IBGE RBMC download service](https://www.ibge.gov.br/geociencias/metodos-e-outros-documentos-de-referencia/outros-documentos-tecnicos-geo/16258-rede-brasileira-de-monitoramento-continuo-dos-sistemas-gnss-rbmc.html) supplied the data. Obtain originals directly from IBGE using its [one-second data procedure](https://www.ibge.gov.br/np_download/novoportal/geociencias/rbmc/Passo_a_passo_RINEX_1s.pdf#page=1).

## The assigned service versus the available subset

All routes must reproduce the published navigation gzip. Direct and archive delivery must also reproduce the published observation gzip. The CRX-only sensitivity recovers exact observation text after gunzip. It cannot fill an original-file request.

| Operating measure | Direct originals | Older archive | Opt-in archive | CRX only |
|---|---:|---:|---:|---:|
| On time, all 336 assignments | 88 | 201 | 201 | 203 |
| On time, percentage of assignments | 26.19% | 59.82% | 59.82% | 60.42% |
| On time, conditional on 206 available pairs | 42.72% | 97.57% | 97.57% | 98.54% |
| 95th percentile latency among available pairs | 412.13 s | 226.73 s | 226.81 s | 219.57 s |
| 95th percentile required rate among available pairs | 23.13 kb/s | 12.18 kb/s | 12.19 kb/s | 11.81 kb/s |
| Available pair bytes before additional framing | 125,976,450 | 61,320,941 | 61,320,941 | 60,669,270 |

The comparison includes 2,321,802 original navigation bytes in each column. Each archive route also pays 1,024 wire bytes per pair in the timing model. For exact delivery this raises traffic to **61,531,885 bytes**, conditional on all 206 complete pairs being available. The archive reduced storage by **51.32%** before that extra framing. Navigation alone added 11.88 seconds at the 95th percentile. Five otherwise timely direct transfers crossed the deadline when those bytes were charged, pairs 117, 119, 157, 158 and 200. No additional archived pair crossed it. Removing navigation entirely would allow the 209 observation files to score 96 direct and 204 archived. That answers a different question.

Opt-in delivery rescued 113 cases and lost none under the stated assumptions. The improvement across all assignments was **33.63 percentage points**, with a whole station-day resampling interval of +12.50 to +56.56 points. The supplemental exact finite resampling calculation gives +12.50 to +56.85. Improvement, positive lower bound and size passed the numerical thresholds. Absolute service and coverage failed. Neither resampling procedure remedies non-random missing data. If every missing pair had become available with arbitrary pass or fail outcomes, the improvement could range from **−5.06 to +72.32 points**. The assigned service has no finite 95th percentile delivery time.

## Each station's contribution

Every row represents 24 assigned quarters from one 2026 station-day. Missing pairs count as failures. Conditional savings refer only to the 206 pairs in hand.

| Code | Day of year | Complete pairs | Direct on time | Opt-in on time | Bytes saved |
|---|---:|---:|---:|---:|---:|
| PITN | 003 | 0 | 0 | 0 | — |
| RIOB | 036 | 0 | 0 | 0 | — |
| MGUB | 052 | 24 | 24 | 24 | 51.53% |
| PERC | 095 | 24 | 0 | 23 | 48.38% |
| MSDR | 100 | 24 | 16 | 23 | 48.27% |
| SJSP | 140 | 24 | 0 | 24 | 49.74% |
| MABA | 168 | 24 | 18 | 24 | 50.78% |
| MTJI | 187 | 0 | 0 | 0 | — |
| MGMC | 212 | 24 | 0 | 24 | 60.01% |
| SCCR | 226 | 24 | 0 | 24 | 52.82% |
| CEFT | 258 | 14 | 11 | 11 | 48.09% |
| TOGU | 272 | 0 | 0 | 0 | — |
| PBJP | 307 | 24 | 19 | 24 | 49.78% |
| PAAR | 322 | 0 | 0 | 0 | — |

The five zero rows account for 120 missing pairs. The remaining ten are CEFT. Seven lacked an accepted observation and three more had no navigation counterpart. The [full case table](by_pair.csv) retains every issue. A subsequent directory audit at `2000381` in `studies/source-pages/` matched every admitted file and all eight invalid 59-byte entries. It found no occurrence of the five missing codes in their assigned hours and no alternate spelling for the other nine missing entries. No substitutes were selected. Modification dates on those pages do not establish original publication times.

A receiver label alone is a poor routing choice. The three LEICA GR50, SEPT POLARX5 and TRIMBLE ALLOY rows each represented one complete day and improved from zero to 24 successes. TRIMBLE NETR9 accounted for 137 accepted observations, including three without navigation. It contributed 88 direct successes and 129 archived ones. Station, receiver and day effects are confounded. MGUB already met all 24 deadlines directly.

## Why five available pairs were still late

| Pair | Site and quarter start | Age at close | Direct time | Exact archive time | Limiting condition |
|---|---|---:|---:|---:|---|
| 78 | PERC 19:30 | 1 s | 335.21 s | 338.60 s | Gzip stored unchanged |
| 113 | MSDR 04:15 | 1 s | 315.12 s | 318.23 s | Gzip stored unchanged |
| 247 | CEFT 13:45 | 217 s | 388.72 s | 317.76 s | Little time remained |
| 253 | CEFT 15:15 | 650 s | 730.49 s | 702.84 s | Deadline passed before close |
| 255 | CEFT 15:45 | 450 s | 566.85 s | 526.51 s | Deadline passed before close |

PERC and MSDR could meet the deadline with CRX text alone, at 176.27 and 165.88 seconds, if recipients accepted that product. Both exact writers preserved the original as a literal. For CEFT pairs 253 and 255, even zero transmitted bytes and zero computation cannot recover the interval under the assumed close-only policy. Early access would need separate evidence. Two other partial-grid observations passed. There were 201 complete 900-epoch grids and 199 of those were on time by archive. The equality between the number of grids and all archived successes is coincidental.

## Operating boundaries

The primary [model](METHODS.md) uses 16.5 decimal kb/s, 15 seconds of reserve and preinstalled endpoints. It charges five times measured encoding and independent sender verification CPU, plus recipient recovery CPU once. The receiver speed in the model is that of the measured host. The five-minute target starts at the last observation, so available time can be shorter than five minutes after close. Station collection and archive publication lags are not measured.

| Assumed application rate | Direct on time / 336 | Opt-in on time / 336 |
|---:|---:|---:|
| 5.5 kb/s | 0 | 0 |
| 11 kb/s | 0 | 181 |
| 16.5 kb/s | 88 | 201 |
| 22 kb/s | 182 | 204 |
| 44 kb/s | 204 | 204 |
| 128 kb/s | 204 | 204 |

At 16.5 kb/s, adding 60 seconds of source delay gives 8 direct and 200 archived successes. A 120-second delay gives zero and 150. Changing the sender factor to 1, 10 or 20 left the primary 201 unchanged. The largest practical question is whether a pair exists and can be accessed in time. Compression cannot create it.

## Audit and cost

Both exact routes used the same older 32 KiB writer on 204 complete pairs, with two literal copies. No case needed the opt-in recipe. All 209 admitted observations recovered on the tested path, including the three without navigation. All 206 navigation copies matched exactly. Ten [physical exchanges](cross/) covered the nine represented station codes and the extra recipe. Windows, Linux and Node/WebAssembly all verified each trio and original navigation file. Old receiver behavior was checked without an upgrade.

The two-worker Linux run took 350.02 seconds from 01:15:54 to 01:21:44 UTC on 21 December 2026. Recorded observation work used 667.80 CPU seconds. Verifying and copying navigation used 0.26 CPU seconds. Physical exchanges took 21.76, 18.40 and 32.98 seconds internally on the three platforms. Python and the [independent Node reader](../../tools/paired_audit.cjs) reproduced the [decision](summary.json), [sensitivity bounds](sensitivity.json) and full denominator. The [methods](METHODS.md) include source checks, transfer allowances, download charges and replay instructions. No paid compute was used.

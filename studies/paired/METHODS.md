# Two required files per 15-minute window

The [IGS station guidance](https://igs.git-pages.gfz-potsdam.de/igs-cors-guidelines/en/data/recording/) encourages delivery of high-rate observation and navigation files, where applicable, within five minutes of the final observation. A station sending both needs enough capacity for both. The [previous French study](../quarter/) covered observation files only. Here each success requires an exact observation gzip **and** the corresponding unmodified mixed-system navigation gzip. The calculations assume both files are already available at the sending gateway when the quarter closes.

## Fixed sample and source

The Brazilian Institute of Geography and Statistics, IBGE, supplies the [RBMC station table and original downloads](https://www.ibge.gov.br/geociencias/metodos-e-outros-documentos-de-referencia/outros-documentos-tecnicos-geo/16258-rede-brasileira-de-monitoramento-continuo-dos-sistemas-gnss-rbmc.html). Its [instructions for one-second data](https://www.ibge.gov.br/np_download/novoportal/geociencias/rbmc/Passo_a_passo_RINEX_1s.pdf#page=1) describe the paired products. Obtain data from IBGE. This study includes public URLs and verification receipts without station files. IBGE describes quarter-hourly publishing. That cadence does not establish a deadline for each individual file.

The [protocol](plan.json) was locked on 20 December 2026 at 23:34:08 UTC, revision `0fd527d`. Subtracting 1,650 prior four-character station codes or prefixes from the 63-code one-second table left 14. All had a listed starting date by November 2024. The [assignment program](../../tools/paired_select.py) ranked these 14 by a fixed digest, assigned one date per successive 24-day bin in 2026 after excluding 190 prior dates, and cycled starting hours through 00, 06, 12 and 18. Each station contributed six consecutive hours. The [672 URLs](selection.json) were frozen at `37736d1` before access. No alternative codes, files, dates or names could replace a miss.

| Station | Day of 2026 | First hour | Valid observations | Valid navigation | Complete pairs |
|---|---:|---:|---:|---:|---:|
| PITN | 003 | 00 | 0 | 0 | 0 |
| RIOB | 036 | 06 | 0 | 0 | 0 |
| MGUB | 052 | 12 | 24 | 24 | 24 |
| PERC | 095 | 18 | 24 | 24 | 24 |
| MSDR | 100 | 00 | 24 | 24 | 24 |
| SJSP | 140 | 06 | 24 | 24 | 24 |
| MABA | 168 | 12 | 24 | 24 | 24 |
| MTJI | 187 | 18 | 0 | 0 | 0 |
| MGMC | 212 | 00 | 24 | 24 | 24 |
| SCCR | 226 | 06 | 24 | 24 | 24 |
| CEFT | 258 | 12 | 17 | 14 | 14 |
| TOGU | 272 | 18 | 0 | 0 | 0 |
| PBJP | 307 | 00 | 24 | 24 | 24 |
| PAAR | 322 | 06 | 0 | 0 | 0 |
| **Total** | | | **209** | **206** | **206** |

The [acquisition ledger](acquisition.json) records one request per object, at most two at a time, between 23:42:21 and 23:48:55 UTC. The total 126,708,763 response bytes include 126,659,487 admitted bytes, 249 HTTP 404 responses of 196 bytes each and eight invalid bodies of 59 bytes each. A separate [IBGE reference document](ibge.json) cost 131,758 bytes. Together with 386,951,764 prior French bytes, that brings cumulative bodies to 513,792,285 bytes. A separate directory diagnostic followed after these inputs were frozen. It had no role in admission.

[Checks](../../tools/paired_fetch.py) cover gzip integrity, product kind, the header boundary and an initial data record. Both the original and expanded observation hashes had to differ from 2,109 earlier observations and every other admission. Navigation duplicates were allowed and charged every time. In fact all 206 original navigation hashes and all 206 decompressed hashes are distinct. The [input list](inputs.json) was pinned at `ef94452`. The timing, exchange and decision code was frozen at `0c337a0` before measurement.

## Measurements and clocks

The observation procedures use the [French measurement software and independent packages](../quarter/METHODS.md), mode 129. The new receiver accepts recipe 8, a 128 KiB dictionary-based gzip reproduction. Earlier receivers reject it. The comparison includes the old writer set, the opt-in exact writer set and a separate route for exact unwrapped CRX text. Every archive must recover its declared bytes. The old active outputs must remain byte-identical. An unrecognized gzip can remain a literal inside an 88-byte frame. No writer is fitted to these data.

For each eligible observation the [Linux scorer](../../tools/paired_compare.py) measures encoding, a separate sender round trip and receiver recovery. It also checks the previous default, CRX extraction and final epoch. It copies each navigation object unchanged and requires exact equality of the original and expanded identities. The [cross-platform schedule](../../tools/paired_exchange.py) takes the first complete pair from each represented station plus the first occurrence of every new exact recipe missed by that rule. Windows creates the three archives and navigation copy. Native Linux and Node/WebAssembly recover and regenerate them. The 19 physical French control triples remain part of the evidence. These platform checks do not add independent samples.

A 16.5 **decimal** kb/s application rate represents 75% of the 22 kb/s theoretical IP uplink ceiling described in a [remote telemetry field study](https://gi.copernicus.org/articles/15/75/2026/). Those researchers used a different transport and described resource constraints. This is a hypothetical rate, with no station network, satellite transmission or real-time processing test.

Every route pays the time between the last valid observation and scheduled close, plus 15 seconds of reserve. For direct transfer, add eight times the sum of the two published byte lengths divided by 16,500. For an archive, add the same wire time with the archived observation length and 1,024 bytes of framing in place of its original observation length. Then add five times measured sender CPU for encoding and verification, and once measured receiver CPU for full recovery. CRX-only also pays five times sender gunzip. The navigation object is charged in full on every route with no extra processing charge. Software is installed, processing is serial, and there is no competing traffic or existing backlog. The [model](../../tools/paired_model.py) includes other speeds and delays. A quarter succeeds at exactly 300 seconds. A missing product or unusable clock fails every paired route.

## Decisions and sensitivity

The primary denominator is all 336 assignments. The [locked decision](plan.lock.json) requires at least 310 valid pairs and 13 stations with 20 or more pairs. With adequate coverage, a promising pilot would require at least 95% timely delivery, a gain of at least 20 percentage points, a positive lower endpoint on that gain and at least 40% total archive saving on acquired pairs. The unchanged navigation bytes remain in both size totals. The observation-only sensitivity does not replace the required pair. Each of 10,000 resamples draws 14 whole station-days with replacement, seed 20261225, retaining all missing quarters. Day and station effects cannot be separated.

The supplemental [Node audit](../../tools/paired_audit.cjs) was written after eligibility was known and before measurement. It reconstructs the clocks, the full finite resampling distribution over 14¹⁴ ordered draws, and conditional estimates among available pairs. It also calculates bounds if every missing pair had become available and could either pass or fail. These arithmetic checks cannot promote an inconclusive trial.

## Replay

From the checkout containing the final evidence, these checks need no network, original data or compiled codec.

```sh
python tools/paired_select.py --check
python tools/paired_refetch.py
python -m unittest tests.test_paired_inputs tests.test_paired_model
python tools/paired_analysis.py --check
node tools/paired_audit.cjs
```

For separate measurement use the historical branch at the revision containing these methods. Build the trusted native, WebAssembly and two reference packages following the [French instructions](../quarter/REPRODUCE.md). The optional `python tools/paired_refetch.py --download` requests only the 415 admitted originals in a clean cache, preserving all earlier misses. It stops on changed inputs. For an existing cache, use `python tools/paired_fetch.py --offline`. Run the measurement commands in the [plan](plan.json), with an empty score directory on Linux and a shared exchange directory for Windows, Linux and Node. Write fresh analysis to a separate directory with `python tools/paired_analysis.py --out PATH`. Use the archived evidence for exact replay of the original CPU numbers. The synthetic and supplemental helpers leave the registered controls untouched.

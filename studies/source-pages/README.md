# Why the Brazilian schedule lost 130 pairs

**The original URLs were consistent with the directory layout.** The 249 HTTP 404 responses came from missing entries. No alternative spelling or source letter explained them. Eight more objects were listed at just 59 bytes each and failed the original content tests. The resulting 206 complete pairs remain the only complete observations in the [registered 336-pair pilot](../paired/). This post hoc audit adds zero station files and changes no admission decisions.

## All 84 original hours

After the 672-object manifest was pinned at `ef94452`, the [metadata program](../../tools/source_pages.py) fetched only the original hourly directories and three other providers’ directory pages. The [path table](paths.json) and [summary](summary.json) compare each request with the corresponding subsequent directory. [IBGE](https://www.ibge.gov.br/geociencias/metodos-e-outros-documentos-de-referencia/outros-documentos-tecnicos-geo/16258-rede-brasileira-de-monitoramento-continuo-dos-sistemas-gnss-rbmc.html) supplies the RBMC data and access instructions. Please obtain original data from IBGE.

| Earlier status | Later listing | Objects |
|---|---|---:|
| Admitted | Exact name found | 415 |
| Rejected body | Exact name found, size label 59 | 8 |
| HTTP 404 | No occurrence of the four-character station code in that hour | 240 |
| HTTP 404 | Station listed, slot missing | 6 |
| HTTP 404 | Station and slot listed, navigation absent | 3 |

Five assigned codes, PITN, RIOB, MTJI, TOGU and PAAR, were absent for each of their assigned six hours. At CEFT, three quarters lacked both products, three lacked navigation only and four had two invalid 59-byte responses each. These explain 120 and 10 missing pairs respectively. The eight other codes provided all 24 pairs each. The 59-byte label corroborates the body size. It does not identify what was inside.

All 423 matching file entries carried a displayed modification date one calendar day after the day in the name. The directory does not establish a timezone or an initial release time. Those metadata cannot validate a five-minute deadline. Any modeled transfer beginning immediately after a quarter closes requires a gateway holding completed files near the source.

## Why look elsewhere next

The [hourly roster](roster.json) includes 73 distinct station codes. Thirteen do not appear in the 63-code station table used for the pilot, and three table entries never appear here. Eight directory codes had escaped all prior station probing. Only five of these had at least one observation and navigation pair in these hours. This is too little new station coverage for a strong paired replication. There are no replacement sites.

A screen of three [directory indexes](receipts.json) from 16 December 2026 used public metadata only. The table counts recognized quarter-hour names and distinct station codes. The GA index is the first 1,000 entries of a longer prefix, unlike the first-hour BKG listing and day-wide Dutch listing. The scopes differ and cannot rank nation-wide completeness.

| Index | Observations | Navigation | Codes | Previously unprobed codes |
|---|---:|---:|---:|---:|
| [BKG high rate](https://igs.bkg.bund.de/root_ftp/IGS/highrate/2026/350/a/) | 475 | 0 | 116 | 1 |
| [Dutch high rate](https://gnss-data.kadaster.nl/data/highrate/2026/350/) | 5,472 | 0 | 57 | 2 |
| [Geoscience Australia](https://data.gnss.ga.gov.au/docs/rinex-file-s3/v1.0/s3-access.html) | 980 | 20 | 245 | 86 |

All 20 GA navigation pairings were at previously encountered stations. The [GA product description](https://data.gnss.ga.gov.au/docs/home/gnss-data.html) advertises 15-minute observations. The Australian archive merits a separate observation-only test on other dates. Eligibility should use only indexed filenames and the absence of earlier station access. The [object modification timestamp](https://docs.aws.amazon.com/AmazonS3/latest/userguide/UsingMetadata.html) can support a separate scenario. A later modification can lag first publication, and multipart creation can predate completion.

## Accounting and replay

The single-worker session ran on 20 December 2026 from 23:50:49 through 23:52:52 UTC. All 87 directory pages returned HTTP 200. It used 14,138,573 bytes under a 32,000,000-byte cap, bringing cumulative French and Brazilian study and metadata charges to 527,930,858 bytes. No station bodies or paid processing were requested. Run `python tools/profile_sources.py --check` to reproduce the summary from the compact path and roster evidence. The [receipts](receipts.json) include exact URLs and response identities. For a fresh fetch use the acquisition revision `1f3a6c5` and `python tools/source_pages.py`, followed by the [parser](../../tools/profile_sources.py) in a separate clean tree. Directory listings may change. The archived table documents only this inspection.

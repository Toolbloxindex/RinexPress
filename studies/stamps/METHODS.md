# Which timestamp belongs to which operation?

The [locked plan](plan.json) asks whether a reported generation time contradicts the readiness assumption in the existing French completed-file study. Every timestamp is a statement about one stage. It need not show when an outsider first received usable bytes. A workstation can start a header while recording, preserve an old one during conversion or regenerate an older product. A single object cannot reveal the full edit history.

## Admitted products

All four studies predate the extraction code. Their [pinned manifests](../../tools/stamp_compare.py) identify 2,112 scheduled objects including 258 earlier misses. This analysis uses zero new confirmation units.

| Existing source | Scheduled | Admitted | Role |
|---|---:|---:|---|
| IGN RGP earlier relay | 528 | 528 | 512 main quarters plus 16 separate transfer controls |
| IGN RGP new dates | 656 | 655 | 528 primary fresh quarters and 128 repeated-site assignments |
| IBGE RBMC | 672 | 415 | 209 observations and 206 navigation files |
| Geoscience Australia | 256 | 256 | 64 sites with four quarters each |
| **Total** | **2,112** | **1,854** | |

[IGN RGP](https://rgp.ign.fr/DONNEES/serveurs.php), [IBGE RBMC](https://www.ibge.gov.br/geociencias/metodos-e-outros-documentos-de-referencia/outros-documentos-tecnicos-geo/16258-rede-brasileira-de-monitoramento-continuo-dos-sistemas-gnss-rbmc.html) and [Geoscience Australia](https://www.ga.gov.au/scientific-topics/positioning-navigation/positioning-australia/geodesy/gnss-networks/data-and-site-logs) provide the data. The Australian material is under Creative Commons Attribution 3.0 Australia. Obtain files directly from the providers. Only timestamp evidence, program identifiers and prior verification receipts are retained. The [extractor](../../tools/stamp_compare.py) checks complete original and text digests, requires single-member gzip, scans the fixed-label header and omits operator names and arbitrary comments. No new public requests were made for these data.

## Five distinct clocks

1. The **quarter close** is the nominal start in the preassigned filename plus 900 seconds, interpreted on the registered calendar convention. This is a reference for comparison. The actual transfer calculation also includes the prior independently decoded gap from the last recorded observation. Different time systems need not be perfectly aligned.
2. **RINEX generation** uses the first 60 columns of the fixed program header labeled `PGM / RUN BY / DATE`. [RINEX 3.05 §5.2.2](https://files.igs.org/pub/data/format/rinex305.pdf#page=23) defines the time and zone. The analysis accepts exactly one record and a valid `YYYYMMDD HHMMSS UTC` field for the primary clock. Invalid, duplicate or unzoned fields cannot count as primary UTC observations.
3. **Compact conversion** uses the separate `CRINEX PROG / DATE` field. [GSI](https://terras.gsi.go.jp/ja/crx2rnx.html) describes Hatanaka conversion between RINEX and Compact RINEX. An [example RNX2CRX 4.0.4 implementation](https://github.com/zhufengGNSS/crz2rnx/blob/master/RNXCMP_4.0.4_src/source/rnx2crx.c) tries universal time with a local fallback and writes a calendar label without an explicit zone. We preserve that ambiguity, and separately calculate the result **if** an unzoned field used UTC. Minute labels span a full 60-second bin. Two-digit years are interpreted in 1980–2079. The original software and clock settings cannot be established from the label.
4. **Gzip MTIME** is the unsigned four-byte field in the original wrapper. [RFC 1952 §2.3.1](https://www.rfc-editor.org/rfc/rfc1952.pdf#page=7) associates this with the input modification time, or possibly compression start for a stream. Zero carries no timestamp. A wrapper timestamp can be inherited or rewritten independently of the payload.
5. The Australian **S3 modification time** comes from the earlier pinned public listing. [AWS documentation](https://docs.aws.amazon.com/AmazonS3/latest/userguide/UsingMetadata.html) describes modification and creation metadata. Replacement may occur well after first availability. Multipart upload initiation can precede usable access. The separate anonymous public status study is required to observe an actual change in visibility.

Each named clock yields a signed lag from nominal close, with negative values retained. We count labels reaching 30, 120, 300 and 3,600 seconds, then repeat subtracting two seconds for clock tolerance. A separate 60-second sensitivity widens that tolerance. For a clock of resolution R, the assumed interval of delay runs from the lag minus tolerance to the lag plus R plus tolerance, floored at zero. These are engineering scenarios, with no calibration of the remote producer clocks.

A possible processing gap is flagged if a later marker is more than an hour beyond an earlier marker even after allowing resolution and two seconds of tolerance for each. The same allowances identify reversed chronology. Clock fields are kept separate without forcing chronological order. A program can preserve an old timestamp, lie in a different time zone, or run at the beginning of a long job. Neither an inversion nor a long interval certifies reprocessing. A limited supplemental screen also counts comments explicitly mentioning reprocessing, regeneration, repacking or resubmission. It does not interpret other comment wording.

## Decision and replay

The marked primary files are the 528 original French fresh cases. The earlier opt-in test used a 16.5 kb/s application rate, 1,024 bytes of framing per archive, five times the measured encoding and sender verification CPU, one receiver CPU and 15 seconds of reserve. It succeeded on all 528 at quarter-close availability. This analysis adds the lower bound on RINEX UTC generation delay. It leaves missing labels at zero added delay and reports each of them. At least 476 explicit UTC labels covering ten sites and both dates are required. With that support, at least 27 additional misses would constitute a material challenge. All other clock results are sensitivities. The prior decision remains fixed.

Offline verification reads the [recorded evidence](labels.jsonl) without reopening station files. Use the original separate research worktrees under a common parent for the optional `--sources ..` check, or `--combined` with all four manifests merged into a single checkout. The default check verifies the recorded projection. Python 3.12 and Node 22 were used.

```sh
python -m unittest tests.test_stamps
python tools/stamp_analysis.py --check --check-source
node tools/stamp_audit.cjs
```

A fresh extraction requires a separate checkout at `315ae52` and the private original cache directories named in the extractor. Keep original results and all failed assignments intact.

```sh
python tools/stamp_compare.py --sources .. --check-manifest
python tools/stamp_compare.py --sources ..
python tools/stamp_analysis.py --sources .. --check-source
```

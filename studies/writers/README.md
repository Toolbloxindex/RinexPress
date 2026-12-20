# Historical writer diagnostic · development only

On the failed [v0.3 panel](../replication/), 68 BKG downloads had no matching writer. We examined their gzip header and tail patterns. We then looked for an exact match on the first file with each header, VILL, SPT0 and QUIN. All three are development examples. We registered the remaining test before trying the proposed writers on the other 65 files.

| File used to develop the choice | Recipe | Exact matches, including example |
|---|---|---:|
| VILL | Modified zlib 1.3.2, classic 32K token setting | 16 / 16 |
| SPT0 | [pgzip 1.2.6](https://github.com/klauspost/pgzip/tree/v1.2.6) with [compress 1.17.11](https://github.com/klauspost/compress/tree/v1.17.11), 1 MiB blocks, one worker | 36 / 36 |
| QUIN | [compress 1.20.4](https://github.com/klauspost/compress/releases/tag/v1.20.4) gzip, default level | 16 / 16 |

All **65/65** other files matched, including every byte from header to trailer. The first 442,433 DEFLATE bytes on SPT0 also matched a non-parallel writer, which later diverged. A prefix test alone would have lost data. Identical output cannot establish the exact software originally used by the provider.

[Projected v0.3 size](projections.json) with these new writers, retaining the original mode 127 text sizes and exact 10-byte headers, is 242,913,892 bytes, down 55.43% from 545,041,700. This would beat the strongest previous reference on 129/144 files. The [plan](plan.lock.json) required at least 60 of 65 previously unprobed writers and a 45% gross saving, 80% wins and a positive aggregate comparison. These are **development projections**. The original 28.00% result stands. No later text prediction improvements or specialist changes enter this calculation.

## Repeat the diagnostic

Use Python 3.12 and Go 1.27.5. Build the [classic writer](../classic/) first. The two Go dependency versions are isolated in separate module files. Source manifests are in [tools/writers](../../tools/writers/). Use original inputs and the same two binary names.

```sh
python tools/build_compat.py
(cd tools/writers && go mod download && go build -mod=readonly -trimpath -o ../../build/writers .)
(cd tools/writers && go mod download -modfile=writers20.mod && go build -mod=readonly -modfile=writers20.mod -trimpath -o ../../build/writers20 .)
python tools/header_probe.py cache/replication
python tools/family_probe.py cache/replication build/writers
python tools/family_probe.py cache/replication build/writers20
python tools/writer_families.py --cache cache/replication
```

On Windows use the .exe suffix. The first three probe tables were captured before this test. [Summary](summary.json) and projections were measured with the scripts at `0fdd014`. The timer for parent CPU omits helper subprocesses. No paid resources were used.

## Physical archives on the same development files

Version 0.5 combined all six gzip recipes and the accepted mode 129 predictor. This was an additional test on the old 192 cases, after the three header families had been identified. Downloaded files are unchanged. The reference totals are from the earlier v0.3 comparison.

| Service | Files and verified gzip matches | Original bytes | Actual RXP1 bytes | Saving | Wins vs old minimum | Total saving vs old minimum |
|---|---:|---:|---:|---:|---:|---:|
| BKG | 144/144 | 545,041,700 | 237,894,668 | 56.35% | 137/144 | 12.63% |
| GA | 48/48 | 179,423,773 | 80,637,404 | 55.06% | 46/48 | 13.16% |

One native Windows process [created these files](integrated/generate.json) and verified both recovery modes. Another [restored them under Linux](integrated/restore.json) and checked the two sets of digests and size summaries. Elapsed times were 500.64 and 285.98 seconds. Native parent CPU times of 401.38 and 228.48 seconds omit helper processes. Three Linux comparisons on the development examples completed in another 126.00 seconds. The bundled browser engine produced the exact SPT0 and QUIN files from the Windows run as well. None of these 192 replays contributes to the subsequent date-transfer estimates. Recreate this control with the original v0.5 build, cached downloads and the same project filesystem available to both operating systems.

```sh
python tools/writer_replay.py --cache cache/replication
python tools/writer_replay.py --cache cache/replication --restore
```

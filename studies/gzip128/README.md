# Why all 64 later downloads stayed large

**A byte-aligned 128 KiB writer reproduced all 64 original gzip objects on 17 December 2026. A sync-only implementation reproduced none.** Neither version matched the four earlier exceptions. This diagnosis uses known failures from the [512-file backfill pilot](../relay/). It adds zero independent sites. The [five-minute stop](../window/) stands. Only an integrated test on new files could justify changing the delivery recommendation.

## Reproducing a writer

The final date in the earlier pilot showed a sharp break. All 64 files carried nonzero gzip modification timestamps, while all 448 earlier ones had zero. Timestamp differences alone cannot explain a writer mismatch. The encoder already retains original gzip headers. A timestamp is also a poor basis for deciding which software produced a file or when its contents first became available.

After the pilot, an inspection of IDs 464, 482 and 526 found that ordinary level 6 zlib output diverged part way through the stream. At 128 KiB the first chunk matched up to its possible final alignment bits, and observed sync markers fell at exact multiples of 131,072 uncompressed bytes. This information was disclosed in the [locked follow-up](plan.json) before testing full recompositions.

The [pigz manual](https://www.zlib.net/pigz/pigz.pdf) describes the default 128 KiB chunks and 32 KiB dictionary. [Version 2.8](https://github.com/madler/pigz/blob/v2.8/pigz.c#L1692-L1721) can also use empty fixed blocks to align the stream. Our sequential [Python implementation](../../tools/gzip128.py) uses standard zlib. It starts a fresh raw compressor per chunk, supplies the previous 32 KiB as a dictionary where available and appends the regenerated gzip CRC and length to the original header and recomposed body.

The distinction comes at a nonfinal chunk. After a [block flush](https://www.zlib.net/manual.html), up to seven bits can remain pending. A finished clone reveals the pending bits through the empty final [DEFLATE](https://www.rfc-editor.org/rfc/rfc1951) block. For an even residue the writer can align with zero to three 10-bit empty fixed blocks. An odd residue uses a sync marker. A second writer always uses a sync marker. All generated streams must independently inflate to the correct bytes. A match with this layout does not establish that the supplier ran any particular tool.

## Results and limitations

| Group | Files | Aligned exact | Sync-only exact | Previous archives, bytes | Estimated with fallback, bytes |
|---|---:|---:|---:|---:|---:|
| Day 351, all literals | 64 | 64 | 0 | 38,270,454 | 17,089,810 |
| Earlier literals | 4 | 0 | 0 | 2,059,767 | 2,059,767 |
| Earlier classic matches | 444 | 0 | 0 | 117,981,054 | 117,981,054 |
| All | 512 | 64 | 0 | 158,311,275 | 137,130,631 |

The [summary](summary.json) confirms 64/68 literal matches, 94.12%. The gates were at least 60 of 64 on the latest day and 90% of all literal cases. The aligned candidate met both. The four misses were CHTL, GINA, COCR and DHUI.

Both methods generated valid gzip streams on every file on both systems. All 1,024 method and input combinations agreed in SHA-256 across [Windows, Python 3.12.14 and zlib 1.3.2](win32.json) and [Linux, Python 3.14.4 and zlib 1.3.1](linux.json). The two builds share the same underlying compression design. The compatibility check does not establish that a different compressor or version would work.

The last column is an estimate based on each existing mode 129 CRX archive plus its ten-byte gzip header, retaining the previous representation everywhere else. This would give 55.34% gross reduction on day 351 and 54.64% across the 512 files. The trial verifies gzip reproduction. It neither measures new RXP delivery archives nor includes receiver installation, framing, time to search for a recipe or a new transfer test.

## Time and replay

The concurrent checks ran on 20 December 2026 from 22:38:53.610 to 22:43:56.818 UTC including shell startup. Windows recorded 261.52 CPU and 302.14 wall seconds. Linux recorded 213.59 CPU and 218.48 wall seconds. The aligned writer alone used 121.58 and 97.09 CPU seconds respectively. All four [synthetic controls](../../tests/test_gzip128.py) passed on both platforms. This study used only previously cached data and no billed resources.

The protocol is at `821fcee`, the [measurement code](../../tools/gzip128_probe.py) at `bc7a72f` and the two receipts at `5c92499`. To verify the stored measurements offline, run `python tools/gzip128_probe.py check`. To repeat the run, use a fresh checkout of `bc7a72f` with the same trusted RGP cache accessible on both platforms. Run the first command on Windows and the second on Linux against the same checkout within the 45-minute budget, then summarize.

```sh
python tools/gzip128_probe.py run --cache cache/relay
python3 tools/gzip128_probe.py run --cache cache/relay
python tools/gzip128_probe.py summarize
python tools/gzip128_probe.py check
```

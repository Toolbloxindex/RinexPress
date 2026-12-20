# Recovery drill when custom gzip writers are missing

**The original observation text survived in all 162 cases. Exact downloads survived in 150 with a tested alternative.** This was a controlled loss of custom writer binaries. The frozen text codec was available. A server retaining only ordinary gzip tools would still need a working RXP text decoder.

Use the built-in decoder for literals and matching zlib streams. For the classic 32K recipe, ordinary GNU gzip 1.14 at level 6 with original headers restored every tested download. Neither GNU gzip nor zlib recovered the twelve Go-written controls. For those archives retain the compatible Go helpers or preserve the original downloads if exact delivery is required.

## What was restored?

The [locked follow-up](DR-PLAN.md) covered the entire West sample plus 18 replication controls. I reconstructed each historical RXP container in memory from the stored recipe, the observation payload and, where needed, its original opaque gzip header. Every container matched its historical size and SHA-256 before the recovery test. The actual recovery routines received only the RXP bytes and expected hashes. The study could check them against the cached originals. This simulates the outage with verified copies of the old archives and does not establish that an operator retained readable backups.

| Historical recipe | Cases | Exact CRX text | Native gzip without helpers | GNU gzip substitute | zlib 6 substitute |
|---|---:|---:|---:|---:|---:|
| West classic 32K | 139 | 139 | 0 | 139 | 0 |
| West literal | 5 | 5 | 5 | — | — |
| Go 1.26.12 | 6 | 6 | 0 | 0 | 0 |
| Go 1.27.5 | 6 | 6 | 0 | 0 | 0 |
| zlib | 6 | 6 | 6 | 0 | 6 |

The standard decoder cleanly rejected 151 unavailable-writer cases. It never silently returned a wrong original. Explicit payload extraction reproduced all **1,001,592,404 CRX bytes**. Native recovery plus the GNU alternative delivered 348,220,002 of 388,832,261 original gzip bytes, including every West file. The mix of control recipes was deliberate, so 150/162 does not predict archive-wide coverage.

GNU recompression used [gzip’s no-name and standard-output options](https://www.gnu.org/s/gzip/manual/gzip.pdf#page=9). The ten-byte generated gzip header was replaced by the archived header. Among the classic records, 70 had ten-byte headers and 69 had 49-byte headers. The alternative preserves those exact bytes automatically. It does not derive filenames from an embedded header. The footer remains the one produced by GNU gzip. The checked substitute uses the [gzip member structure](https://www.rfc-editor.org/rfc/rfc1952).

On the 139 classic files, text extraction took 34.70 CPU seconds and the GNU step took another 92.37. The substitute therefore represents a practical contingency on this tested system, with a burden similar in scale to the published West restoration run. Separate sessions and timing boundaries preclude a precise speed comparison. GNU gzip version 1.14 and zlib version 1.3.1 were tested. Other releases and operating systems require their own checks. No change was made to the production command.

## A practical recovery path

Work from a trusted copy of the archived software and an independent manifest. Keep the SHA-256 values for the RXP object, original gzip and original CRX text separately. On the released studies the first is `methods.delivery.rxp_sha256` in the matching measurement. The others are `source_sha256` and `crx_sha256` in the input manifest. In the drill output these appear as `archive_sha256`, `source_sha256` and `crx_sha256` in [recovery.jsonl](recovery.jsonl).

The [helper script](recover.py) works with the frozen Python files `engine/archive.py`, `engine/core.py` and matching `engine/_native.so`. It does not need Preflate, Go or custom gzip writers for payload recovery or the GNU substitute. The measured Python 3.14 installation provided Zstandard. The tested helper uses `/usr/bin/gzip` on Linux. A clean local installation can be built from this review directory with the following commands. Use a fresh directory layout when rebuilding.

```sh
mkdir -p engine
cp ../snap/src/rinexpress/core.py ../snap/src/rinexpress/archive.py engine/
gcc -O3 -std=c11 -fPIC -shared ../snap/src/rinexpress/codec.c -o engine/_native.so
```

With the three digest variables supplied from the trusted manifest, use a new output name. These examples show independent options. For exact delivery first try the standard format decoder. The second command is the tested contingency for a classic 32K object missing its writer. Both require the original gzip digest.

```sh
python3 -B recover.py native sample.rxp original.crx.gz \
  --archive-sha256 "$RXP_SHA256" --target-sha256 "$GZIP_SHA256"

python3 -B recover.py gnu sample.rxp recovered.crx.gz \
  --archive-sha256 "$RXP_SHA256" --target-sha256 "$GZIP_SHA256"
```

For observation users who need the exact CRX text, extract that product explicitly with its own digest.

```sh
python3 -B recover.py crx sample.rxp observation.crx \
  --archive-sha256 "$RXP_SHA256" --target-sha256 "$CRX_SHA256"
```

The existing RinexPress command also accepts `unpack --payload-only`. A successful text recovery leaves the original gzip envelope unverified. Preserve the RXP archive even after text recovery. The review script checks both stored and target digests before writing and refuses to replace an existing file. If no candidate matches the original hash, keep the exact-delivery incident open and recover the pinned helper or another independent copy.

## Evidence

The [recovery test](outage.py) performs all original-byte comparisons. [Recorded outcomes](recovery.jsonl) include actual substitute digests even when different. [Independent aggregation](recovery-check.cjs) reconciles all 162 prior archive, original and payload hashes against the released receipts. See [check log](recovery-check.log), [run log](outage.log) and [five recipe-level adapter checks](selftest.log). The adapter tests include a wrong archive digest, a wrong target digest, matching reconstructions and expected rejections. [Replay instructions](REPLAY.md) describe the directory layout and exact build.


# Recovery drill after loss of writer binaries

Chosen as a follow-up to the locked Preflate challenge. Earlier released hashes and recipe IDs are known and the initial correction results have been seen. The following test concerns survival of the existing RXP format only.

## Threat

A replacement server has the preserved open text decoder, Python, ordinary zlib and the distribution's gzip command. It lacks any pinned Go or classic native writer helper. It needs the complete gzip object, not just its observation payload.

## Panel

Test all 144 West cases, including all 139 classic streams and the five literals. Include the 18 replication files already in the 109-file panel as matched Go and zlib controls. No substitutions. Source bytes and expanded payload must match their released digests. Rebuild the historical RXP container from the published metadata, header bytes and frozen text compressor. Require exact agreement with every archived delivery digest and length before scoring restoration. For the zlib level, match the recorded archive digest against permitted metadata values 1, 6 and 9.

## Experiments

Use the untouched Python decoder at 8dea0c2 with no helper artifacts present. Report whether native full restore succeeds, rejects cleanly or returns wrong bytes. Independently request CRX text only for every file and require exact payload equality. For non-literals try standard GNU gzip with fixed -n -6 on decoded text, substituting the stored gzip header in place of its ten-byte header. Separately try raw zlib level 6 with proper gzip checksum and size. Compare both by exact source bytes and a recorded digest. No tuning if any mismatch. Report control outcomes separately, including mismatches. Omit fallback helpers from the decoder environment throughout.

## Gate

Any incorrect return without detection invalidates the plan. A generic substitute is a complete contingency for a writer in this sample only if it restores every case for that recipe. Even if successful, it must still be checked by the source digest per object. Evidence about installed tools concerns those versions and this corpus only. A payload-only recovery cannot count as success on the full-delivery objective.


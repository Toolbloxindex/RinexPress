# Release receiver compatibility

**Each of three platforms recovered 299 archive cases and their exact CRX payloads.** These cases represent 288 distinct archive byte strings and 121 distinct original files. The 11 repeated archive identities are intentional legacy and opt-in comparisons. All 179 scheduled regeneration checks on each platform produced byte-identical archives, covering 168 distinct outputs.

This is an engineering regression using existing station captures, with zero new sites. The tested candidate is `b273ca3d2b3a0381af2c68d8379c6e0a4be5c420`, directly based on `02aa290c3cbe980a588c5dd0e211ed7865239ea4`. Its observation transform stays at ABI 3 and defaults to mode 129. Opt-in gzip recipe 8 requires an updated receiver. Both native tests required the earlier decoder to reject all 46 cases with recipe 8. This rejection test used Python on each native platform. The WebAssembly run used only the updated decoder.

## Offline evidence check

From the repository root run `python studies/receiver6/replay.py`. This requires only the Python standard library. The check verifies the [pinned sources](sources.json), [ordered archive identities](regression-inputs.json), [recorded sessions](sessions.json), prior generation and measurement records, recipe counts, and the regeneration schedule. Add `--check-source` to require the exact candidate source files too. A subsequent revision can change source files without invalidating the earlier measurement.

This offline check verifies the evidence. It does not decode absent station files. The original, unchanged [Python](runner/regression.py.txt) and [Node](runner/regression.cjs.txt) runners required every byte comparison to pass before printing aggregate counts. Individual checks have predetermined identities, with a completion log per runner. No per-file elapsed times were recorded. No observations, navigation data, software binaries or RXP archives are included here.

## What was measured

| Prior files | Paths | Regenerated | Selection |
|---|---:|---:|---|
| French known controls | 57 | 57 | 19 triples of legacy exact, opt-in exact and CRX-only |
| French new-date study | 114 | 114 | 38 triples with the same three paths |
| Historical writers | 128 | 8 | 64 pairs of exact and CRX-only, first case of each recipe regenerated |
| Total on each platform | 299 | 179 | All archive and inner text recoveries required |

Each runner checked the archived SHA-256, source SHA-256 and independently inflated CRX SHA-256. It then compared full restoration and payload extraction with the appropriate originals. The 299 cases included 57 literals, 121 CRX-only, six Go 1.26.12, twelve zlib, six Go 1.27.5, 44 classic 32K, six parallel, one KP 1.20.4 and 46 dictionary gzip archives. The prior [control](prior/quarter-controls.json) and [new-date](prior/quarter-cross.json) receipts are reproduced byte for byte. The [38 selected identities](prior/quarter-subset.json) link those cases to the prior French input manifest. Where that study is present in the checkout, its manifest and original receipts are checked against the pinned full-file hashes. The historical comparison uses the [prior generation receipt](../history/cross/generate.json) and [measurement file](../history/measurements.jsonl).

The private replay used the known installations and one logical processor per command. Linux took 430.03 seconds within the runner, Windows 463.75 and Node/WebAssembly 441.67. The comparisons ran on a shared machine on 20 December 2026 between 23:44:13 and 23:59:41 UTC. These durations describe the verification work only. The WebAssembly module was 497,644 bytes with SHA-256 `039f6e3afd1d7b6d3f1d33776068749ebc6cc1a92bca0520f6f9331d77004c9a`. The two native 24-test suites and the browser fixture and damage tests passed beforehand. The native reference vector came from the separate [C zlib implementation](runner/vector.cjs.txt) used in the earlier study, while Python infers pending bits from a copied compressor.

## Repeating the physical comparisons

The [input builder](runner/prepare_regression.py.txt) records the exact relative directory layout required for a physical rerun. Use the candidate tree alongside trusted checkouts of `RinexQuarter` at `41319289e3e503e6fe3f21aa5e9c57d5af7a2cea`, `RinexRelay` at `adae69628e411377386fa851026b6b908b9b7b90` and `RinexRoute` at `bc261a89eb2d2675aeef5d8b378f31d5e1da42da`. Restore the matching observation caches and original Windows exchange files under those directories. These are private local prerequisites. Install the trusted ABI 3 codec, prior writer helpers and browser engines as listed in the binary identities. Keep the candidate's Python package and helper files separate from the earlier worktrees.

The files under `runner/` are inert text copies of the original local programs. In a separate trusted build, place the reviewed programs in `build/` without the final `.txt`. The preparation script creates `build/regression-inputs.json`. Its SHA-256 must match `6ff84239117fefaf8bdbf7a41373aa461bb9d95130c86f60b52ece98e205422b` before using the two regression programs. Run Python with assertions enabled. Use the platform commands recorded in [sessions.json](sessions.json), including the working directory at the root of the candidate. A current service may no longer supply every historical file. The physical checks used locally retained copies.

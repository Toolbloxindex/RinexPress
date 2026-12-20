# Verify the French quarter-hour decision

## Offline evidence

From a checkout containing the reported results, use Python 3.12+ and Node. No input files, binaries, sockets or retrievals are needed for these checks.

```sh
python tools/quarter_select.py --check
python tools/quarter_refetch.py
python -m unittest tests.test_fixed_downloads tests.test_quarter tests.test_window
python tools/quarter_analysis.py --check
node tools/quarter_audit.cjs
```

The Python analysis recomputes all clock scenarios, station resamples, signs of the effects, coverage gates, compatibility checks and physical exchange identities. Each selected file was originally measured on native Linux. Independent verification here checks the archived evidence. It does not remeasure CPU or recover any raw station data.

The [Node check](../../tools/quarter_audit.cjs) recalculates the point estimates and all scenario clocks. It also checks a supplemental finite bootstrap distribution, added during timing before any outcomes were opened. For each of the 11 fresh codes let its count be the number of successes on one route, or the paired change in successes. Build a histogram by summing all possible code contributions successively eleven times. The integer multiplicities sum to 11¹¹. The analogous repeated-site distribution sums to 8⁸. The central 95% interval uses the first cumulative count reaching each tail probability. Discrete and simulated percentiles can differ. The exact enumeration cannot replace the original 10,000 random draws or change any gate.

## Repeat the measurement separately

Use a separate checkout with this branch’s code and pinned manifests. Keep reference receipts outside the new measurement directories. The two packages differ only in `archive.py` and `__main__.py`. Build the earlier revision in a separate trusted checkout at `adae696` as in the [high-rate build instructions](../relay/REPRODUCE.md). Retain the SHA-256-verified earlier `build/relay-native/receiver.zip` as `build/legacy-receiver.zip` in the experimental tree. It must match `46526979610426f5e63c3f8ec1435f4137ffef2d813e243c1c03452e4bd3cdd6`.

For the experimental build, reuse the verified unchanged native, classic and Go helpers or reproduce them with identical flags and toolchains. The independent converter is CRX2RNX 4.1.0. No SRNX comparison is required here. The native transform command below matches the final compile line in the earlier reference build. It is specific to the measured host. The strict replay refuses package differences including build or runtime changes.

```sh
python3 tools/build.py --gzip --gzip27
python3 tools/build_writers.py
python3 tools/build_compat.py
python3 tools/crx_reference.py
cc -std=c99 -O3 -march=native -Wall -Wextra -Werror -fPIC -shared src/rinexpress/codec.c -o src/rinexpress/_native.so
python3 tools/relay_package.py
python3 -m unittest tests.test_dictionary tests.test_gzip128
taskset -c 6 python3 tools/quarter_compare.py --smoke
```

The experimental ZIP must match the [recorded receiver](receiver.json). Use only your trusted local builds. The [Linux scorer](../../tools/quarter_compare.py) extracts the two old and two new local copies into separate directories, one sender and one recipient for each software version. Within each worker the three routes cycle in fixed order according to the preassigned record ID. Each route is charged for its own file reads, processing and writes on the local filesystem. Independent compatibility work, additional CRX extraction and epoch audits are included in total record CPU and excluded from the per-route modeled delivery time.

To reacquire original public files in a clean checkout, use the following commands. The first is optional if a complete local cache is already present. Respect the [IGN source terms](https://rgp.ign.fr/DONNEES/serveurs.php). The replay requests only the 655 admitted originals. It keeps EBN2’s missing assignment fixed even if the source subsequently becomes available. It stops on unavailable or changed inputs and saves the separate replay ledger under `cache/quarter`.

```sh
python3 tools/quarter_refetch.py --download
python3 tools/quarter_fetch.py --offline
python3 tools/quarter_compare.py --jobs 2
```

On Windows use the matching native and WebAssembly builds. The C engine must include `gz_deflate128`. The builds share the same source cache and physical exchange folder with Linux. Use Zig 0.14.1, the [pinned Go helper versions](../native-link/RUNTIME.md) and verified build inputs. The earlier 19-file controls can be run separately by adding `--controls --prior-cache PATH` to each Python exchange command and passing that prior cache as the Node command’s only argument.

```sh
python tools/build.py --zig --gzip --gzip27
python tools/build_compat.py --zig
python tools/web_compile.py
python tools/build_writers.py --web
python tools/quarter_exchange.py
```

Restore the Windows files and regenerate them on Linux with `python3 tools/quarter_exchange.py --restore`. Then run on Windows

```sh
node --max-old-space-size=150 tools/quarter_exchange.cjs
python tools/quarter_analysis.py --out build/quarter-replay
```

The three-hour timing ceiling applies from the first Linux panel launch, followed by up to 90 minutes for exchanges. A replay has its own clocks. Do not overwrite or combine historical and new receipts. Observation data, compiled binaries and receiver ZIPs stay outside version control.

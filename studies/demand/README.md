# Sending just the writer a packet needs

**At 1 Mb/s the same 16 original files arrived in 60.90 and 60.63 seconds after paying for a newly built receiver package.** Direct transfer took 85.89 seconds both times. Sending the entire software bundle took 86.25 and 86.20 seconds. A separate route using the installed GNU gzip finished in 60.55 and 60.95 seconds. All 128 recovered files matched their independent original digests.

This is a **PROMISING engineering check on one known packet**, with zero new sites. The [registered decision](plan.json) concerns six runs. Both on-demand totals had to be at least 10% below direct and full, with software at most a quarter of full size. The observed margins were 29.09% and 29.41% against direct, 29.39% and 29.66% against full, with 2.02% of the software bytes. The two GNU trials were descriptive.

## When the result helps

The four French stations in this [packet](../relay/loopback.json) all use the same classic 32 KiB writer. A sender holding the verified full build identifies the needed files from the actual packet and constructs one small ZIP. This avoids creating the other 31 combinations. The [earlier catalog measurement](../receiver/) required 19.27 seconds to build all 32 on this host. Here the two on-demand packaging steps, including verifying the packet and reading back the software, took 1.19 and 1.04 seconds. Each route also pays the initial 13.73 seconds to prepare and verify the data packet.

**The software is cold on the wire and the trust is preprovisioned.** Both sides already have independently trusted release material and the [matching Linux runtime](../native-link/RUNTIME.md). The recipient builds a fresh local subset, compares its bytes with the inert received software, and runs its own local copy. No received executable runs. This deliberately charges the transmission of software that a fully provisioned receiver could already build. It excludes distribution of the initial trusted material and deployment of the interpreter and shared libraries. A working installed receiver should use the [preinstalled route](../native-link/) and skip the software transfer.

Each row below pays for the stated software, packet and framing on the paced loopback. Sender and receiver work are serial. The same independently timed packet preparation is charged again in each applicable row. Direct gets zero sender work. The final column gives an estimated crossover against the matching direct run, holding measured non-wire time fixed.

| Route and receipt | Software B | Wire B | Sender s | Wire s | Recipient s | Total s | CPU s | Crossover Mb/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [Direct 1](r00.json) | 0 | 10,690,422 | 0 | 85.52 | 0.35 | 85.89 | 0.82 | |
| [Full 1](r01.json) | 3,362,463 | 8,189,459 | 13.91 | 65.52 | 6.82 | 86.25 | 19.27 | 0.98 |
| [Demand 1](r02.json) | 67,801 | 4,894,797 | 14.92 | 39.16 | 6.82 | 60.90 | 19.13 | 2.17 |
| [Demand 2](r03.json) | 67,801 | 4,894,797 | 14.77 | 39.16 | 6.70 | 60.63 | 19.00 | 2.20 |
| [Full 2](r04.json) | 3,362,463 | 8,189,459 | 13.90 | 65.52 | 6.78 | 86.20 | 19.07 | 0.98 |
| [Direct 2](r05.json) | 0 | 10,690,422 | 0 | 85.52 | 0.36 | 85.89 | 0.76 | |
| [GNU 1](r06.json) | 35,059 | 4,862,107 | 14.80 | 38.90 | 6.86 | 60.55 | 19.05 | 2.19 |
| [GNU 2](r07.json) | 35,059 | 4,862,107 | 14.89 | 38.90 | 7.16 | 60.95 | 19.34 | 2.15 |

The [summary](summary.json) retains unrounded timings. Total wall time includes framing and socket overhead. At 1 Mb/s the smaller package saves 46.365 seconds of wire time against direct while spending an extra 21.38 or 21.11 seconds elsewhere. At 5 Mb/s the same byte difference buys just 9.27 seconds, below that extra work. Choosing the packed route on this faster link would waste time under the same serial cost model. That extrapolation is separate from the actual 1 Mb/s runs.

The [GNU bridge](../../tools/native_gzip.py) uses a pinned preinstalled GNU gzip 1.14, restores the original retained gzip header and requires exact file and payload checks. It saved another 32,690 wire bytes, worth 0.26 seconds at 1 Mb/s. The two pairs disagree on which implementation finished sooner. There is no measured reason here to prefer one on speed. Availability and compatibility of the installed writer matter.

## Controls, scope and replay

The [32 synthetic writer mixtures](checks.json) recovered 112 artificial files and each produced the independently recorded ZIP identity. Incompatible, missing, corrupt and unlisted items are checked as described in the [methods](METHODS.md). The real packet used only the classic writer. A mixture needing several Go executables could cost much more. These are v0.5 exact archives in mode 129. No later dictionary recipe participates.

On 20 December 2026 the single-core Linux invocation ran from 23:33:06.705 through 23:41:49.266 UTC, 522.56 seconds wall including startup. Timed sections used 51.99 CPU seconds including child processes and one physical preparation. Charging preparation to each packed row in the comparison above raises the sum of those rows. The synthetic checks used another 41.57 CPU seconds and 59.21 seconds of invocation time. This was a shared host with existing single-thread work. Each wire duration lay within 0.002% of its target. No public delivery, observations downloaded for this pilot or billed processing.

Run `python tools/demand_trial.py check` to verify the stored identities, schedule and outcomes offline. The [environment](environment.json) records the historical binaries, ABI, catalog and exact prepared packet identity. To repeat on that Linux installation, use a fresh working directory with the matching trusted full bundle, catalog and 16 original hashes from the earlier work. The controls and trial create new directories and preserve failures. The harness writes receipts under `build/demand-study`.

```sh
taskset -c 6 python3 tools/demand_trial.py test
taskset -c 6 python3 tools/demand_trial.py run --cache cache/relay
```

The preregistration is in `c27caf8`, implementation in `9b8e05c`, synthetic evidence in `47ed974` and eight measured transfers in `8d7ef81`.

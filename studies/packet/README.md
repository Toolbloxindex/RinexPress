# Can another workstation restore a folder without compiling anything?

**Yes, on this 24-file exercise.** The Windows sender produced a second copy of 30,074,976 bytes from 55,240,302 bytes. All names and bytes matched on both Windows and Linux. The source files stayed unchanged. Twenty-one files shrank. Three were stored exactly as received. The packet cost includes 6,877 bytes of metadata. Charging an additional 5,314,600 bytes for the application and command still saved 35.94%. The recipient already had Node 22.

The 24 files were deliberately reused. They include the first three IDs per cohort in the earlier replication and European trials plus SPAB, TALV and SMDV. All are known cases and three are deliberate stress cases. The comparison uses the 0.5.0 delivery codec with mode 129. No later fixes or previous performance claims are being tested. The selection, costs and decision were fixed in the [plan](plan.lock.json). Implementation commit `fa60efa` preceded the field run.

| Operation | Windows | Linux under WSL |
|---|---:|---:|
| Prepare and verify | 60.87 s | — |
| Copy unchanged and check locally | 0.50 s | 1.39 s |
| Restore prepared packet including read-back | 29.82 s | 37.72 s |
| Estimated break-even for preinstalled decoder | 6.87 Mb/s | 5.54 Mb/s |
| Estimated break-even including first decoder transfer | 5.42 Mb/s | 4.37 Mb/s |

For a packet prepared in advance, divide the bits saved by the extra seconds spent at the receiver. Below that ideal serial link speed the smaller transfer can compensate for local recovery work. Above it sending the existing gzip files can finish sooner. The calculation uses the direct file copy as an estimate for local delivery work. Both runtimes used the same shared host, Linux ran on one logical processor and all paths were on the Windows volume. One observation per condition, no external traffic, no network protocol costs, pipelining, contention adjustment or uncertainty estimate. Sender cost matters when the packet is prepared on demand. The figures give no reason to switch a fast online delivery service.

The [sender index](prepare.json) contains source and packet digests. Both [Windows](windows.json) and [Linux](linux.json) receiver records contain recovered and rechecked source digests. The CLI compared every archived object against its stored hash. Independent Python code compared recovered files with the original bytes. Synthetic tests on both hosts covered an unsupported writer, a damaged container, a missing object, a wrong independent digest, a changed index, invalid names, a malformed gzip and pre-existing destinations. No originals are distributed.

## Recheck or repeat

From the repository root, `python tools/copy_study.py check` rechecks the saved panel, index, sizes, digests and break-even calculation. `node tools/copy_test.cjs` runs the synthetic tests. See [the copy guide](../../docs/copy.md).

For new timings use two hosts sharing a fresh checkout. The recorded browser engine came from version `3dcf720`, identified by SHA-256 inside each receipt. Use the same trial manifests and a trusted copy of that engine or label any version change. From the package root, fetch the two existing data panels with `python tools/replication_fetch.py` and `python tools/west_fetch.py`, or supply existing caches to the preparation command. Run the first two commands in Windows and the final two in Linux against the same directory.

```sh
python tools/copy_study.py prepare --replication cache/replication --west cache/west
python tools/copy_study.py recover
taskset -c 4 python3 tools/copy_study.py recover
python3 tools/copy_study.py report
```

Select an available processor if CPU 4 is unavailable. The new receipts go under `build/packet`. Keep them separate from the original measurements.

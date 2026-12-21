# Try a writer hint on a verified second copy

**Use this optional Python example on a trusted machine. Keep your original downloads.** It creates the same [flat packet](../../docs/copy.md) as the Node utility. An unknown recipient gets unchanged files by default. An operator who has checked the recipient's capabilities can explicitly request compressed objects, then choose whether the sender may try its last successful gzip writer on the next file.

The example works locally. It neither contacts another machine nor sends software. It makes no claim about live station availability or network speed.

## Try it without a compiler

Choose an ordinary flat directory called `originals` with 1 to 50,000 trusted, nonempty files, each at most 48 MiB. Names must begin with a letter or digit and use portable ASCII letters, digits, dots, underscores or hyphens ending in `.crx` or `.crx.gz`. No links, subdirectories, reserved Windows device names or case collisions. Use a private, stable source directory, outside `src` and `tools`. Every destination must be new.

Run in the project root using an isolated trusted Python 3.12 or later. This direct example needs no compiled helpers.

```sh
python -I tools/checked_batch.py prepare originals direct-packet
```

Record the returned `indexSHA256` independently. Supply those exact 64 lower-case hex characters as `$PIN` to the recipient through a trusted channel. A checksum delivered only inside the packet is replaceable along with the contents.

```sh
python -I tools/checked_batch.py restore direct-packet direct-restored --pin "$PIN"
```

The packet contains numbered objects, `index.json` and `index.sha256`. Keep the whole directory together. `netSavedBytesWithPin` subtracts all object and index bytes and a second 64-byte pin from the bare source byte count. A nonpositive result means no byte saving. The direct example adds index overhead by design. Use the original files directly if a separate checked packet has no value.

## Opt into a compatible receiver

Check the installed software on both sides before packing. This example uses the local v0.6 candidate with mode 129, Python 3.14 and standard-library Zstandard, or Python 3.12+ with the pinned [Python package](../../requirements.txt). The full native build needs a C compiler and the two Go versions described in the [build guide](../../docs/reproduce.md). In a trusted source tree with the toolchains configured, build with `python tools/build.py --gzip --gzip27`, `python tools/build_compat.py` and `python tools/build_writers.py`. The latter two can fetch dependencies unless run with `--offline` and a populated build cache. Never execute software from an incoming packet.

| Receiver agreement | Sender option | Eligibility |
|---|---|---|
| Unconfirmed | None | Unchanged objects only |
| Mode 129 and the complete v0.5 writer set | `--peer v05` | Existing recipes through 7 |
| Explicitly supports recipe 8 as well | `--peer v06-128` | Also permits 128 KiB dictionary streams |

The profile records the operator's decision. No version string or remote negotiation establishes compatibility. Use the same profile to restore. The checked command itself needs the current native library for compressed copies. An actual older receiver can read a compatible packet through its existing reader.

```sh
python -I tools/checked_batch.py prepare originals packet --peer v06-128 --hint --details
python -I tools/checked_batch.py restore packet restored --peer v06-128 --pin "$PIN"
```

Use the **new** pin from that preparation. Omitting `--hint` performs ordinary writer discovery for each gzip. Omitting `--details` suppresses per-file evidence in the JSON report. Neither option changes the packet schema.

- The first eligible gzip requires ordinary discovery. The [hinted sender](../../tools/dispatch_codec.py) remembers one verified writer and level for this command only. Every provisional archive must pass a complete ordinary decode against the input. A recognized stale writer triggers a full retry. Unexpected verification failures stop the command.
- Plain CRX, unsupported writers and archives that do not shrink remain original bytes. A declared inflated size above the browser's 48 MiB cap also keeps the original. The size field can veto a trial, never authorize one. Byte preservation does not certify valid observations.
- A successful exit checks source bytes again, verifies written objects by read-back, and validates the index. Restore checks the supplied pin, each object, its recipe and the recovered length and digest. Filesystem times and permissions are omitted. Stop on any failure. A partial new directory may remain and is incomplete. Keep the originals and rerun into a new directory only after diagnosing the cause.

## What starting cold cost in this example

The artificial [fixture](../../tools/fixture.py) generated seven different files totaling 1,128,258 B. Three used the 128 KiB writer, two used zlib level 6, one used gzip level 0 and one was plain CRX. Each row starts new CLI processes on installed software, with warm system caches possible. Times include process startup, codec work, local disk operations and checks. No transport or software installation was timed.

| Preparation | Packed | Packet B | Saved B after pin | Linux prepare / restore, s | Windows prepare / restore, s |
|---|---:|---:|---:|---:|---:|
| Unchanged | 0 | 1,130,095 | −1,901 | 0.964 / 0.704 | 0.347 / 0.488 |
| Ordinary v0.6 | 5 | 838,500 | 289,694 | 2.327 / 1.214 | 2.091 / 0.940 |
| Hinted v0.6 | 5 | 838,500 | 289,694 | 2.159 / 1.451 | 1.639 / 0.778 |
| Hinted v0.5 profile | 2 | 1,013,518 | 114,676 | 2.435 / 1.300 | 1.649 / 0.737 |

With the v0.6 hint, Linux spent 396 ms on the first writer choice and full verification, then 59 and 64 ms reusing it. The next writer changed. Rejection, retry and verification cost 212 ms versus 161 ms for ordinary discovery. The unsupported level-0 file also rejected the hint, used 395 ms and went out unchanged. The two Linux processes together took slightly longer with hints in this run. The two Windows processes were quicker. These are single engineering checks on one busy host, with no speed guarantee.

If the receiver also needs software, a measured, inert ZIP inventory of the six native binaries and six Python files was **3,360,055 B on Linux** and **3,662,807 B on Windows**. It excludes Python, system libraries, external Zstandard where needed, trust establishment and setup labor. Counting another 64 B for a trusted software digest, one shipment loses on bytes alone. It would take 12 and 13 batches with these same v0.6 savings respectively to cover that charge, or 30 and 32 at the v0.5 profile savings. These are accounting examples. No executable inventory ships in the data.

## Recheck the evidence

At source revision `18f19e7`, [Linux](linux.json) and [Windows](windows.json) generated the same four packet indexes and objects, including identical ordinary and hinted v0.6 packets. The [reader checks](readers.json) include an actual v0.5 Linux codec, which restored the legacy packet and rejected recipe 8. The v0.6 Linux reader restored the new packet. Node 22.17.1 with the trusted v0.6 application restored both. Earlier trial code `e833700` also passed these seven-file checks before the 48 MiB veto was added. A separate 49 MiB artificial expansion now exercises that boundary.

Run the first command without native binaries on Python 3.11+ to rebuild the eight indexes from the recorded facts, compare the pinned digests, and check the totals and receiver outcomes. Add `--check-source` to check the Python sources against the inventory. The release checker restores the earlier version label in memory before hashing `__init__.py`. All other bytes must match. See the [reproduction guide](../../docs/reproduce.md) for a direct check at revision 7e6f239. The other commands use an installed native build. Choose a new, empty destination name for the final command. It generates its own inputs and calls prepare and restore as separate processes.

```sh
python -I examples/checked-batch/check.py
python -m unittest -v tests.test_checked_batch
python -I tools/checked_batch_demo.py artificial-example
```

The [controls](../../tests/test_checked_batch.py) include a wrong pin, a changed object, a repinned traversal name, output collisions, changed source, incompatible profiles, links on Linux, and the large payload veto. All ten ran on Linux. Windows skipped symlink creation. None of these artificial checks adds a field observation.

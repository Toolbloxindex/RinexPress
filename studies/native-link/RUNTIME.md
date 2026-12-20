# What the receiver includes

These measurements assume a compatible Linux computer and a trusted copy of the codec. The [command](../../tools/native_copy.py) uses CPython with `-I -S -B` to avoid site packages and writing bytecode. It requires Python 3.14 or later with [compression.zstd](https://docs.python.org/3.14/library/compression.zstd.html). A minimal distribution can omit that extension. Confirm the runtime locally before a transfer.

The [Linux package](../../tools/relay_package.py) is 3,354,701 bytes. It contains four Python source files, two C shared objects and four Go executables. The separate [copy command](../../tools/native_copy.py) adds 7,762 bytes, for 3,362,463 bytes before wire framing. That total excludes the installed interpreter, operating system, standard library and dynamic dependencies. The cold run counts the time to send the software. The experiment never executes or writes the software arriving on the socket. For installation it reads a matching independently trusted local package. SHA-256 confirms identity against a separate trusted reference. An index and a checksum received together do not establish who sent them.

## Tested host

| Component | Configuration and dependency evidence |
|---|---|
| Host | Ubuntu in WSL, x86-64, Linux kernel 6.18.58.1, glibc 2.43 |
| Interpreter | CPython 3.14.4, linked to zlib 1.3.1 through its built-in zlib module |
| Zstandard | Python extension linked to `libzstd.so.1`, runtime 1.5.7. The full import list is recorded by [native_abi.py](../../tools/native_abi.py). |
| C codec | GCC 15.2.0 with `-O3 -march=native` in [build_reference.sh](../../tools/build_reference.sh). A different CPU can require a rebuild. |
| Historical helpers | Go 1.26.12, Go 1.27.5 and the two [pinned Go modules](../../tools/writers/) built with cgo disabled. |
| Direct ELF dependencies | Highest observed GLIBC symbol version is 2.38 in the interpreter, 2.34 in the ctypes extension, and 2.14 in both supplied C objects. The four Go helpers declare no dynamic library requirements. |

These are observations from this build. A GLIBC symbol version alone cannot establish compatibility across distributions, interpreters or processors. The trusted system image must supply indirect dependencies as well. A cold recipient with no compatible runtime would face extra costs outside the measured trial. The repository excludes compiled binaries and the Python interpreter.

## Local checks

Check the Python installation and dynamic libraries without reading any station data.

```sh
python3 -I -S -c 'from compression import zstd; import ctypes, hashlib, sys, zlib; print(sys.version, zstd.zstd_version, zlib.ZLIB_RUNTIME_VERSION)'
python3 tools/native_abi.py
```

The latter check needs `readelf` and the built native codec. Use the same compiler, platform, Go versions and pinned sources to reproduce the exact ZIP. A differing binary digest means the pinned measurement harness must stop. A fresh port requires its own recorded build and comparison. Any generated package must be kept independently of the files it is meant to recover.

## Packet contract

The [native command](../../tools/native_copy.py) accepts ordinary local directories containing trusted `.crx` or `.crx.gz` files. It writes into a new destination, never into its source. A source may be at most 48 MiB. The packet holds an ordered, compact JSON index, its checksum and one numbered object per original. Each object is either the complete, verified RXP1 archive or the original if at least as small. It reports the index digest for independent retention. Packet metadata can make the final set larger than the input even after choosing smaller individual objects.

The restoring side requires the external index digest, validates the names, numbered objects and hashes, and rereads the newly restored bytes. Verify all outputs against an independent manifest before relying on them. Keep the originals and avoid untrusted archives. The benchmark includes no authentication service, fault-tolerant updates, repair of lost media or automatic software distribution. A trusted local directory has to remain unchanged during each operation.

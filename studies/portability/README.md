# Same-file development and portability controls

This study reuses all six development stations. No inferential claim is made from these files.

The frozen first prototype is [e41e2ea](https://github.com/Toolbloxindex/RinexPress/commit/e41e2eacd691c8aaafac6ea0c6cbfa5cb2bd93d2). Its apparent 10.17% median gain over the best per-file direct specialist setting fell to 5.63% after additionally trying XZ6 and Zstandard 9 and 19 on top of SRNX in scan mode with both margins off. See secondary.json. Each secondary stream was decoded back to the exact SRNX stream before its size was admitted. This is a more demanding comparator for a cold archive.

The later build uses channel numbers from the header, integer normalized least mean squares and indicator prediction. Windows (Zig 0.14.1, CPython 3.12) and Linux (GCC, CPython 3.14) produced identical archive bytes for all six files, including the gzip reproduction recipe. Linux also read the Windows files and compared the restored bytes to the originals. The two tables record checksums and sizes, including the full RXP1 envelope. The Go writer is pinned to 1.26.12. Go 1.27.5 recreated zero of the six source files during the initial probe.

Use the same shared output folder when running the two commands on different builds, after running the development replay once on each.

```sh
python tools/cross_build.py cache/crx build/cross windows
python3 tools/cross_build.py cache/crx build/cross linux
```

The Linux native test completed 1,200 round trips under AddressSanitizer and UndefinedBehaviorSanitizer, including every mode and noncanonical or shortened observations. Re-run it with `bash tools/check_native.sh`. This is a functional check on synthetic fixtures. It does not certify hostile-input handling.

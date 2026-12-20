#!/usr/bin/env bash
# Run in the RinexPress repository on Linux x86-64 with AVX2.
# Sources: https://github.com/entrope/srnx and https://github.com/BLAKE3-team/BLAKE3
# Expected sibling commits 073cfefda0690195229fc6520d083b8011623e0f and df610ddc3b93841ffc59a87e3da659a15910eb46
set -euo pipefail
BASE="$PWD"
SRC="$(cd "${1:-../srnx}" && pwd)"
B3="$(cd "${2:-../blake3}/c" && pwd)"
[[ $(git -c safe.directory="$SRC" -C "$SRC" rev-parse HEAD) == 073cfefda0690195229fc6520d083b8011623e0f ]] || exit 3
[[ $(git -c safe.directory="${B3%/c}" -C "${B3%/c}" rev-parse HEAD) == df610ddc3b93841ffc59a87e3da659a15910eb46 ]] || exit 4
grep -qw avx2 /proc/cpuinfo || { echo "AVX2 required for this reference configuration"; exit 5; }
mkdir -p build/reference
cd build/reference
cc --version | head -1
opts=(-O3 -march=native -DNDEBUG -DHAVE_BLAKE3 -DHAVE_AVX2 -I"$SRC" -I"$B3")
cc "${opts[@]}" -c "$B3"/{blake3,blake3_dispatch,blake3_portable}.c "$B3"/blake3_{sse2,sse41,avx2,avx512}_x86-64_unix.S
cc "${opts[@]}" -c "$SRC"/rinex/{crx_parse,digest,parse_std,parse_avx2,rinex_buffer,rinex_crlf,rinex_decomp,rinex_load,rinex_mmap,rinex_record,rinex_stdio,rnx_parse,rnx_priv,srnx,srnx_parse,transpose}.c
ar rcs libs.a ./*.o
for cmd in rnx2srnx srnx2rnx rnxcmp; do
    cc "${opts[@]}" "$SRC/bin/$cmd.c" libs.a -lm -o "$cmd"
done
./rnx2srnx --help | head -8
cd "$BASE"
cc -std=c99 -O3 -march=native -Wall -Wextra -Werror -fPIC -shared src/rinexpress/codec.c -o src/rinexpress/_native.so
python3 -m unittest discover -s tests -f

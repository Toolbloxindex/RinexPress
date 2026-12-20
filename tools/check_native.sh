#!/usr/bin/env bash
# Run in the source root under Linux with GCC and libasan installed.
set -euo pipefail
mkdir -p build
python3 tools/fixture.py > build/artificial.crx
cc -std=c99 -O1 -g -fno-omit-frame-pointer -Wall -Wextra -Werror -fsanitize=address,undefined -fno-sanitize-recover=all tools/check_native.c -o build/check_native
build/check_native build/artificial.crx

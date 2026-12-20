/* Round-trip test for truncated, noncanonical and missing observations.
   Compile with ASan and UBSan as documented in tools/check_native.sh. */
#include "../src/rinexpress/codec.c"
#include <stdio.h>
#include <stdlib.h>

static uint32_t seed = 20261220;
static uint32_t next_sample(void) {
    seed = seed * 1664525u + 1013904223u;
    return seed;
}
int main(int argc, char **argv) {
    if (argc != 2)
        return 2;
    FILE *f = fopen(argv[1], "rb");
    if (!f)
        return 3;
    size_t max = 128 * 1024;
    u8 *src = malloc(max), *tmp = malloc(max), *raw = malloc(max), *layout = malloc(max);
    u8 *sym = malloc(max + 32), *tail = malloc(2 * max + 32);
    Workspace *w = malloc(sizeof(*w));
    if (!src || !tmp || !raw || !layout || !sym || !tail || !w)
        return 4;
    size_t n = fread(src, 1, max, f);
    fclose(f);
    if (n < 4096)
        return 5;
    const char chars[] = "0123456789- & \r\n*XG>L1";
    size_t cases = 0;
    for (int i = 0; i < 1200; i++) {
        size_t length = i < 128 ? n : next_sample() % n;
        memcpy(tmp, src, length);
        if (i >= 128 && length) {
            unsigned changes = next_sample() % 25;
            for (unsigned j = 0; j < changes; j++)
                tmp[next_sample() % length] = (u8)chars[next_sample() % (sizeof(chars) - 1)];
        }
        size_t sizes[47] = {0}, decoded[47] = {0};
        int mode = i < 128 ? i : (i % 4 ? 127 : (int)(next_sample() & 127));
        memset(w, 0, sizeof(*w));
        int rc = transform(0, mode, w, tmp, length, layout, length, sym, length + 32, tail,
                           2 * length + 32, sizes);
        if (rc) {
            fprintf(stderr, "encode failed %d case %d\n", rc, i);
            return 6;
        }
        memset(w, 0, sizeof(*w));
        rc = transform(1, mode, w, layout, sizes[0], raw, length, sym, sizes[1], tail, sizes[2],
                       decoded);
        if (rc || decoded[0] != length || memcmp(tmp, raw, length)) {
            fprintf(stderr, "mismatch %d case %d mode %d\n", rc, i, mode);
            return 7;
        }
        cases++;
    }
    printf("Verified %zu native round trips, including all 128 mode values.\n", cases);
    free(src);
    free(tmp);
    free(raw);
    free(layout);
    free(sym);
    free(tail);
    free(w);
    return 0;
}

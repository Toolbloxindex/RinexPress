/* Raw DEFLATE using a custom 32K token buffer with the 15-bit hash index.
   build_compat.py creates a clearly marked, altered zlib source in build/.
   This bridge consumes the raw, already validated CRX. */
#include "zlib.h"

#ifdef _WIN32
#define API __declspec(dllexport)
#else
#define API
#endif

API unsigned rx_deflate(const unsigned char *in, unsigned n, unsigned char *out,
                        unsigned capacity, int level) {
    z_stream s = {0};
    if (deflateInit2(&s, level, Z_DEFLATED, -15, 9, Z_DEFAULT_STRATEGY) != Z_OK)
        return 0;
    s.next_in = (Bytef *)in;
    s.avail_in = n;
    s.next_out = out;
    s.avail_out = capacity;
    int r = deflate(&s, Z_FINISH);
    unsigned written = s.total_out;
    int ok = r == Z_STREAM_END && s.avail_in == 0;
    deflateEnd(&s);
    return ok ? written : 0;
}

/* WebAssembly bridge. All payload buffers are owned by the worker.
   A single instance lives for one round trip. No file or network imports. */
#include "zlib.h"
#include "zstd.h"
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#define MAX_INPUT (48u << 20)
typedef unsigned char byte;
size_t layout_cap(size_t n) { return ZSTD_compressBound(n); }
size_t layout_pack(const byte *in, size_t n, byte *out, size_t cap) {
  if (n > MAX_INPUT)
    return 0;
  ZSTD_CCtx *ctx = ZSTD_createCCtx();
  if (!ctx)
    return 0;
  size_t r = ZSTD_CCtx_setParameter(ctx, ZSTD_c_compressionLevel, 7);
  if (!ZSTD_isError(r))
    r = ZSTD_CCtx_setParameter(ctx, ZSTD_c_checksumFlag, 1);
  if (!ZSTD_isError(r))
    r = ZSTD_compress2(ctx, out, cap, in, n);
  ZSTD_freeCCtx(ctx);
  return ZSTD_isError(r) ? 0 : r;
}

unsigned layout_open(const byte *in, size_t n, byte *out, size_t cap) {
  if (cap > MAX_INPUT || ZSTD_getFrameContentSize(in, n) != cap ||
      ZSTD_findFrameCompressedSize(in, n) != n)
    return 0;
  size_t result = ZSTD_decompress(out, cap, in, n);
  return !ZSTD_isError(result) && result == cap;
}

unsigned gz_unpack(const byte *in, unsigned n, byte *out, unsigned cap) {
  z_stream s = {0};
  s.next_in = (Bytef *)in;
  s.avail_in = n;
  s.next_out = out;
  s.avail_out = cap;
  if (cap > MAX_INPUT + 1 || inflateInit2(&s, 31) != Z_OK)
    return 0;
  int r = inflate(&s, Z_FINISH);
  unsigned written = s.total_out;
  int ok = r == Z_STREAM_END && s.avail_in == 0;
  inflateEnd(&s);
  return ok ? written + 1 : 0;
}

unsigned gz_deflate(const byte *in, unsigned n, byte *out, unsigned cap,
                    int level) {
  z_stream s = {0};
  if (n > MAX_INPUT ||
      deflateInit2(&s, level, Z_DEFLATED, -15, 8, Z_DEFAULT_STRATEGY) != Z_OK)
    return 0;
  s.next_in = (Bytef *)in;
  s.avail_in = n;
  s.next_out = out;
  s.avail_out = cap;
  int r = deflate(&s, Z_FINISH);
  unsigned written = s.total_out;
  int ok = r == Z_STREAM_END && s.avail_in == 0;
  deflateEnd(&s);
  return ok ? written : 0;
}
uint32_t checksum(const byte *in, unsigned n) {
  return (uint32_t)crc32(0L, in, n);
}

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
/* Byte-compatible with the 128-KiB dictionary layout described in pigz 2.8.
   The Python implementation reconstructs the pending bits on a copy. Here
   zlib exposes them directly. An empty non-final fixed block consumes ten
   bits (RFC 1951), so adding one to three blocks aligns any even residue. */
static int finish_slice(z_stream *s) {
  int bits = 0;
  unsigned pending = 0;
  if (deflate(s, Z_BLOCK) != Z_OK || s->avail_in || !s->avail_out ||
      deflatePending(s, &pending, &bits) != Z_OK || pending || bits < 0 ||
      bits > 7)
    return 0;
  if (bits & 1) {
    if (deflate(s, Z_SYNC_FLUSH) != Z_OK)
      return 0;
  } else if (bits) {
    const int blocks = (8 - bits) / 2;
    for (int i = 0; i < blocks; ++i)
      if (deflatePrime(s, 10, 2) != Z_OK)
        return 0;
    if (deflate(s, Z_BLOCK) != Z_OK)
      return 0;
  }
  return s->avail_out && deflatePending(s, &pending, &bits) == Z_OK &&
         pending == 0 && bits == 0;
}

unsigned gz_deflate128(const byte *in, unsigned n, byte *out, unsigned cap,
                       int level) {
  const unsigned slice = 131072, history = 32768;
  z_stream s = {0};
  if (n > MAX_INPUT || !cap || level != 6 ||
      deflateInit2(&s, level, Z_DEFLATED, -15, 8, Z_DEFAULT_STRATEGY) != Z_OK)
    return 0;
  s.next_out = out;
  s.avail_out = cap;
  unsigned written = 0;
  for (unsigned pos = 0;; pos += slice) {
    if (pos && (deflateReset(&s) != Z_OK ||
                deflateSetDictionary(&s, in + pos - history, history) != Z_OK))
      break;
    s.next_in = (Bytef *)(in + pos);
    if (n - pos <= slice) {
      s.avail_in = n - pos;
      if (deflate(&s, Z_FINISH) == Z_STREAM_END && !s.avail_in)
        written = cap - s.avail_out;
      break;
    }
    s.avail_in = slice;
    if (!finish_slice(&s))
      break;
  }
  return deflateEnd(&s) == Z_OK ? written : 0;
}

uint32_t checksum(const byte *in, unsigned n) {
  return (uint32_t)crc32(0L, in, n);
}

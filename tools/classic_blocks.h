/* RinexPress compatibility logic for zlib 1.3.2, included in an altered
   deflate.c. Only the optional 32K-token block writer uses this behavior.

   The writer being matched checks periodically for blocks with few matches
   and inexpensive distance codes. Estimate the bytes from the token count
   and the distance histogram. Distance extra-bit widths follow RFC 1951
   section 3.2.5. Retain the usual hard buffer limit in the caller. */
static int rx_early_block(const deflate_state *s) {
#ifdef LIT_MEM
    const unsigned tokens = s->sym_next;
#else
    const unsigned tokens = s->sym_next / 3;
#endif
    if (s->lit_bufsize != 32768 || s->level < 3 || tokens == 0 ||
        tokens % 4096 != 0)
        return 0;
    unsigned match_count = 0;
    unsigned distance_bits = 0;
    for (unsigned k = 0; k < D_CODES; ++k) {
        const unsigned n = s->dyn_dtree[k].Freq;
        const unsigned width = k < 4 ? 5 : 4 + k / 2;
        match_count += n;
        distance_bits += n * width;
    }
    const unsigned estimate = tokens + distance_bits / 8;
    const long source_bytes = (long)s->strstart - s->block_start;
    return match_count * 2 < tokens && 2L * estimate + 1 < source_bytes;
}

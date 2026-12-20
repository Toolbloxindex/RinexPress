// A minimal single-thread adapter for known-good archived raw DEFLATE streams.
#include <cstdint>
#include <cstring>
#include <vector>
#include "preflate.h"
using Byte = unsigned char;
using V = std::vector<Byte>;
extern "C" int split_stream(const Byte *body, size_t n, Byte *plain, size_t nplain,
                            Byte *corr, size_t maxcorr, size_t *written) noexcept {
  try {
    V a,b,c(body,body+n);
    if (!preflate_decode(a,b,c)) return 1;
    if (a.size()!=nplain || b.size()>maxcorr) return 2;
    std::memcpy(plain,a.data(),a.size());
    if (!b.empty()) std::memcpy(corr,b.data(),b.size());
    *written=b.size();
    return 0;
  } catch(...) {return 3;}
}
extern "C" int join_stream(const Byte *plain,size_t nplain,const Byte *corr,size_t ncorr,
                          Byte *body,size_t n) noexcept {
  try {
    V a(plain,plain+nplain),b(corr,corr+ncorr),c;
    if (!preflate_reencode(c,b,a)) return 1;
    if (c.size()!=n) return 2;
    std::memcpy(body,c.data(),c.size());
    return 0;
  } catch(...) {return 3;}
}

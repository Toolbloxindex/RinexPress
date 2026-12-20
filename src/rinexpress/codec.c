/* Arc. Reversible integer and epoch prediction for Compact RINEX.
   Experimental research code. All state is per-block and caller-supplied. */
#include <stddef.h>
#include <stdint.h>
#include <string.h>
#ifdef _WIN32
#define API __declspec(dllexport)
#else
#define API __attribute__((visibility("default")))
#endif
typedef uint8_t u8;
typedef int64_t i64;
typedef uint64_t u64;
typedef uint32_t u32;
#define NF 64
#define SYS 26
#define SAT 100
#define MAXE 1024
#define LIM 1000000000000LL
#define REF 1575420LL
#define NSYM 46
#define NKIND 14
#define F_CLOCK 1
#define F_GRID 2
#define F_ORDER 4
#define F_FLAGS 8
#define F_CHANNEL 16
#define F_ADAPT 32
#define F_SHAPE 64
#define F_ZERO 128
#define F_PAD 256
#define F_ARC 512
typedef struct {
    i64 a, d1, d2, drift, ema;
    int step, trained;
    int e[3];
    u8 lower_order;
} State;
typedef struct {
    int n;
    u8 kind[NF], band[NF], attr[NF], strength[NF];
} Schema;
typedef struct {
    uint16_t c[NSYM + 1];
} Cdf;
#define INPUTS 8
typedef struct {
    int wt[INPUTS];
} Linear;
typedef struct {
    i64 mean;
    int n;
} Avg;
typedef struct {
    State state[SYS][SAT][NF];
    Schema schema[SYS];
    u8 epoch[MAXE];
    int seen, remain, sv, sys, clock, header;
    int dt, all_ssi, rounded_ssi;
    int8_t channels[SAT];
    Linear weights[SYS][NF][2];
    Avg phase, rate;
    Cdf cdf[NKIND][20];
    int grid;
    u8 lastflag[SYS][SAT][NF * 2];
} Workspace;
typedef struct {
    int dec, mode;
    u8 *sym, *tail;
    size_t ns, nt, i, j;
    u64 buf;
    int bits;
    u32 range, code;
    u64 low;
    size_t deferred;
    u8 cache;
    size_t hist[NKIND][3];
} Stream;
typedef struct {
    const u8 *a, *b;
    i64 number;
    int coded, reset;
} Field;
API int codec_version(void) { return 4; }
API size_t workspace_size(void) { return sizeof(Workspace); }
static int topbit(u64 num) {
#if defined(__GNUC__) || defined(__clang__)
    return num ? 63 - __builtin_clzll(num) : 0;
#else
    int n = 0;
    while (num > 1) {
        num >>= 1;
        n++;
    }
    return n;
#endif
}
static i64 mag(i64 x) { return x < 0 ? -x : x; }
static i64 clip(i64 v, i64 q) { return v < -q ? -q : v > q ? q : v; }

static int digit(u8 c) { return c >= '0' && c <= '9'; }
static int read3(const u8 *p) {
    int x = 0;
    for (int i = 0; i < 3; i++) {
        if (p[i] == ' ')
            continue;
        if (!digit(p[i]))
            return -1;
        x = x * 10 + p[i] - '0';
    }
    return x;
}
static i64 rnd(i64 a, i64 b) { return a >= 0 ? (a + b / 2) / b : -((-a + b / 2) / b); }
static i64 bound(i64 x) { return (x > LIM || x < -LIM) ? 0 : x; }
/* Nominal kHz only. Imprecision is paid for in the encoded residual. */
static int freq(int sys, u8 band) {
    if (sys == 'R' - 'A') {
        if (band == '1')
            return 1602000;
        if (band == '2')
            return 1246000;
        if (band == '3')
            return 1202025;
    }
    if (sys == 'C' - 'A' && band == '2')
        return 1561098;
    if (sys == 'C' - 'A' && band == '6')
        return 1268520;
    switch (band) {
    case '1':
        return 1575420;
    case '2':
        return 1227600;
    case '5':
        return 1176450;
    case '6':
        return 1278750;
    case '7':
        return 1207140;
    case '8':
        return 1191795;
    }
    return 0;
}
static int parse(const u8 *a, const u8 *b, i64 *v) {
    if (b == a || b - a > 13)
        return 0;
    int sign = *a == '-';
    if (sign)
        a++;
    if (a == b || b - a > 12 || (*a == '0' && (b - a > 1 || sign)))
        return 0;
    i64 r = 0;
    for (; a < b; a++) {
        if (!digit(*a))
            return 0;
        r = r * 10 + (*a - '0');
    }
    *v = sign ? -r : r;
    return 1;
}
static int printnum(u8 *out, size_t cap, i64 v) {
    u8 buf[24];
    int count = 0;
    u64 t = v < 0 ? (u64)(-v) : (u64)v;
    do {
        buf[count++] = (u8)('0' + t % 10);
        t /= 10;
    } while (t);
    if (v < 0)
        buf[count++] = '-';
    if ((size_t)count > cap)
        return -1;
    for (int j = 0; j < count; j++)
        out[j] = buf[count - 1 - j];
    return count;
}

/* Byte-range code the occupied bit length. The remaining low bits
   go directly into a bypass stream, including the sign. */
static int shift_low(Stream *s) {
    u32 x = (u32)s->low;
    u8 carry = (u8)(s->low >> 32);
    if (carry || x < 0xff000000u) {
        u8 emit = s->cache;
        do {
            if (s->i >= s->ns)
                return 0;
            s->sym[s->i++] = (u8)(emit + carry);
            emit = 255;
        } while (--s->deferred);
        s->cache = (u8)(x >> 24);
    }
    s->deferred++;
    s->low = (u32)(x << 8);
    return 1;
}
static void init_cdf(uint16_t *f) {
    for (int k = 0; k <= NSYM; k++)
        f[k] = (uint16_t)k;
}
static int symbol(Stream *s, Cdf *cdf, int size) {
    uint16_t *f = cdf->c;
    if (!f[NSYM])
        init_cdf(f);
    u32 unit = s->range / f[NSYM];
    if (s->dec) {
        u32 point = s->code / unit;
        if (point >= f[NSYM])
            return -1;
        int l = 0, h = NSYM;
        while (h - l > 1) {
            int m = (h + l) / 2;
            if (f[m] <= point)
                l = m;
            else
                h = m;
        }
        size = l;
        s->code -= unit * f[l];
    } else
        s->low += unit * f[size];
    s->range = unit * (f[size + 1] - f[size]);
    while (s->range < 0x01000000u) {
        s->range <<= 8;
        if (s->dec) {
            if (s->i >= s->ns)
                return -1;
            s->code = (s->code << 8) | s->sym[s->i++];
        } else if (!shift_low(s))
            return -1;
    }
    for (int j = size + 1; j <= NSYM; j++)
        f[j] += 4;
    if (f[NSYM] >= 8192) {
        int total = 0, prev = 0;
        for (int j = 1; j <= NSYM; j++) {
            total += (f[j] - prev + 1) / 2;
            prev = f[j];
            f[j] = (uint16_t)total;
        }
    }
    return size;
}
static int residual(Workspace *w, Stream *s, i64 *x, i64 p, int kind, State *st) {
    if (kind < 0 || kind >= NKIND)
        return 0;
    int ctx = topbit((u64)(st->ema / 16) + 1);
    if (ctx > 18)
        ctx = 18;
    if (st->step < 2)
        ctx = 19;
    Cdf *cdf = &w->cdf[kind][ctx];
    i64 d;
    int n;
    size_t left = s->i;
    if (!s->dec) {
        d = *x - p;
        u64 v = (d >= 0 ? 2 * (u64)d : 2 * (u64)(-d) - 1) + 1;
        n = topbit(v);
        if (n >= NSYM || symbol(s, cdf, n) < 0)
            return 0;
        s->buf |= (v & (((u64)1 << n) - 1)) << s->bits;
        s->bits += n;
        while (s->bits >= 8) {
            if (s->j >= s->nt)
                return 0;
            s->tail[s->j++] = (u8)s->buf;
            s->bits -= 8;
            s->buf >>= 8;
        }
    } else {
        n = symbol(s, cdf, 0);
        if (n < 0 || n >= NSYM)
            return 0;
        while (s->bits < n) {
            if (s->j >= s->nt)
                return 0;
            s->buf |= ((u64)s->tail[s->j++]) << s->bits;
            s->bits += 8;
        }
        u64 v = ((u64)1 << n) | (s->buf & (((u64)1 << n) - 1));
        s->buf >>= n;
        s->bits -= n;
        v -= 1;
        d = (v & 1) ? -(i64)((v + 1) / 2) : (i64)(v / 2);
        *x = p + d;
        if (*x <= -LIM || *x >= LIM)
            return 0;
    }
    if (st->step >= 2) {
        i64 val = mag(d);
        if (val > 131072)
            val = 131072;
        if (st->step == 2 || !st->ema)
            st->ema = val * 16;
        else
            st->ema += val - (st->ema + 8) / 16;
    }
    s->hist[kind][0]++;
    s->hist[kind][1] += n;
    s->hist[kind][2] += s->i - left;
    return 1;
}

static void header(Workspace *w, const u8 *line, size_t n) {
    if (n >= 73 && !memcmp(line + 60, "END OF HEADER", 13)) {
        w->header = 0;
        for (int s = 0; s < SYS; s++) {
            Schema *obs = &w->schema[s];
            for (int i = 0; i < obs->n; i++)
                for (int j = 0; j < obs->n; j++) {
                    if (obs->kind[j] == 'S' && obs->attr[j] == obs->attr[i] &&
                        obs->band[j] == obs->band[i])
                        obs->strength[i] = (u8)(j + 1);
                }
        }
        return;
    }
    if (n >= 80 && !memcmp(line + 60, "GLONASS SLOT / FRQ #", 20)) {
        for (int i = 4; i <= 53; i += 7) {
            if (line[i] != 'R' || !digit(line[i + 1]) || !digit(line[i + 2]))
                continue;
            int id = (line[i + 1] - '0') * 10 + (line[i + 2] - '0');
            if (!digit(line[i + 5]))
                continue;
            int k = line[i + 5] - '0';
            if (line[i + 4] == '-')
                k = -k;
            if (k >= -7 && k <= 6)
                w->channels[id] = (int8_t)k;
        }
    }
    if (n >= 68 && !memcmp(line + 60, "INTERVAL", 8)) {
        int v = 0;
        for (int i = 0; i < 10; i++) {
            if (line[i] == ' ')
                continue;
            if (!digit(line[i]))
                break;
            v = v * 10 + line[i] - '0';
            if (v > 3600)
                break;
        }
        if (v > 0 && v <= 3600)
            w->dt = v;
    }
    if (n < 79 || memcmp(line + 60, "SYS / # / OBS TYPES", 19))
        return;
    if (line[0] != ' ') {
        w->sys = line[0] - 'A';
        if (w->sys < 0 || w->sys >= SYS)
            return;
        w->schema[w->sys].n = 0;
    }
    if (w->sys < 0 || w->sys >= SYS)
        return;
    Schema *sc = &w->schema[w->sys];
    for (int j = 7; j < 59 && sc->n < NF; j += 4) {
        if (line[j] == ' ')
            break;
        sc->kind[sc->n] = line[j];
        sc->band[sc->n] = line[j + 1];
        sc->attr[sc->n] = line[j + 2];
        sc->n++;
    }
}
static void epoch(Workspace *w, const u8 *line, size_t n) {
    if (n && line[0] == '>') {
        memset(w->epoch, ' ', MAXE);
        w->seen = 1;
    }
    if (!w->seen)
        return;
    if (n > MAXE)
        n = MAXE;
    for (size_t j = 0; j < n; j++)
        if (line[j] != ' ')
            w->epoch[j] = line[j] == '&' ? ' ' : line[j];
    int nsat = read3(w->epoch + 32);
    if (nsat < 0 || nsat > (MAXE - 41) / 3 || (w->epoch[31] != '0' && w->epoch[31] != '1')) {
        w->seen = 0;
        w->remain = 0;
        w->clock = 0;
        return;
    }
    w->sv = 0;
    w->remain = nsat;
    w->clock = 1;
    w->phase.n = w->rate.n = 0;
    w->phase.mean = w->rate.mean = 0;
}

/* Robust estimates of a common receiver perturbation, shared across
   constellations. Only previously decoded data are used. */
static void update(Avg *a, i64 v, i64 limit) {
    if (!a->n) {
        a->mean = v;
        a->n = 1;
        return;
    }
    a->n++;
    a->mean += rnd(clip(v - a->mean, limit), a->n);
}
static i64 range_mm(i64 t, int f, int scale) {
    i64 den = (i64)f * (1000 / scale);
    return (t / den) * 299792458 + rnd((t % den) * 299792458, den);
}
/* Candidate receiver grids for C/N0, in ticks per dB-Hz. A mismatched
   integer always escapes to an explicitly coded value. */
static const int grids[] = {1,   2,   4,   5,    8,   10,  16,   20,  25,
                            -32, 32,  40,  50,   -64, 64,  100,  125, -128,
                            128, 200, 250, -256, 256, 500, -512, 512, 1000};
static i64 ungrid(i64 t, int g) {
    if (g > 0)
        return rnd(t * 1000, g);
    i64 z = rnd(t * 1000, -g);
    if ((mag(t) * 1000 % (-g)) * 2 == -g && (z % 2))
        z += t < 0 ? 1 : -1;
    return z;
}
static int gridcode(Workspace *w, Stream *s, State *x, Field *u, i64 prior, i64 expect,
                    int kind) {
    int g = grids[w->grid];
    i64 scale = mag(g);
    if (scale == 1000)
        return residual(w, s, &u->number, bound(expect - prior), kind, x);
    i64 base = rnd(expect * scale, 1000), v = 0;
    const i64 esc = 1000000000;
    if (!s->dec) {
        i64 actual = prior + u->number;
        i64 q = rnd(actual * scale, 1000);
        v = (actual < 1000000 && actual >= 0 && ungrid(q, g) == actual) ? q - base : esc;
    }
    if (!residual(w, s, &v, 0, kind, x))
        return 0;
    if (v == esc) {
        if (!residual(w, s, &u->number, bound(expect - prior), 13, x))
            return 0;
        i64 actual = prior + u->number;
        if (actual < 1000000 && actual >= 0) {
            do {
                w->grid++;
                g = grids[w->grid];
            } while (ungrid(rnd(actual * mag(g), 1000), g) != actual);
        }
    } else {
        i64 num = ungrid(v + base, g) - prior;
        if (num <= -LIM || num >= LIM || (!s->dec && u->number != num))
            return 0;
        u->number = num;
    }
    return 1;
}
/* Normalized least-mean-squares across short time and same-satellite
   residuals. Coefficients are never transmitted. Inputs, gradients and
   weights are bounded and evaluated as integers in both directions. */
static int corrected(Workspace *w, Stream *s, State *st, Field *u, int i, int sys, int k, i64 p,
                     int peer[4], int np, int sibling) {
    State *x = st + i;
    Linear *a = &w->weights[sys][i][k == 1 || k == 3];
    int v[INPUTS] = {x->e[0], x->e[1], x->e[2], peer[0], peer[1], peer[2], peer[3], sibling};
    i64 den = 64, dot = 0;
    for (int j = 0; j < INPUTS; j++) {
        dot += (i64)a->wt[j] * v[j];
        den += (i64)v[j] * v[j];
    }
    i64 correction = rnd(dot, 16384);
    if (!residual(w, s, &u->number, bound(p + correction), k, x))
        return 0;
    i64 err = u->number - p;
    int e = (int)(mag(err) > 32767 ? 0 : err);
    if (mag(err) <= 32767) {
        i64 grad = rnd(1024 * 65536LL * clip(err - correction, 65535), den);
        for (int j = 0; j < INPUTS; j++) {
            i64 step = clip(rnd(grad * v[j], 65536), 512);
            a->wt[j] = (int)clip((i64)a->wt[j] + step, 32768);
        }
    }
    x->e[2] = x->e[1];
    x->e[1] = x->e[0];
    x->e[0] = e;
    if (np < 4)
        peer[np] = e;
    return 1;
}
static int model(Workspace *w, Stream *s, Field *fields, int nf, int sys, int sv) {
    Schema *sc = &w->schema[sys];
    State *st = w->state[sys][sv];
    int fl = 0, fd = 0;
    int factor = (sys == 'R' - 'A' && (s->mode & F_CHANNEL)) ? 2 : 1;
    i64 reference = REF * factor;
    State *L = NULL, *D = NULL;
    for (int pass = 0; pass < 4; pass++) {
        int peer[4] = {0}, np = 0;
        int banderr[10] = {0};
        for (int i = 0; i < nf; i++) {
            int kind = sc->kind[i];
            int order = kind == 'L' ? 0 : (kind == 'D' ? 1 : (kind == 'C' ? 2 : 3));
            if (order != pass)
                continue;
            Field *u = fields + i;
            State *x = st + i;
            if (!u->coded || u->reset) {
                memset(x, 0, sizeof(*x));
                if (!u->coded)
                    continue;
                /* reset is one plus the explicit arc order. Preserve the third-
                   order model for absent declarations and orders above three. */
                if ((s->mode & F_ARC) && u->reset <= 3)
                    x->lower_order = (u8)u->reset;
            }
            int f = freq(sys, sc->band[i]) * factor;
            if (factor == 2) {
                int channel = w->channels[sv];
                if (sc->band[i] == '1')
                    f += 1125 * channel;
                if (sc->band[i] == '2')
                    f += 875 * channel;
                if (sc->band[i] == '4')
                    f = 3201990;
                if (sc->band[i] == '6')
                    f = 2496120;
            }
            i64 prior1 = bound(x->d1 + x->d2);
            i64 prior = bound(x->a + prior1);
            /* A channel initialized with m& carries differences of order m
               after warm-up. For m = 0, 1, 2 its integration base is 0, A or
               A + dA. Express predictions in that coordinate, then translate
               the decoded difference back for the shared physical model. */
            i64 base = prior;
            if (x->lower_order == 1)
                base = 0;
            else if (x->lower_order == 2)
                base = x->a;
            else if (x->lower_order == 3)
                base = bound(x->a + x->d1);
            i64 offset = prior - base;
            i64 pred = 0;
            int k = 0;
            /* Some stations write long arcs of explicit zeros instead of blanks.
               Only use already decoded values to predict the next difference.
               A surprise still passes through the usual residual stream. */
            if ((s->mode & F_ZERO) && x->step && !x->a && !prior &&
                (kind == 'C' || kind == 'L' || kind == 'D')) {
                k = 9;
                pred = 0;
            } else if (kind == 'L' && f) {
                if (!fl) {
                    k = 1;
                    if (x->step >= 3 && (s->mode & F_CLOCK))
                        pred = rnd((x->drift + w->phase.mean) * f, reference);
                } else {
                    k = 2;
                    if (x->step == 0)
                        pred = rnd(L->a * f, fl);
                    else if ((s->mode & F_ORDER) && x->step >= 2 && L->step >= 3)
                        pred = rnd(L->d2 * f, fl) - x->d2;
                    else
                        pred = rnd(L->d1 * f, fl) - prior1;
                }
            } else if (kind == 'D' && f) {
                if (fd) {
                    k = 4;
                    if ((s->mode & F_ORDER) || x->step == 0)
                        pred = rnd(D->a * f, fd) - prior;
                    else
                        pred = rnd(D->d1 * f, fd) - prior1;
                } else {
                    k = 3;
                    if (fl && L->step >= 2) {
                        i64 expect = -rnd((L->d1 + L->d2 / 2) * f, (i64)fl * w->dt);
                        pred = expect - prior;
                        if (s->mode & F_CLOCK)
                            pred += rnd(w->rate.mean * f, reference);
                    }
                }
            } else if (kind == 'C' && fl) {
                k = 5;
                pred = x->step == 0 ? range_mm(L->a, fl, factor)
                                    : range_mm(L->d1, fl, factor) - prior1;
            } else if (kind == 'S') {
                k = 6;
                i64 expect = x->a;
                if (x->step == 0)
                    expect = 40000;
                for (int j = i - 1; j >= 0; j--) {
                    if (sc->kind[j] == 'S' && sc->attr[j] == sc->attr[i] && fields[j].coded) {
                        if (sc->attr[i] == 'W') {
                            expect = st[j].a;
                            k = 7;
                        }
                        break;
                    }
                }
                if (s->mode & F_GRID) {
                    if (!gridcode(w, s, x, u, base, expect, k))
                        return 0;
                } else
                    pred = expect - prior;
            }
            pred += offset;
            if ((s->mode & F_ADAPT) && k >= 1 && k <= 5 && x->step >= 3) {
                int band = digit(sc->band[i]) ? sc->band[i] - '0' : 0;
                if (!corrected(w, s, st, u, i, sys, k, bound(pred), peer, np, banderr[band]))
                    return 0;
                if (k != 1 && k != 3)
                    np++;
                else
                    peer[0] = 0;
                banderr[band] = x->e[0];
            } else if (!(kind == 'S' && (s->mode & F_GRID))) {
                if (!residual(w, s, &u->number, bound(pred), x->step == 0 ? 8 : k, x))
                    return 0;
            }
            i64 delta = u->number - offset;
            x->a = bound(base + u->number);
            x->d1 = x->step >= 1 ? bound(prior1 + delta) : 0;
            x->d2 = x->step >= 2 ? bound(x->d2 + delta) : 0;
            if (x->step < 4)
                x->step++;
            int anchor = !(s->mode & F_ZERO) || x->a != 0;
            if (kind == 'L' && f && !fl && anchor) {
                fl = f;
                L = x;
                if ((s->mode & F_CLOCK) && x->step >= 4) {
                    i64 z = rnd(bound(delta) * reference, f);
                    if (mag(z) < 100000000) {
                        if (x->trained)
                            update(&w->phase, z - x->drift, 160);
                        if (!x->trained) {
                            x->drift = z - w->phase.mean;
                            x->trained = 1;
                        } else
                            x->drift += rnd(clip(z - w->phase.mean - x->drift, 600), 5);
                    }
                }
            }
            if (kind == 'D' && f && !fd && anchor) {
                fd = f;
                D = x;
                if ((s->mode & F_CLOCK) && fl && L->step >= 3) {
                    i64 expect = -rnd((L->d1 + L->d2 / 2) * f, (i64)fl * w->dt);
                    i64 z = rnd(clip(x->a - expect, LIM) * reference, f);
                    if (mag(z) < 10000000)
                        update(&w->rate, z, 60);
                }
            }
        }
    }
    return 1;
}
/* Reversible prediction of common observation layouts. A literal
   fallback preserves every divergence from the synthesized flag string. */
static int predict_flags(const Schema *sc, const State *st, u8 *prev, u8 *flags, int all,
                         int rounded) {
    int len = 0;
    for (int i = 0; i < sc->n; i++) {
        int j = sc->strength[i] - 1;
        u8 lli = (st[i].step && sc->kind[i] == 'L') ? '0' : ' ';
        u8 ssi = ' ';
        if ((all || sc->kind[i] == 'L') && sc->kind[i] != 'S' && st[i].step && j >= 0 &&
            st[j].step) {
            i64 v = (st[j].a + (rounded ? 500 : 0)) / 6000;
            ssi = (u8)('0' + (v < 1 ? 1 : v > 9 ? 9 : v));
        }
        flags[2 * i] = lli;
        flags[2 * i + 1] = ssi;
    }
    for (int i = 0; i < 2 * sc->n; i++) {
        u8 ch = flags[i];
        if (ch == prev[i])
            flags[i] = ' ';
        else {
            flags[i] = ch == ' ' ? '&' : ch;
            len = i + 1;
        }
        prev[i] = ch;
    }
    return len;
}
static int print_row(u8 **dst, u8 *end, Field *fields, int n, const u8 *flag, size_t length) {
    if (!length)
        while (n > 0 && !fields[n - 1].coded)
            n--;
    for (int i = 0; i < n; i++) {
        if (i > 0) {
            if (*dst == end)
                return 0;
            *(*dst)++ = ' ';
        }
        if (fields[i].coded) {
            int k = printnum(*dst, (size_t)(end - *dst), fields[i].number);
            if (k < 0)
                return 0;
            *dst += k;
        }
    }
    if (length) {
        if ((size_t)(end - *dst) <= length)
            return 0;
        *(*dst)++ = ' ';
        memcpy(*dst, flag, length);
        *dst += length;
    }
    return 1;
}
/* Compare the actual, placeholder-substituted bytes with the mask
   implied by the previous epoch. Marker 1 uses the predicted delta,
   2 an absent delta, and 3 an explicit delta. */
static void collapse(u8 *base, u8 **pos, const u8 *mask, int n, const u8 *expected, int len,
                     int merge) {
    u8 *end = *pos;
    if (base >= end)
        return;
    const u8 *a = base;
    for (int i = 0; i < n; i++) {
        if (mask[i]) {
            if (a == end || *a != 0)
                return;
            a++;
        }
        if (a == end) {
            for (int j = i + 1; j < n; j++)
                if (mask[j])
                    return;
            if (!mask[i])
                return;
            base[0] = (merge && !len) ? 1 : 2;
            *pos = base + 1;
            return;
        }
        if (*a != ' ')
            return;
        a++;
    }
    if (a >= end)
        return;
    if (end - a == len && !memcmp(a, expected, (size_t)len)) {
        base[0] = 1;
        *pos = base + 1;
    } else {
        base[0] = 3;
        memmove(base + 1, a, (size_t)(end - a));
        *pos = base + 1 + (end - a);
    }
}
static int copybytes(u8 **dst, u8 *end, const u8 *a, const u8 *b) {
    if (b < a || b - a > end - *dst)
        return 0;
    memcpy(*dst, a, (size_t)(b - a));
    *dst += b - a;
    return 1;
}
API int transform(int dec, int mode, Workspace *w, const u8 *in, size_t n, u8 *out, size_t cap,
                  u8 *sym, size_t ns, u8 *tail, size_t nt, size_t *stats) {
    if (mode < 0 || mode > 130 ||
        (!dec &&
         (memchr(in, 0, n) || memchr(in, 1, n) || memchr(in, 2, n) || memchr(in, 3, n))))
        return 1;
    Stream s = {0};
    s.dec = dec;
    if (mode >= 128)
        mode = 127 | F_ZERO | (mode >= 129 ? F_PAD : 0) | (mode == 130 ? F_ARC : 0);
    s.mode = mode;
    s.sym = sym;
    s.tail = tail;
    s.ns = ns;
    s.nt = nt;
    s.range = 0xffffffffu;
    s.deferred = 1;
    if (dec) {
        if (ns < 5 || sym[0] != 0)
            return 9;
        for (; s.i < 5; s.i++)
            s.code = (s.code << 8) | sym[s.i];
    }
    w->dt = 30;
    w->all_ssi = !(mode & F_SHAPE);
    w->header = 1;
    w->sys = -1;
    const u8 *a = in, *end = in + n;
    u8 *dest = out, *limit = out + cap;
    Field fields[NF];
    size_t lines = 0;
    while (a < end) {
        const u8 *lf = memchr(a, '\n', (size_t)(end - a));
        const u8 *p = lf ? lf : end, *b = lf ? lf + 1 : end;
        if (p > a && p[-1] == '\r')
            p--;
        const u8 *last = a;
        if (w->header)
            header(w, a, (size_t)(p - a));
        else if (w->clock)
            w->clock = 0;
        else if (!w->remain || (p > a && a[0] == '>'))
            epoch(w, a, (size_t)(p - a));
        else {
            u8 *id = w->epoch + 41 + 3 * w->sv;
            int sys = id[0] - 'A';
            int sv = digit(id[1]) && digit(id[2]) ? 10 * (id[1] - '0') + (id[2] - '0') : -1;
            /* Recognize padded IDs only in the recovered satellite list.
               The epoch byte stream stays unchanged. */
            if ((mode & F_PAD) && id[1] == ' ' && digit(id[2]))
                sv = id[2] - '0';
            w->sv++;
            w->remain--;
            if (sys >= 0 && sys < SYS && sv >= 0 && sv < SAT && w->schema[sys].n > 0) {
                Schema *sc = &w->schema[sys];
                int nobs = sc->n;
                State *st = w->state[sys][sv];
                u8 mask[NF], flag[2 * NF];
                u8 *row = dest;
                for (int i = 0; i < nobs; i++)
                    mask[i] = (u8)(st[i].step > 0);
                if (dec && (mode & F_FLAGS) && a < p && a[0] >= 1 && a[0] <= 3) {
                    for (int i = 0; i < nobs; i++) {
                        fields[i].reset = 0;
                        fields[i].coded = mask[i];
                    }
                    if (!model(w, &s, fields, nobs, sys, sv))
                        return 2;
                    int len = predict_flags(sc, st, w->lastflag[sys][sv], flag, w->all_ssi,
                                            w->rounded_ssi > 0);
                    if (a[0] != 3 && p - a != 1)
                        return 10;
                    size_t count = a[0] == 1   ? (size_t)len
                                   : a[0] == 2 ? 0
                                               : (size_t)(p - a - 1);
                    if (!print_row(&dest, limit, fields, nobs, a[0] == 3 ? a + 1 : flag, count))
                        return 11;
                    last = p;
                } else {
                    int nf = 0;
                    const u8 *f = a;
                    for (int i = 0; i < w->schema[sys].n; i++) {
                        if (f >= p)
                            break;
                        const u8 *g = f;
                        while (g < p && *g != ' ')
                            g++;
                        Field *z = fields + nf++;
                        z->reset = (g - f >= 3 && digit(f[0]) && f[1] == '&')
                                       ? 1 + f[0] - '0'
                                       : 0;
                        const u8 *v = z->reset ? f + 2 : f;
                        z->a = v;
                        z->b = g;
                        z->coded = dec ? (g - v == 1 && v[0] == 0) : parse(v, g, &z->number);
                        if (g == p)
                            break;
                        f = g + 1;
                    }
                    if (!model(w, &s, fields, nf, sys, sv))
                        return 2;
                    for (int i = 0; i < nf; i++) {
                        Field *u = fields + i;
                        if (!u->coded)
                            continue;
                        if (!copybytes(&dest, limit, last, u->a))
                            return 3;
                        if (dec) {
                            int nprint = printnum(dest, (size_t)(limit - dest), u->number);
                            if (nprint < 0)
                                return 4;
                            dest += nprint;
                        } else {
                            if (dest >= limit)
                                return 5;
                            *dest++ = 0;
                        }
                        last = u->b;
                    }
                    if (mode & F_FLAGS) {
                        /* A nonempty reset contains an explicit prefix and hence
                           cannot be represented by an implicit layout marker. */
                        if ((mode & F_SHAPE) && nf == nobs && fields[nf - 1].b < p) {
                            int explicit_reset = 0;
                            for (int j = 0; j < nf; j++)
                                explicit_reset |= fields[j].reset;
                            const u8 *tail0 = fields[nf - 1].b + 1;
                            if (explicit_reset) {
                                for (int j = 0; j < nf && 2 * j + 1 < p - tail0; j++) {
                                    if (!digit(tail0[2 * j + 1]))
                                        continue;
                                    if (sc->kind[j] != 'L')
                                        w->all_ssi = 1;
                                    int si = sc->strength[j] - 1;
                                    if (si < 0 || !st[si].step)
                                        continue;
                                    i64 power = st[si].a;
                                    int value = tail0[2 * j + 1] - '0';
                                    if (power >= 11500 && power < 54000 &&
                                        power % 6000 >= 5500) {
                                        if (value == power / 6000 + 1)
                                            w->rounded_ssi++;
                                        if (value == power / 6000)
                                            w->rounded_ssi--;
                                        w->rounded_ssi = (int)clip(w->rounded_ssi, 100);
                                    }
                                }
                            }
                        }
                        if (nf < nobs)
                            memset(st + nf, 0, (size_t)(nobs - nf) * sizeof(State));
                        int len = predict_flags(sc, st, w->lastflag[sys][sv], flag, w->all_ssi,
                                                w->rounded_ssi > 0);
                        if (!dec) {
                            if (!copybytes(&dest, limit, last, p))
                                return 6;
                            last = p;
                            collapse(row, &dest, mask, nobs, flag, len, mode & F_SHAPE);
                        }
                    }
                }
                lines++;
            }
        }
        if (!copybytes(&dest, limit, last, b))
            return 6;
        a = b;
    }
    if (!dec && s.bits) {
        if (s.j >= s.nt)
            return 7;
        s.tail[s.j++] = (u8)s.buf;
    }
    if (!dec)
        for (int m = 0; m < 5; m++)
            if (!shift_low(&s))
                return 9;
    if (dec && (s.i != ns || s.j != nt || s.buf != 0))
        return 8;
    memcpy(stats + 4, s.hist, sizeof(s.hist));
    stats[4 + NKIND * 3] = (size_t)(grids[w->grid] + 1000);
    stats[0] = (size_t)(dest - out);
    stats[1] = s.i;
    stats[2] = s.j;
    stats[3] = lines;
    return 0;
}

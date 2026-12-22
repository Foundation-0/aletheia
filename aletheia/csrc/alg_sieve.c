/* alg_sieve.c: deterministic exact algebraic-DNA fingerprinter.
 * C11 + libc, checked __int128 arithmetic and optional wide PRS scratch space. No floating point anywhere.
 *
 * Usage: alg_sieve INPUT.json OUTPUT.json
 *        alg_sieve --self-test
 */
#include <inttypes.h>
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

__extension__ typedef __int128 i128;

#define MAXDEG 12
#define MAXDIM 8
#define MAXTERMS 128
#define MAXOBJ 64
#define NP 12
static int PERM_B = 10000;
static uint64_t SEED = 42;
static int64_t alpha_num = 5, alpha_den = 100;
static const int small[] = {2,3,5,7,11,13,17,19,23,29,31,37,41,43,47,53,59,61,67,71,73,79,83,89,97};
static const int bm_primes[] = {101,103,107,109,113,127};

static const int PRIMES[NP] = {3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41};
static const int FDP[4] = {3, 5, 7, 11};

static void die(const char *m) {
    fprintf(stderr, "fatal: %s\n", m);
    exit(2);
}

/* ---------------------------------------------------------------- checked i128 */
static int g_ovf; /* sticky overflow flag, inspected at the end of each stage */

static i128 mul(i128 a, i128 b) {
    i128 r;
    if (__builtin_mul_overflow(a, b, &r)) { g_ovf = 1; return 0; }
    return r;
}
static i128 add(i128 a, i128 b) {
    i128 r;
    if (__builtin_add_overflow(a, b, &r)) { g_ovf = 1; return 0; }
    return r;
}
static i128 sub(i128 a, i128 b) {
    i128 r;
    if (__builtin_sub_overflow(a, b, &r)) { g_ovf = 1; return 0; }
    return r;
}
static i128 iabs(i128 a) { return a < 0 ? sub(0, a) : a; }
static i128 igcd(i128 a, i128 b) {
    a = iabs(a); b = iabs(b);
    while (b) { i128 t = a % b; a = b; b = t; }
    return a;
}
static i128 ipow(i128 a, int k) {
    i128 r = 1;
    while (k-- > 0) r = mul(r, a);
    return r;
}
static int sgn(i128 a) { return (a > 0) - (a < 0); }
static void need_exact(const char *stage) { if (g_ovf) die(stage); }

static void print_i128(FILE *f, i128 v) {
    char b[48];
    int n = 47, neg = v < 0;
    b[47] = 0;
    do { int d = (int)(v % 10); b[--n] = (char)('0' + (d < 0 ? -d : d)); v /= 10; } while (v);
    if (neg) b[--n] = '-';
    fputs(b + n, f);
}

/* ---------------------------------------------------------------- strict JSON */
enum { J_OBJ, J_ARR, J_STR, J_INT, J_LIT };
typedef struct { int type, first, next; const char *key, *str; int64_t num; } JNode;
#define MAXNODES 65536
static JNode jn[MAXNODES];
static int jcount;
static char *jp;

static void ws(void) { while (*jp == ' ' || *jp == '\t' || *jp == '\n' || *jp == '\r') jp++; }

static unsigned hex4(void) {
    unsigned v = 0;
    for (int i = 0; i < 4; i++) {
        char c = *jp++;
        unsigned d;
        if (c >= '0' && c <= '9') d = (unsigned)(c - '0');
        else if (c >= 'a' && c <= 'f') d = (unsigned)(c - 'a') + 10u;
        else if (c >= 'A' && c <= 'F') d = (unsigned)(c - 'A') + 10u;
        else { die("json: bad unicode escape"); return 0; }
        v = v * 16u + d;
    }
    return v;
}

/* Decoded text is never longer than its escaped form, so decode in place. */
static void validate_utf8(const unsigned char *s) {
    while (*s) {
        unsigned c = *s++;
        if (c < 128) continue;
        if (c < 194 || c > 244) die("json: invalid UTF-8");
        int n = c < 224 ? 1 : c < 240 ? 2 : 3;
        if ((c == 224 && *s < 160) || (c == 237 && *s >= 160) ||
            (c == 240 && *s < 144) || (c == 244 && *s >= 144)) die("json: invalid UTF-8");
        while (n--) if ((*s++ & 192) != 128) die("json: invalid UTF-8");
    }
}

static const char *jstring(void) {
    if (*jp != '"') die("json: expected string");
    char *out = ++jp, *start = out;
    while (*jp != '"') {
        unsigned char c = (unsigned char)*jp;
        if (c < 0x20) die("json: control character or end of input in string");
        if (c != '\\') { *out++ = *jp++; continue; }
        jp++;
        char e = *jp++;
        switch (e) {
        case '"': case '\\': case '/': *out++ = e; break;
        case 'b': *out++ = '\b'; break;
        case 'f': *out++ = '\f'; break;
        case 'n': *out++ = '\n'; break;
        case 'r': *out++ = '\r'; break;
        case 't': *out++ = '\t'; break;
        case 'u': {
            unsigned u = hex4();
            if (u >= 0xD800 && u < 0xDC00) {
                if (jp[0] != '\\' || jp[1] != 'u') die("json: lone surrogate");
                jp += 2;
                unsigned lo = hex4();
                if (lo < 0xDC00 || lo > 0xDFFF) die("json: bad surrogate");
                u = 0x10000u + ((u - 0xD800u) << 10) + (lo - 0xDC00u);
            } else if (u >= 0xDC00 && u <= 0xDFFF) die("json: lone surrogate");
            if (u == 0) die("json: NUL in string");
            if (u < 0x80) *out++ = (char)u;
            else if (u < 0x800) { *out++ = (char)(0xC0 | (u >> 6)); *out++ = (char)(0x80 | (u & 63)); }
            else if (u < 0x10000) {
                *out++ = (char)(0xE0 | (u >> 12)); *out++ = (char)(0x80 | ((u >> 6) & 63));
                *out++ = (char)(0x80 | (u & 63));
            } else {
                *out++ = (char)(0xF0 | (u >> 18)); *out++ = (char)(0x80 | ((u >> 12) & 63));
                *out++ = (char)(0x80 | ((u >> 6) & 63)); *out++ = (char)(0x80 | (u & 63));
            }
            break;
        }
        default: die("json: bad escape");
        }
    }
    jp++;
    *out = 0;
    return start;
}

static int jvalue(int depth) {
    if (depth > 32) die("json: nesting too deep");
    if (jcount >= MAXNODES) die("json: too many nodes");
    int me = jcount++;
    jn[me] = (JNode){J_LIT, -1, -1, NULL, NULL, 0};
    ws();
    if (*jp == '{' || *jp == '[') {
        int obj = *jp == '{', last = -1;
        char close = obj ? '}' : ']';
        jn[me].type = obj ? J_OBJ : J_ARR;
        jp++;
        ws();
        if (*jp == close) { jp++; return me; }
        for (;;) {
            const char *key = NULL;
            ws();
            if (obj) {
                key = jstring();
                for (int c = jn[me].first; c >= 0; c = jn[c].next)
                    if (!strcmp(jn[c].key, key)) die("json: duplicate key");
                ws();
                if (*jp++ != ':') die("json: expected colon");
            }
            int c = jvalue(depth + 1);
            jn[c].key = key;
            if (last < 0) jn[me].first = c; else jn[last].next = c;
            last = c;
            ws();
            if (*jp == ',') { jp++; continue; }
            if (*jp == close) { jp++; return me; }
            die("json: expected comma or close");
        }
    }
    if (*jp == '"') { jn[me].type = J_STR; jn[me].str = jstring(); return me; }
    if (*jp == '-' || (*jp >= '0' && *jp <= '9')) {
        int neg = *jp == '-';
        if (neg) jp++;
        if (*jp < '0' || *jp > '9') die("json: bad number");
        if (*jp == '0' && jp[1] >= '0' && jp[1] <= '9') die("json: leading zero");
        int64_t v = 0;
        while (*jp >= '0' && *jp <= '9') {
            int d = *jp++ - '0';
            if (__builtin_mul_overflow(v, (int64_t)10, &v) ||
                __builtin_sub_overflow(v, (int64_t)d, &v)) die("json: integer out of range");
        }
        if (*jp == '.' || *jp == 'e' || *jp == 'E') die("json: floating point rejected");
        if (!neg) { if (v == INT64_MIN) die("json: integer out of range"); v = -v; }
        jn[me].type = J_INT; jn[me].num = v;
        return me;
    }
    static const char *const lits[3] = {"true", "false", "null"};
    for (int i = 0; i < 3; i++) {
        size_t l = strlen(lits[i]);
        if (!strncmp(jp, lits[i], l)) { jp += l; return me; }
    }
    die("json: unexpected token");
    return -1;
}

static int jget(int o, const char *k, int type) {
    for (int c = jn[o].first; c >= 0; c = jn[c].next)
        if (!strcmp(jn[c].key, k)) {
            if (jn[c].type != type) die("json: field has wrong type");
            return c;
        }
    die("json: missing field");
    return -1;
}
static int jints(int a, int64_t *out, int cap) {
    int n = 0;
    for (int c = jn[a].first; c >= 0; c = jn[c].next) {
        if (jn[c].type != J_INT) die("json: expected integer array");
        if (n >= cap) die("json: array too long");
        out[n++] = jn[c].num;
    }
    return n;
}

/* ---------------------------------------------------------------- Z[x] */
typedef struct { int d; i128 c[MAXDEG + 1]; } ZP; /* d = -1 is the zero polynomial */

static void ztrim(ZP *a) { while (a->d >= 0 && a->c[a->d] == 0) a->d--; }
static ZP zprim(ZP a) { /* divides by POSITIVE content: signs are preserved */
    i128 g = 0;
    ztrim(&a);
    for (int i = 0; i <= a.d; i++) g = igcd(g, a.c[i]);
    if (g > 1) for (int i = 0; i <= a.d; i++) a.c[i] /= g;
    return a;
}
static ZP zneg(ZP a) { for (int i = 0; i <= a.d; i++) a.c[i] = sub(0, a.c[i]); return a; }
static ZP zder(const ZP *a) {
    ZP r = {.d = a->d - 1};
    if (a->d < 0) r.d = -1;
    for (int i = 1; i <= a->d; i++) r.c[i - 1] = mul(a->c[i], i);
    ztrim(&r);
    return r;
}
/* Primitive pseudo-remainder: a positive rational multiple of a mod b. */
static ZP zprem128(ZP a, const ZP *b) {
    if (b->d < 0) die("division by zero polynomial");
    i128 lb = b->c[b->d];
    ztrim(&a);
    while (a.d >= b->d) {
        i128 la = a.c[a.d], g = igcd(la, lb), m = iabs(lb) / g;
        i128 q = (lb < 0 ? sub(0, la) : la) / g;
        int s = a.d - b->d;
        for (int i = 0; i <= a.d; i++) a.c[i] = mul(a.c[i], m);
        for (int i = 0; i < b->d; i++) a.c[i + s] = sub(a.c[i + s], mul(q, b->c[i]));
        a.c[a.d--] = 0;
        a = zprim(a);
    }
    return zprim(a);
}
/* Two elimination steps add at most 256 magnitude bits to a signed
 * 128-bit input. Keep just this scratch arithmetic in base 2^32, then
 * return to checked int128 once positive content has been removed. */
enum { LIMBS = 13 };
typedef struct { uint32_t d[LIMBS]; int neg; } Wide;
static Wide wide(i128 v) {
    Wide w = {.neg = v < 0};
    for (int i = 0; i < 4; i++) {
        int64_t t = (int64_t)(v % ((i128)1 << 32));
        w.d[i] = (uint32_t)(t < 0 ? -t : t);
        v /= (i128)1 << 32;
    }
    return w;
}
static int magnitude_cmp(Wide a, Wide b) {
    for (int i = LIMBS-1; i >= 0; i--)
        if (a.d[i] != b.d[i]) return a.d[i] > b.d[i] ? 1 : -1;
    return 0;
}
static Wide wide_sum(Wide a, Wide b) {
    int diff = a.neg != b.neg;
    if (diff && magnitude_cmp(a,b) < 0) { Wide t = a; a = b; b = t; }
    uint64_t carry = diff;
    for (int i = 0; i < LIMBS; i++) {
        carry += a.d[i];
        carry += diff ? ~b.d[i] : b.d[i];
        a.d[i] = (uint32_t)carry;
        carry >>= 32;
    }
    return a;
}
static Wide wide_product(Wide a, Wide b) {
    Wide r = {.neg = a.neg != b.neg};
    for (int i = 0; i < LIMBS; i++) {
        uint64_t carry = 0;
        for (int j = 0; i+j < LIMBS; j++) {
            carry += (uint64_t)a.d[i]*b.d[j] + r.d[i+j];
            r.d[i+j] = (uint32_t)carry;
            carry >>= 32;
        }
    }
    return r;
}
/* Long division on magnitudes. */
static Wide wide_divmod(Wide a, Wide b, Wide *rem) {
    Wide q = {.neg = a.neg}, r = {0};
    b.neg = 0;
    for (int k = LIMBS*32-1; k >= 0; k--) {
        unsigned bit = (a.d[k/32] >> (k%32)) & 1u;
        for (int j = 0; j < LIMBS; j++) {
            unsigned next = r.d[j] >> 31;
            r.d[j] = (r.d[j] << 1) | bit;
            bit = next;
        }
        if (magnitude_cmp(r,b) >= 0) {
            b.neg = 1;
            r = wide_sum(r,b);
            q.d[k/32] |= 1u << (k%32);
        }
    }
    *rem = r;
    return q;
}
static ZP zprem(ZP a, const ZP *b) {
    need_exact("overflow before polynomial remainder");
    ZP result = zprem128(a,b);
    if (!g_ovf || a.d < b->d || a.d - b->d > 1) return result;
    Wide c[MAXDEG+1], lead = wide(b->c[b->d]), zero = {0};
    int positive = !lead.neg;
    lead.neg = 0;
    for (int i = 0; i <= a.d; i++) c[i] = wide(a.c[i]);
    for (int d = a.d; d >= b->d; d--) {
        Wide q = c[d];
        q.neg ^= positive;
        for (int i = 0; i < d; i++) c[i] = wide_product(c[i],lead);
        for (int i = 0; i < b->d; i++) {
            int j = d-b->d+i;
            c[j] = wide_sum(c[j],wide_product(q,wide(b->c[i])));
        }
    }
    Wide content = zero;
    for (int i = 0; i < b->d; i++) {
        Wide v = c[i];
        while (magnitude_cmp(v,zero)) {
            Wide t;
            wide_divmod(content,v,&t);
            content = v;
            v = t;
        }
    }
    g_ovf = 0;
    result = (ZP){.d = b->d-1};
    if (magnitude_cmp(content,zero)) for (int i = 0; i < b->d; i++) {
        Wide rem, v = wide_divmod(c[i],content,&rem);
        if (magnitude_cmp(rem,zero)) die("inexact content division");
        i128 x = 0;
        for (int j = LIMBS-1; j >= 0; j--) x = add(mul(x,(i128)1 << 32),v.d[j]);
        need_exact("primitive remainder exceeds int128");
        result.c[i] = v.neg ? -x : x;
    }
    ztrim(&result);
    return result;
}
static ZP zgcd(ZP a, ZP b) {
    a = zprim(a); b = zprim(b);
    while (b.d >= 0) { ZP r = zprem(a, &b); a = b; b = r; }
    if (a.d >= 0 && a.c[a.d] < 0) a = zneg(a);
    return a;
}
static ZP zdivexact(ZP a, const ZP *b) {
    ZP q = {.d = a.d - b->d};
    if (b->d < 0 || q.d < 0) die("bad exact division");
    for (int s = q.d; s >= 0; s--) {
        i128 t = a.c[s + b->d];
        if (t % b->c[b->d]) die("inexact polynomial division");
        t /= b->c[b->d];
        q.c[s] = t;
        for (int i = 0; i <= b->d; i++) a.c[s + i] = sub(a.c[s + i], mul(t, b->c[i]));
    }
    for (int i = 0; i <= a.d; i++) if (a.c[i]) die("nonzero remainder in exact division");
    return q;
}

static int variations(const int *s, int n) {
    int v = 0, last = 0;
    for (int i = 0; i < n; i++) if (s[i]) { if (last && s[i] != last) v++; last = s[i]; }
    return v;
}
/* Distinct real roots, and those in (-inf, 0), of a square-free polynomial. */
static void sturm(const ZP *f, int *all, int *neg) {
    ZP s[MAXDEG + 2];
    int n = 0, a[MAXDEG + 2], z[MAXDEG + 2], b[MAXDEG + 2];
    *all = *neg = 0;
    if (f->d < 1) return;
    s[n++] = zprim(*f);
    s[n++] = zprim(zder(f));
    while (s[n - 1].d > 0) {
        ZP r = zneg(zprem(s[n - 2], &s[n - 1]));
        need_exact("int128 overflow in Sturm chain (input coefficients too large)");
        if (r.d < 0) die("sturm input not square-free");
        s[n++] = r;
    }
    for (int i = 0; i < n; i++) {
        b[i] = sgn(s[i].c[s[i].d]);
        a[i] = s[i].d % 2 ? -b[i] : b[i];
        z[i] = sgn(s[i].c[0]);
    }
    *all = variations(a, n) - variations(b, n);
    *neg = variations(a, n) - variations(z, n) - (z[0] == 0);
}

/* ---------------------------------------------------------------- matrices */
typedef struct { int n; i128 a[MAXDIM][MAXDIM]; } Mat;
static Mat matmul(const Mat *x, const Mat *y) {
    Mat r = {.n = x->n};
    for (int i = 0; i < x->n; i++) for (int j = 0; j < x->n; j++)
        for (int k = 0; k < x->n; k++) r.a[i][j] = add(r.a[i][j], mul(x->a[i][k], y->a[k][j]));
    return r;
}
static i128 trace(const Mat *m) {
    i128 t = 0;
    for (int i = 0; i < m->n; i++) t = add(t, m->a[i][i]);
    return t;
}
static ZP charpoly(const Mat *m) { /* Faddeev-LeVerrier, det(xI - M) */
    int n = m->n;
    ZP p = {.d = n};
    Mat b = {.n = n};
    p.c[n] = 1;
    for (int i = 0; i < n; i++) b.a[i][i] = 1;
    for (int k = 1; k <= n; k++) {
        Mat mb = matmul(m, &b);
        i128 t = trace(&mb);
        if (t % k) die("Faddeev-LeVerrier division not exact");
        p.c[n - k] = sub(0, t / k);
        b = mb;
        for (int i = 0; i < n; i++) b.a[i][i] = add(b.a[i][i], p.c[n - k]);
    }
    for (int i = 0; i < n; i++) for (int j = 0; j < n; j++)
        if (b.a[i][j]) die("Faddeev-LeVerrier terminal matrix nonzero");
    need_exact("overflow in characteristic polynomial");
    return p;
}
static int cayley_hamilton(const Mat *m, const ZP *p) {
    Mat r = {.n = m->n};
    for (int k = p->d; k >= 0; k--) {
        r = matmul(&r, m);
        for (int i = 0; i < m->n; i++) r.a[i][i] = add(r.a[i][i], p->c[k]);
    }
    for (int i = 0; i < m->n; i++) for (int j = 0; j < m->n; j++) if (r.a[i][j]) return 0;
    return !g_ovf;
}
/* 3x3, N = 3M - tr(M)I, r^2 = tr(N^2)/6, D = det N: value 4r^6 - D^2 = disc/27. */
static i128 cusp3(const ZP *p) {
    i128 e1 = sub(0,p->c[2]), e2 = p->c[1], e3 = sub(0,p->c[0]);
    i128 r2 = sub(mul(e1, e1), mul(3, e2));
    /* det(3M - e1 I) = 27 e3 - 9 e1 e2 + 2 e1^3 */
    i128 D = add(sub(mul(27, e3), mul(9, mul(e1, e2))), mul(2, ipow(e1, 3)));
    return sub(mul(4, ipow(r2, 3)), mul(D, D));
}

/* ---------------------------------------------------------------- F_p[x] */
typedef struct { int d; int c[2 * MAXDEG + 1]; } FP;

static int pinv(int a, int p) {
    int r = 1, e = p - 2;
    for (a %= p; e; e >>= 1, a = a * a % p) if (e & 1) r = r * a % p;
    return r;
}
static void ftrim(FP *a) { while (a->d >= 0 && a->c[a->d] == 0) a->d--; }
static void fmonic(FP *a, int p) {
    ftrim(a);
    if (a->d < 0) return;
    int v = pinv(a->c[a->d], p);
    for (int i = 0; i <= a->d; i++) a->c[i] = a->c[i] * v % p;
}
static FP fdivmod(FP a, const FP *b, int p, FP *quo) {
    if (b->d < 0) die("division by zero in F_p[x]");
    FP q = {.d = a.d >= b->d ? a.d - b->d : -1};
    int v = pinv(b->c[b->d], p);
    for (int s = a.d - b->d; s >= 0; s--) {
        int t = a.c[s + b->d] * v % p;
        q.c[s] = t;
        for (int i = 0; i <= b->d; i++) a.c[s + i] = (a.c[s + i] + (p - t) * b->c[i]) % p;
    }
    ftrim(&a);
    if (quo) *quo = q;
    return a;
}
static FP fgcd(FP a, FP b, int p) {
    ftrim(&a); ftrim(&b);
    while (b.d >= 0) { FP r = fdivmod(a, &b, p, NULL); a = b; b = r; }
    fmonic(&a, p);
    return a;
}
static FP fmul(const FP *a, const FP *b, int p) {
    FP r = {.d = (a->d < 0 || b->d < 0) ? -1 : a->d + b->d};
    for (int i = 0; i <= a->d; i++) for (int j = 0; j <= b->d; j++)
        r.c[i + j] = (r.c[i + j] + a->c[i] * b->c[j]) % p;
    return r;
}
static FP fder(const FP *a, int p) {
    FP r = {.d = a->d - 1};
    if (a->d < 0) r.d = -1;
    for (int i = 1; i <= a->d; i++) r.c[i - 1] = a->c[i] * (i % p) % p;
    ftrim(&r);
    return r;
}
/* Product of the distinct irreducible factors. Equals f/gcd(f,f') unless some
 * multiplicity is divisible by p; that part is a p-th power and is recursed on. */
static FP fradical(FP f, int p) {
    fmonic(&f, p);
    if (f.d < 1) return f;
    FP fd = fder(&f, p), g = fgcd(f, fd, p), w, q;
    fdivmod(f, &g, p, &w);
    for (;;) {
        FP h = fgcd(g, w, p);
        if (h.d < 1) break;
        fdivmod(g, &h, p, &q);
        g = q;
    }
    if (g.d > 0) {
        FP r = {.d = g.d / p};
        for (int i = 0; i <= g.d; i++) {
            if (i % p) { if (g.c[i]) die("radical: not a p-th power"); }
            else r.c[i / p] = g.c[i];
        }
        r = fradical(r, p);
        w = fmul(&w, &r, p);
    }
    return w;
}
/* Distinct-degree factorization of a monic square-free g. cnt[d] = #factors. */
static void ddf(FP g, int p, int cnt[MAXDEG + 1]) {
    FP x = {.d = 1, .c = {0, 1}}, h = x, q;
    int total = g.d, seen = 0;
    memset(cnt, 0, sizeof(int) * (MAXDEG + 1));
    for (int d = 1; g.d > 0; d++) {
        if (d > total) die("DDF did not terminate");
        FP base = fdivmod(h, &g, p, NULL), r = {.d = 0, .c = {1}};
        for (int e = p; e; e >>= 1) { /* h <- h^p mod g */
            FP t;
            if (e & 1) { t = fmul(&r, &base, p); r = fdivmod(t, &g, p, NULL); }
            t = fmul(&base, &base, p);
            base = fdivmod(t, &g, p, NULL);
        }
        h = r;
        FP hx = h; /* x^(p^d) - x */
        if (hx.d < 1) for (int i = hx.d + 1; i <= 1; i++) hx.c[i] = 0;
        if (hx.d < 1) hx.d = 1;
        hx.c[1] = (hx.c[1] + p - 1) % p;
        ftrim(&hx);
        FP u = fgcd(g, hx, p);
        if (u.d > 0) {
            if (u.d % d) die("DDF degree not divisible");
            cnt[d] = u.d / d;
            seen += u.d;
            fdivmod(g, &u, p, &q);
            g = q;
        }
    }
    if (seen != total) die("DDF degree sum mismatch");
}

/* Lossless cycle-type code: 4 bits per factor degree 1..12, status in bits 60+. */
enum { ST_NA = 0, ST_UNRAM = 1, ST_RAM = 2, ST_DROP = 3 };
#define NA UINT64_MAX
static int code_status(uint64_t c) { return (int)(c >> 60); }
static int code_cnt(uint64_t c, int d) { return (int)((c >> (4 * (d - 1))) & 15u); }

static uint64_t cycle_code(const ZP *f, int p) {
    FP a = {.d = f->d};
    int cnt[MAXDEG + 1];
    for (int i = 0; i <= f->d; i++) a.c[i] = (int)(((f->c[i] % p) + p) % p);
    if (a.c[a.d] == 0) return (uint64_t)ST_DROP << 60;
    fmonic(&a, p);
    FP ad = fder(&a, p), g = fgcd(a, ad, p);
    int ram = g.d > 0;
    ddf(ram ? fradical(a, p) : a, p, cnt);
    uint64_t c = (uint64_t)(ram ? ST_RAM : ST_UNRAM) << 60;
    for (int d = 1; d <= MAXDEG; d++) c |= (uint64_t)cnt[d] << (4 * (d - 1));
    return c;
}

/* ---------------------------------------------------------------- sequences */
static int vanish_order(const int64_t *t, int n, int p) { /* p = 0 means over Z */
    i128 a[MAXTERMS];
    for (int i = 0; i < n; i++) a[i] = t[i];
    for (int k = 0; k < (p ? n : 9) && k < n; k++) {
        int zero = 1;
        for (int i = 0; i < n - k; i++) if (p ? a[i] % p != 0 : a[i] != 0) zero = 0;
        if (zero) return k;
        for (int i = 0; i + 1 < n - k; i++) a[i] = p ? (a[i + 1] - a[i]) % p : sub(a[i + 1], a[i]);
    }
    return -1;
}
static int berlekamp_massey(const int64_t *t, int n, int p) {
    int s[MAXTERMS], C[MAXTERMS + 1] = {1}, B[MAXTERMS + 1] = {1}, L = 0, m = 1, b = 1;
    for (int i = 0; i < n; i++) s[i] = (int)(((t[i] % p) + p) % p);
    for (int i = 0; i < n; i++) {
        int d = s[i];
        for (int j = 1; j <= L; j++) d = (d + C[j] * s[i - j]) % p;
        if (!d) { m++; continue; }
        int T[MAXTERMS + 1], k = d * pinv(b, p) % p;
        memcpy(T, C, sizeof T);
        for (int j = 0; j + m <= n; j++) C[j + m] = (C[j + m] + (p - k) * B[j]) % p;
        if (2 * L <= i) { L = i + 1 - L; memcpy(B, T, sizeof B); b = d; m = 1; }
        else m++;
    }
    return L;
}

/* ---------------------------------------------------------------- objects */
enum { K_POLY, K_MAT, K_SEQ };
static const char *const KNAME[3] = {"poly", "sym_matrix", "sequence"};
enum { S_DEG, S_CUSP, S_REAL, S_ALLREAL, S_FROB0, S_AGG = S_FROB0 + NP,
       S_FDZ, S_FDP0, S_BM0 = S_FDP0 + 4, S_DISC = S_BM0 + 6, S_RAM, S_RATIO, S_DIFF, S_PERIOD = S_DIFF + 4, NSLOT = S_PERIOD + 4 };

typedef struct {
    const char *id, *who;
    int64_t century;
    int kind, nterm;
    int64_t term[MAXTERMS];
    Mat m;
    ZP f, sf;
    int rep1, rep2;            /* deg gcd(f,f'), deg of the same applied again */
    int real, neg, allreal, psd, cusp;
    uint64_t frob[NP], sig;
    int nsplit, nirred, npart, nram, ndrop;
    int fdz, fdp[4], bm[6], diff[4], period[4];
    int overflow, square, splits, ratio;
    i128 disc, num, den;
    unsigned ram;
    uint64_t slot[NSLOT];
} Obj;

static uint64_t mix(uint64_t z) {
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ULL;
    z = (z ^ (z >> 27)) * 0x94D049BB133111EBULL;
    return z ^ (z >> 31);
}

static i128 kth_root(i128 v, int k);

static i128 discriminant(const ZP *f) {
    i128 a = f->c[f->d], b = f->c[f->d-1];
    if (f->d == 1) return 1;
    i128 c = f->c[f->d-2];
    if (f->d == 2) return sub(mul(b,b), mul(4,mul(a,c)));
    i128 d = f->c[f->d-3];
    if (f->d == 3) {
        i128 t = sub(ipow(mul(b,c),2), mul(27,ipow(mul(a,d),2)));
        t = add(t,mul(18,mul(mul(a,d),mul(b,c))));
        return sub(t,mul(4,add(mul(a,ipow(c,3)),mul(d,ipow(b,3)))));
    }
    /* Binary quartic invariants, 27 Delta = 4 I^3 - J^2. */
    i128 e = f->c[0], ae = mul(a,e), bd = mul(b,d);
    i128 I = add(sub(mul(12,ae),mul(3,bd)),mul(c,c));
    i128 J = mul(c,sub(add(mul(72,ae),mul(9,bd)),mul(2,mul(c,c))));
    J = sub(J,mul(27,add(mul(a,mul(d,d)),mul(e,mul(b,b)))));
    return sub(mul(4,ipow(I,3)),mul(J,J))/27;
}

/* For a primitive squarefree gcd, lift simple roots modulo a good prime.
 * Each rational root times the leading coefficient is an integer within
 * the Cauchy bound. Certify each candidate by exact division over Q. */
static int splits_linear(ZP g) {
    if (g.d <= 1) return 1;
    i128 lead = g.c[g.d], bound = 0;
    for (int j = 0; j < g.d; j++)
        if (iabs(g.c[j]) > bound) bound = iabs(g.c[j]);
    bound = mul(2,add(bound,lead));
    for (int i = 0; i < 25; i++) {
        int p = small[i];
        uint64_t code = cycle_code(&g,p);
        if (code_status(code) != ST_UNRAM) continue;
        if (code_cnt(code,1) != g.d) return 0;
        for (int t = 0; t < p; t++) {
            int v = 0, deriv = 0;
            for (int j = g.d; j >= 0; j--) {
                deriv = (deriv*t + v)%p;
                v = (v*t + (int)(g.c[j]%p) + p)%p;
            }
            if (v) continue;
            i128 x = t, mod = p;
            while (mod <= bound && !g_ovf) {
                i128 next = mul(mod,p), y = 0;
                if (g_ovf) return -1;
                for (int j = g.d; j >= 0; j--) y = add(mul(y,x),g.c[j])%next;
                int digit = (p - (int)(y/mod)%p)*pinv(deriv,p)%p;
                x += digit*mod;
                mod = next;
            }
            if (g_ovf) return -1;
            i128 n = mul(x,lead)%mod;
            if (g_ovf) return -1;
            if (n > mod/2) n -= mod;
            ZP linear = {.d=1, .c={-n,lead}};
            ZP rem = zprem(g,&linear);
            if (g_ovf) return -1;
            if (rem.d >= 0) return 0;
        }
        return 1;
    }
    return -1;
}

static void spectral_profile(Obj *o, ZP gcd, ZP second) {
    if (o->f.d <= 4 && !o->rep1) {
        o->disc = discriminant(&o->f);
        o->overflow = g_ovf;
        g_ovf = 0;
        if (!o->overflow) {
            o->square = o->disc > 0 && kth_root(o->disc,2);
            o->slot[S_DISC] = o->square;
        }
    }
    for (int i = 0; i < 25; i++) {
        int p = small[i];
        FP a = {.d=o->f.d};
        for (int j = 0; j <= a.d; j++) a.c[j] = (int)((o->f.c[j]%p+p)%p);
        if (!a.c[a.d] || fgcd(a,fder(&a,p),p).d > 0) o->ram |= 1u << i;
    }
    if (!o->rep1) o->slot[S_RAM] = o->ram;
    else {
        o->splits = splits_linear(zdivexact(gcd,&second));
        if (g_ovf) o->splits = -1;
        g_ovf = 0;
    }
    if (o->f.d == 3 && gcd.d == 1) {
        ZP simple = zdivexact(o->sf,&gcd);
        o->ratio = 1;
        o->num = mul(simple.c[0],gcd.c[1]);
        o->den = mul(simple.c[1],gcd.c[0]);
        if (o->den < 0) { o->num = sub(0,o->num); o->den = sub(0,o->den); }
        i128 k = igcd(o->num,o->den);
        need_exact("overflow in root ratio");
        o->num /= k; o->den /= k;
    }
}

static int period(const Obj *o, int p) {
    for (int t = 1; t <= o->nterm/2; t++) {
        int i = t;
        while (i < o->nterm && ((i128)o->term[i]-o->term[i-t])%p == 0) i++;
        if (i == o->nterm) return t;
    }
    return -1;
}

static void fingerprint(Obj *o) {
    g_ovf = 0;
    for (int s = 0; s < NSLOT; s++) o->slot[s] = NA;
    if (o->kind == K_SEQ) {
        o->fdz = vanish_order(o->term, o->nterm, 0);
        o->slot[S_FDZ] = (uint64_t)(o->fdz + 1);
        for (int i = 0; i < 4; i++) {
            o->fdp[i] = vanish_order(o->term, o->nterm, FDP[i]);
            o->slot[S_FDP0 + i] = (uint64_t)(o->fdp[i] + 1);
        }
        for (int i = 0; i < 4; i++) {
            int k = vanish_order(o->term,o->nterm,small[i]);
            o->diff[i] = k == 0 ? 1 : k;
            o->period[i] = period(o,small[i]);
            if (o->diff[i] > 0) o->slot[S_DIFF+i] = o->diff[i];
            if (o->period[i] > 0) o->slot[S_PERIOD+i] = o->period[i];
        }
        for (int i = 0; i < 6; i++) {
            o->bm[i] = berlekamp_massey(o->term, o->nterm, bm_primes[i]);
            /* 2L >= n: no spare term confirms the recurrence, so tag it */
            o->slot[S_BM0 + i] = (uint64_t)o->bm[i] | (2 * o->bm[i] >= o->nterm ? 512u : 0u);
        }
        need_exact("overflow in finite differences");
        return;
    }
    if (o->kind == K_MAT) {
        o->f = charpoly(&o->m);
        if (!cayley_hamilton(&o->m, &o->f)) die("Cayley-Hamilton check failed");
    }
    ZP f = zprim(o->f), g1 = zgcd(f, zder(&f)), g2 = zgcd(g1, zder(&g1));
    need_exact("int128 overflow in polynomial gcd (input coefficients too large)");
    o->rep1 = g1.d;
    o->rep2 = g1.d > 0 ? g2.d : 0;
    o->sf = zdivexact(f, &g1);
    sturm(&o->sf, &o->real, &o->neg);
    /* f is real-rooted iff its square-free part is */
    o->allreal = o->real == o->sf.d;
    if (o->allreal && g1.d > 0) { /* cross-check on the repeated part */
        ZP gs = zdivexact(g1, &g2);
        int r, n;
        sturm(&gs, &r, &n);
        if (r != gs.d) die("real-rootedness cross-check failed");
    }
    if (o->kind == K_MAT) {
        if (!o->allreal) die("symmetric matrix with non-real spectrum");
        o->psd = o->neg == 0;
        if (o->f.d == 3) {
            need_exact("overflow in Sturm stage");
            i128 v = cusp3(&o->f);
            if (g_ovf) { g_ovf = 0; v = o->rep1 ? 0 : 1; }
            if (v < 0) die("negative cusp discriminant for symmetric matrix");
            o->cusp = v == 0;
            if (o->cusp != (o->rep1 > 0)) die("cusp discriminant disagrees with gcd");
        }
    }
    need_exact("overflow in Sturm or gcd stage");
    spectral_profile(o,g1,g2);
    o->sig = 0x9E3779B97F4A7C15ULL;
    for (int i = 0; i < NP; i++) {
        uint64_t c = cycle_code(&o->f, PRIMES[i]);
        o->frob[i] = c;
        o->sig = mix(o->sig ^ c);
        o->slot[S_FROB0 + i] = c;
        if (code_status(c) == ST_DROP) o->ndrop++;
        else if (code_status(c) == ST_RAM) o->nram++;
        else if (code_cnt(c, 1) == o->f.d) o->nsplit++;
        else if (code_cnt(c, o->f.d) == 1) o->nirred++;
        else o->npart++;
    }
    o->slot[S_DEG] = (uint64_t)o->f.d;
    o->slot[S_CUSP] = (uint64_t)(o->rep1 * 16 + o->rep2);
    o->slot[S_REAL] = (uint64_t)o->real;
    o->slot[S_ALLREAL] = (uint64_t)o->allreal;
    o->slot[S_AGG] = (uint64_t)(o->nsplit | o->nirred << 4 | o->npart << 8 | o->nram << 12 | o->ndrop << 16);
}

/* Integer weights, fixed in advance of any scoring run. */
static int slot_score(int s, uint64_t a, uint64_t b) {
    if (a == NA || b == NA) return 0;
    if (s == S_RAM) {
        int count = __builtin_popcountll(a | b);
        return count ? 24 * __builtin_popcountll(a & b) / count : 0;
    }
    if (a != b) return 0;
    if (s == S_DISC || s >= S_DIFF) return 8;
    if (s == S_DEG) return 8;
    if (s == S_CUSP) return a ? 16 : 4;
    if (s == S_REAL || s == S_ALLREAL) return 4;
    if (s >= S_FROB0 && s < S_FROB0 + NP)
        return code_status(a) == ST_UNRAM ? 10 : code_status(a) == ST_RAM ? 4 : 0;
    if (s == S_AGG) return 8;
    if (s == S_FDZ) return a ? 16 : 2;
    if (s >= S_FDP0 && s < S_FDP0 + 4) return a ? 8 : 2;
    return (a & 512u) ? 2 : 4;
}

/* Rational affine equivalence f_b(x) ~ f_a(u x + v), u != 0, via centered integer
 * invariants e_k scaling as lambda^k. 1 yes, 0 no, -1 undetermined (overflow). */
static int centered(const ZP *f, i128 e[MAXDEG + 1]) {
    int n = f->d;
    i128 a = f->c[n], b = f->c[n - 1], h[MAXDEG + 1];
    h[n] = 1;
    for (int k = 0; k < n; k++) h[k] = mul(mul(f->c[k], ipow(a, n - 1 - k)), ipow(n, n - k));
    for (int i = 0; i < n; i++) for (int k = n - 1; k >= i; k--) h[k] = sub(h[k], mul(b, h[k + 1]));
    for (int k = 0; k <= n; k++) e[k] = h[n - k];
    return !g_ovf;
}
static i128 kth_root(i128 v, int k) { /* exact root of v > 0, or 0 */
    i128 lo = 1, hi = v;
    while (lo <= hi) {
        i128 mid = lo + (hi - lo) / 2, r = 1;
        int big = 0;
        for (int i = 0; i < k && !big; i++) if (__builtin_mul_overflow(r, mid, &r) || r > v) big = 1;
        if (!big && r == v) return mid;
        if (big) hi = mid - 1; else lo = mid + 1;
    }
    return 0;
}
static int affine_equiv(const ZP *fa, const ZP *fb) {
    i128 x[MAXDEG + 1], y[MAXDEG + 1];
    int n = fa->d, res = 0, k = 2;
    if (n != fb->d) return 0;
    if (n < 1) return -1;
    g_ovf = 0;
    if (!centered(fa, x) || !centered(fb, y)) { g_ovf = 0; return -1; }
    if (x[1] || y[1]) die("centering failed");
    for (int i = 2; i <= n; i++) if (!x[i] != !y[i]) return 0;
    while (k <= n && !x[k]) k++;
    if (k > n) return 1;
    i128 g = igcd(x[k], y[k]);
    if (g_ovf || !g) { g_ovf = 0; return -1; }
    i128 num = kth_root(iabs(y[k]) / g, k), den = kth_root(iabs(x[k]) / g, k);
    if (!num || !den) return 0;
    for (int s = 0; s < 2 && !res; s++, num = -num) {
        int ok = 1;
        for (int i = 2; i <= n; i++)
            if (mul(y[i], ipow(den, i)) != mul(x[i], ipow(num, i))) ok = 0;
        if (g_ovf) { g_ovf = 0; return -1; }
        res = ok;
    }
    return res;
}

/* ---------------------------------------------------------------- permutation null */
static uint64_t rng;
static uint64_t splitmix64(void) { rng += 0x9E3779B97F4A7C15ULL; return mix(rng); }
static uint64_t state[4];
static void seed_rng(void) {
    rng = SEED;
    for (int i = 0; i < 4; i++) state[i] = splitmix64();
}
static uint64_t rotl(uint64_t x, int k) { return (x << k) | (x >> (64-k)); }
static uint64_t xoshiro(void) {
    uint64_t result = rotl(state[1]*5,7)*9, t = state[1] << 17;
    state[2] ^= state[0]; state[3] ^= state[1];
    state[1] ^= state[2]; state[0] ^= state[3];
    state[2] ^= t; state[3] = rotl(state[3],45);
    return result;
}
static int below(int n) { /* unbiased */
    uint64_t un = (uint64_t)n, lim = UINT64_MAX - UINT64_MAX % un, v;
    do v = xoshiro(); while (v >= lim);
    return (int)(v % un);
}

static Obj H[MAXOBJ], M[MAXOBJ];
static int nh, nm;
static int SS[NSLOT][MAXOBJ][MAXOBJ];
static int obs[MAXOBJ][MAXOBJ];

/* Each slot column is permuted independently over modern objects. With strat set,
 * only within {poly, matrix} and within {sequence}. Marginals are preserved, so
 * each historical row total must be invariant; that is asserted every draw. */
static void slot_perm(int *pi, int strat) {
    for (int j = 0; j < nm; j++) pi[j] = j;
    for (int cls = 0; cls < (strat ? 2 : 1); cls++) {
        int idx[MAXOBJ], n = 0;
        for (int j = 0; j < nm; j++) if (!strat || (M[j].kind == K_SEQ) == cls) idx[n++] = j;
        for (int i = n - 1; i > 0; i--) {
            int k = below(i + 1), t = pi[idx[i]];
            pi[idx[i]] = pi[idx[k]];
            pi[idx[k]] = t;
        }
    }
}
static int same_ratio(const Obj *a, const Obj *b) {
    return a->ratio && b->ratio && a->num == b->num && a->den == b->den;
}
static void score_all(void) {
    memset(obs, 0, sizeof obs);
    for (int s = 0; s < NSLOT; s++) for (int i = 0; i < nh; i++) for (int j = 0; j < nm; j++)
        obs[i][j] += SS[s][i][j] = s == S_RATIO ? 24 * same_ratio(&H[i],&M[j]) : slot_score(s, H[i].slot[s], M[j].slot[s]);
}
static void run_null(int strat, int B, int hits[MAXOBJ][MAXOBJ]) {
    static int sc[MAXOBJ][MAXOBJ];
    int row[MAXOBJ] = {0};
    seed_rng();
    memset(hits, 0, sizeof(int) * MAXOBJ * MAXOBJ);
    for (int i = 0; i < nh; i++) for (int j = 0; j < nm; j++) row[i] += obs[i][j];
    for (int b = 0; b < B; b++) {
        memset(sc, 0, sizeof sc);
        for (int s = 0; s < NSLOT; s++) {
            int pi[MAXOBJ];
            slot_perm(pi, strat);
            for (int i = 0; i < nh; i++) for (int j = 0; j < nm; j++) sc[i][j] += SS[s][i][pi[j]];
        }
        for (int i = 0; i < nh; i++) {
            int t = 0;
            for (int j = 0; j < nm; j++) { t += sc[i][j]; hits[i][j] += sc[i][j] >= obs[i][j]; }
            if (t != row[i]) die("null invariant violated");
        }
    }
}

typedef struct {
    int h, m, score, hits[2];
    int64_t holm[2];          /* numerators over PERM_B + 1 */
    int aff, cls, frob_eq, frob_cmp, lift;
} Pair;
enum { C_NONE, C_AFFINE, C_DNA, C_FD, C_LIFT };
static const char *const CNAME[5] = {"none", "A_affine_equivalent_over_Q", "A_same_spectral_dna",
                                     "A_same_difference_order", "B_one_step_lift"};
static Pair P[MAXOBJ * MAXOBJ];
static int np, sort_w;

static int cmp_hits(const void *a, const void *b) {
    const Pair *x = &P[*(const int *)a], *y = &P[*(const int *)b];
    if (x->hits[sort_w] != y->hits[sort_w]) return x->hits[sort_w] < y->hits[sort_w] ? -1 : 1;
    return *(const int *)a - *(const int *)b;
}
static int cmp_score(const void *a, const void *b) {
    const Pair *x = &P[*(const int *)a], *y = &P[*(const int *)b];
    if (x->score != y->score) return x->score > y->score ? -1 : 1;
    return *(const int *)a - *(const int *)b;
}
static int cmp_lift(const void *a, const void *b) {
    const Pair *x = &P[*(const int *)a], *y = &P[*(const int *)b];
    if (x->lift != y->lift) return x->lift > y->lift ? -1 : 1;
    return cmp_score(a, b);
}
static void holm(int w) {
    static int o[MAXOBJ * MAXOBJ];
    int64_t run = 0;
    for (int i = 0; i < np; i++) o[i] = i;
    sort_w = w;
    qsort(o, (size_t)np, sizeof *o, cmp_hits);
    for (int k = 0; k < np; k++) {
        int64_t v = (int64_t)(P[o[k]].hits[w] + 1) * (np - k);
        if (v > PERM_B + 1) v = PERM_B + 1;
        if (v > run) run = v;
        P[o[k]].holm[w] = run;
    }
}
static int is_sig(int64_t num) { return (i128)num * alpha_den <= (i128)(PERM_B + 1) * alpha_num; }

static void classify(Pair *q) {
    const Obj *a = &H[q->h], *b = &M[q->m];
    q->aff = 0; q->cls = C_NONE; q->lift = 0; q->frob_eq = q->frob_cmp = 0;
    if ((a->kind == K_SEQ) != (b->kind == K_SEQ)) return;
    if (a->kind == K_SEQ) {
        if (a->fdz < 0 || b->fdz < 0) return;
        if (a->fdz == b->fdz) q->cls = C_FD;
        else if (b->fdz == a->fdz + 1) {
            q->cls = C_LIFT;
            q->lift = 12;
            for (int i = 0; i < 4; i++) q->lift += b->fdp[i] == a->fdp[i] + 1 ? 2 : 0;
        }
        return;
    }
    int contained = 0;
    for (int i = 0; i < NP; i++) {
        uint64_t x = a->frob[i], y = b->frob[i];
        if (code_status(x) == ST_DROP || code_status(y) == ST_DROP) continue;
        q->frob_cmp++;
        q->frob_eq += x == y;
        int in = 1;
        for (int d = 1; d <= MAXDEG; d++) if (code_cnt(x, d) > code_cnt(y, d)) in = 0;
        contained += in;
    }
    if (a->f.d == b->f.d) {
        q->aff = affine_equiv(&a->f, &b->f);
        if (a->ratio && b->ratio && !same_ratio(a,b)) return;
        if (q->aff == 1) q->cls = C_AFFINE;
        else if (q->frob_cmp && q->frob_eq == q->frob_cmp && a->rep1 == b->rep1 &&
                 a->rep2 == b->rep2 && a->real == b->real) q->cls = C_DNA;
    } else if (b->f.d == a->f.d + 1) {
        int cusp = a->rep1 > 0 && b->rep1 > 0;
        if (cusp || (q->frob_cmp && contained == q->frob_cmp)) {
            q->cls = C_LIFT;
            q->lift = (cusp ? 12 : 0) + (cusp && b->rep1 == a->rep1 + 1 ? 6 : 0) + contained;
        }
    }
}

/* ---------------------------------------------------------------- output */
static void put_frac(FILE *f, int64_t num) { /* num/(B+1), 6 decimals, half up */
    int64_t den = PERM_B + 1, v = (num * 2000000 + den) / (2 * den);
    fprintf(f, "%" PRId64 ".%06" PRId64, v / 1000000, v % 1000000);
}
static void put_str(FILE *f, const char *s) {
    fputc('"', f);
    for (; *s; s++) {
        unsigned char c = (unsigned char)*s;
        if (c == '"' || c == '\\') { fputc('\\', f); fputc(c, f); }
        else if (c < 0x20) fprintf(f, "\\u%04x", c);
        else fputc(c, f);
    }
    fputc('"', f);
}
static void put_code(FILE *f, uint64_t c) {
    int first = 1;
    if (code_status(c) == ST_DROP) { fputs("drop", f); return; }
    if (code_status(c) == ST_RAM) fputs("r", f);
    for (int d = 1; d <= MAXDEG; d++) for (int k = code_cnt(c, d); k > 0; k--) {
        fprintf(f, "%s%d", first ? "" : "+", d);
        first = 0;
    }
}
static void put_poly(FILE *f, const ZP *p) {
    fputc('[', f);
    for (int i = 0; i <= p->d; i++) { if (i) fputc(',', f); print_i128(f, p->c[i]); }
    fputc(']', f);
}
static const char *boolean(int v) { return v < 0 ? "null" : v ? "true" : "false"; }
static void put_map(FILE *f, const int *primes, const int *values, int n) {
    fputc('{',f);
    for (int i = 0; i < n; i++) fprintf(f,"%s\"%d\": %d",i ? ", " : "",primes[i],values[i]);
    fputc('}',f);
}
static void put_profile(FILE *f, const Obj *o) {
    int known = o->rep1 || (o->f.d <= 4 && !o->overflow);
    fputs(", \"discriminant\": ",f);
    if (known) print_i128(f,o->disc); else fputs("null",f);
    fprintf(f,", \"disc_overflow\": %s, \"disc_is_zero\": %s, \"disc_is_square\": %s, \"ramified_primes\": [",
            boolean(o->overflow),boolean(o->rep1),boolean(known ? o->square : -1));
    int count = 0;
    for (int i = 0; i < 25; i++) if (o->ram & (1u << i)) fprintf(f,"%s%d",count++ ? ", " : "",small[i]);
    fprintf(f,"], \"deg_gcd\": %d, \"deg_sqfree_quot\": %d, \"gcd_splits_linearly\": %s",
            o->rep1,o->sf.d,boolean(o->rep1 ? o->splits : -1));
    if (o->ratio) {
        fprintf(f,", \"double_root_zero\": %s, \"root_ratio\": ",boolean(!o->den));
        if (!o->den) fputs("null",f);
        else {
            fputs("{\"numerator\": ",f); print_i128(f,o->num);
            fputs(", \"denominator\": ",f); print_i128(f,o->den); fputc('}',f);
        }
    }
}
static void put_obj(FILE *f, const Obj *o, int last) {
    fputs("    {\"id\": ", f); put_str(f, o->id);
    fputs(", \"scholar_or_domain\": ", f); put_str(f, o->who);
    fprintf(f, ", \"century_ce\": %" PRId64 ", \"kind\": \"%s\"", o->century, KNAME[o->kind]);
    if (o->kind == K_SEQ) {
        fprintf(f, ", \"z_vanish_order\": %d, \"mod_p_vanish_order\": {\"3\": %d, \"5\": %d, \"7\": %d, \"11\": %d}",
                o->fdz, o->fdp[0], o->fdp[1], o->fdp[2], o->fdp[3]);
        fputs(", \"fp_diff_order\": ",f); put_map(f,small,o->diff,4);
        fputs(", \"fp_period\": ",f); put_map(f,small,o->period,4);
        fputs(", \"bm_deg\": ",f); put_map(f,bm_primes,o->bm,6);
        int confirmed = 1;
        for (int i = 0; i < 6; i++) if (2*o->bm[i] >= o->nterm) confirmed = 0;
        fprintf(f,", \"bm_has_confirming_term\": %s}",boolean(confirmed));
    } else {
        put_profile(f,o);
        fputs(", \"polynomial\": ", f); put_poly(f, &o->f);
        fprintf(f, ", \"degree\": %d, \"repeated_root_deg\": %d, \"second_repeated_root_deg\": %d, "
                "\"distinct_real_roots\": %d, \"neg_real_roots\": %d, \"all_real\": %s",
                o->f.d, o->rep1, o->rep2, o->real, o->neg, o->allreal ? "true" : "false");
        if (o->kind == K_MAT) fprintf(f, ", \"psd\": %s", o->psd ? "true" : "false");
        if (o->kind == K_MAT && o->f.d == 3)
            fprintf(f, ", \"cusp_disc_zero\": %s", o->cusp ? "true" : "false");
        fputs(", \"frobenius\": {", f);
        for (int i = 0; i < NP; i++) {
            fprintf(f, "%s\"%d\": \"", i ? ", " : "", PRIMES[i]);
            put_code(f, o->frob[i]);
            fputc('"', f);
        }
        fprintf(f, "}, \"split_cnt\": %d, \"irred_cnt\": %d, \"partial_cnt\": %d, \"ramified_cnt\": %d, "
                "\"deg_drop_cnt\": %d, \"frobenius_signature\": \"%016" PRIx64 "\"}",
                o->nsplit, o->nirred, o->npart, o->nram, o->ndrop, o->sig);
    }
    fputs(last ? "\n" : ",\n", f);
}
static void put_pair(FILE *f, const Pair *q, int last) {
    fprintf(f, "    {\"source_id\": \"%s\", \"target_id\": \"%s\", \"score\": %d, \"class\": \"%s\", "
            "\"affine_equivalent_over_Q\": %s, \"frobenius_equal\": %d, \"frobenius_comparable\": %d, \"lift_score\": %d",
            H[q->h].id, M[q->m].id, q->score, CNAME[q->cls],
            q->aff == 1 ? "true" : q->aff == 0 ? "false" : "null", q->frob_eq, q->frob_cmp, q->lift);
    const Obj *a = &H[q->h], *b = &M[q->m];
    fprintf(f,", \"affine_collapsed_cusp\": %s",boolean(q->aff == 1 && a->ratio && b->ratio && !same_ratio(a,b)));
    for (int w = 0; w < 2; w++) {
        const char *t = w ? "stratified" : "pooled";
        fprintf(f, ", \"hits_%s\": %d, \"p_%s\": ", t, q->hits[w], t); put_frac(f, q->hits[w] + 1);
        fprintf(f, ", \"p_holm_%s\": ", t); put_frac(f, q->holm[w]);
    }
    fputs(last ? "}\n" : "},\n", f);
}
static void line_pair(const Pair *q) {
    const Obj *a = &H[q->h], *b = &M[q->m];
    printf("  %-32s %-28s score=%3d ", a->id, b->id, q->score);
    if (a->kind == K_SEQ) printf("fdZ=%d/%d fd3=%d/%d bm=%d/%d", a->fdz, b->fdz, a->fdp[0], b->fdp[0], a->bm[0], b->bm[0]);
    else printf("frob=%d/%d rep=%d/%d real=%d/%d", q->frob_eq, q->frob_cmp, a->rep1, b->rep1, a->real, b->real);
    printf(" lift=%d holm_pooled=", q->lift); put_frac(stdout, q->holm[0]);
    printf(" holm_strat="); put_frac(stdout, q->holm[1]);
    printf(" %s\n", CNAME[q->cls]);
}

/* ---------------------------------------------------------------- loading */
static int has(int obj, const char *key) {
    for (int c = jn[obj].first; c >= 0; c = jn[c].next)
        if (!strcmp(jn[c].key,key)) return 1;
    return 0;
}
static int load_side(int root, const char *key, Obj *out) {
    int n = 0;
    for (int c = jn[jget(root, key, J_ARR)].first; c >= 0; c = jn[c].next) {
        if (jn[c].type != J_OBJ) die("object expected");
        if (n >= MAXOBJ) die("too many objects");
        Obj *o = &out[n];
        memset(o, 0, sizeof *o);
        o->id = jn[jget(c, "id", J_STR)].str;
        const char *label = has(c,"scholar_or_domain") ? "scholar_or_domain" : "domain";
        o->who = has(c,label) ? jn[jget(c,label,J_STR)].str : "";
        if (has(c,"century_ce")) o->century = jn[jget(c, "century_ce", J_INT)].num;
        if (!*o->id) die("empty id");
        for (const char *s = o->id; *s; s++)
            if (!((*s >= 'A' && *s <= 'Z') || *s == '-' || *s == '.' || (*s >= 'a' && *s <= 'z') || (*s >= '0' && *s <= '9') || *s == '_')) die("invalid id");
        for (int k = 0; k < n; k++) if (!strcmp(out[k].id, o->id)) die("duplicate id");
        const char *kd = jn[jget(c, "kind", J_STR)].str;
        if (!strcmp(kd, "poly")) {
            int64_t v[MAXDEG + 1];
            o->kind = K_POLY;
            int len = jints(jget(c, "coeffs", J_ARR), v, MAXDEG + 1);
            if (len < 2 || !v[len - 1]) die("poly needs degree >= 1 and nonzero leading coefficient");
            o->f.d = len - 1;
            for (int i = 0; i < len; i++) o->f.c[i] = v[i];
        } else if (!strcmp(kd, "sym_matrix")) {
            int64_t v[MAXDIM * MAXDIM], d = jn[jget(c, "dim", J_INT)].num;
            o->kind = K_MAT;
            if (d < 1 || d > MAXDIM) die("bad matrix dimension");
            if (jints(jget(c, "entries", J_ARR), v, MAXDIM * MAXDIM) != d * d) die("bad entry count");
            o->m.n = (int)d;
            for (int i = 0; i < d; i++) for (int j = 0; j < d; j++) {
                o->m.a[i][j] = v[i * d + j];
                if (v[i * d + j] != v[j * d + i]) die("matrix not symmetric");
            }
        } else if (!strcmp(kd, "sequence")) {
            o->kind = K_SEQ;
            o->nterm = jints(jget(c, "terms", J_ARR), o->term, MAXTERMS);
            if (o->nterm < 4) die("sequence too short");
        } else die("unknown kind");
        fingerprint(o);
        n++;
    }
    if (!n) die("empty object list");
    return n;
}

/* ---------------------------------------------------------------- self-test */
static int fails, checks;
static void check(int ok, const char *name) {
    checks++;
    fails += !ok;
    printf("%s %s\n", ok ? "PASS" : "FAIL", name);
}
static Obj mkpoly(int d, const int64_t *c) {
    Obj o = {.id = "t", .who = "t", .kind = K_POLY};
    o.f.d = d;
    for (int i = 0; i <= d; i++) o.f.c[i] = c[i];
    fingerprint(&o);
    return o;
}
static Obj mkmat(int d, const int64_t *e) {
    Obj o = {.id = "t", .who = "t", .kind = K_MAT};
    o.m.n = d;
    for (int i = 0; i < d; i++) for (int j = 0; j < d; j++) o.m.a[i][j] = e[i * d + j];
    fingerprint(&o);
    return o;
}
static Obj mkseq(int which) {
    Obj o = {.id = "t", .who = "t", .kind = K_SEQ, .nterm = 12};
    int64_t cat = 1;
    for (int64_t n = 0; n < 12; n++) {
        o.term[n] = which == 0 ? n * n * n : which == 1 ? (n + 1) * (n + 2) * (n + 3) / 6
                  : which == 2 ? n * n * n * n * n : cat;
        cat = cat * 2 * (2 * n + 1) / (n + 2);
    }
    fingerprint(&o);
    return o;
}
/* Number of linear factors must equal the brute-force count of roots in F_p. */
static int roots_agree(const Obj *o) {
    for (int i = 0; i < NP; i++) {
        int p = PRIMES[i], r = 0;
        if (code_status(o->frob[i]) == ST_DROP) continue;
        for (int x = 0; x < p; x++) {
            i128 v = 0;
            for (int k = o->f.d; k >= 0; k--) v = (v * x + o->f.c[k]) % p;
            r += v == 0;
        }
        if (r != code_cnt(o->frob[i], 1)) return 0;
    }
    return 1;
}
static int self_test(void) {
    Obj cusp = mkpoly(3, (int64_t[]){2, -3, 0, 1}), kh = mkpoly(3, (int64_t[]){-2, 2, 0, 1});
    Obj hep = mkpoly(3, (int64_t[]){-1, -4, 4, 8}), c7 = mkpoly(3, (int64_t[]){-1, -2, 1, 1});
    Obj ka = mkpoly(3, (int64_t[]){1, -6, 0, 8}), q8 = mkpoly(4, (int64_t[]){1, 0, 0, 0, 1});
    Obj trip = mkpoly(4, (int64_t[]){-3, 8, -6, 0, 1}), sq = mkpoly(4, (int64_t[]){1, 2, 3, 2, 1});
    Obj horn = mkmat(5, (int64_t[]){1, -1, 1, 1, -1, -1, 1, -1, 1, 1, 1, -1, 1, -1, 1, 1, 1, -1, 1, -1, -1, 1, 1, -1, 1});
    Obj ij = mkmat(4, (int64_t[]){2, 1, 1, 1, 1, 2, 1, 1, 1, 1, 2, 1, 1, 1, 1, 2});
    Obj d332 = mkmat(3, (int64_t[]){3, 0, 0, 0, 3, 0, 0, 0, 2}), d432 = mkmat(3, (int64_t[]){4, 0, 0, 0, 3, 0, 0, 0, 2});
    int64_t pe[64] = {0}; /* path graph P_8: 2cos(k pi/9), 8 simple real roots, 4 negative */
    for (int i = 0; i < 7; i++) pe[i * 8 + i + 1] = pe[(i + 1) * 8 + i] = 1;
    Obj big = mkmat(8, pe);
    Mat dense = {.n = 8}; /* characteristic polynomial only */
    for (int i = 0; i < 8; i++) for (int j = 0; j < 8; j++) dense.a[i][j] = (i * j * 5 + i + j) % 17 - 8;
    ZP dp = charpoly(&dense);

    check(cayley_hamilton(&horn.m, &horn.f) && cayley_hamilton(&ij.m, &ij.f) && cayley_hamilton(&d332.m, &d332.f) &&
          cayley_hamilton(&big.m, &big.f) && cayley_hamilton(&dense, &dp), "Cayley-Hamilton P_M(M) = 0 on 3x3, 4x4, 5x5 and 8x8 integer matrices");
    ZP wrong = ij.f; wrong.c[0] += 1;
    check(!cayley_hamilton(&ij.m, &wrong), "Cayley-Hamilton check rejects a perturbed polynomial");
    check(ij.f.c[0] == 5 && ij.f.c[1] == -16 && ij.f.c[2] == 18 && ij.f.c[3] == -8 && ij.f.c[4] == 1,
          "charpoly(I_4 + J_4) = (x-1)^3 (x-5)");
    check(horn.f.c[0] == -16 && horn.rep1 == 2 && horn.real == 3 && horn.neg == 1 && !horn.psd,
          "Horn matrix: charpoly (x-1)(x^2-2x-4)^2, not PSD");
    check(ij.psd && ij.rep1 == 2 && ij.rep2 == 1, "I_4 + J_4: PSD with a triple root");
    check(d332.cusp && !d432.cusp, "4r^6 - D^2 = 0 for diag(3,3,2) and nonzero for diag(4,3,2)");
    check(cusp.real == 2 && cusp.rep1 == 1 && cusp.rep2 == 0 && cusp.neg == 1 && cusp.allreal, "Sturm x^3-3x+2: 2 distinct real roots, one double");
    check(kh.real == 1 && kh.rep1 == 0 && !kh.allreal && kh.neg == 0, "Sturm x^3+2x-2: 1 real root");
    check(hep.real == 3 && hep.neg == 2 && hep.allreal, "Sturm 8x^3+4x^2-4x-1: 3 real roots");
    check(trip.rep1 == 2 && trip.rep2 == 1 && trip.real == 2, "x^4-6x^2+8x-3: triple root detected");
    check(sq.rep1 == 2 && sq.real == 0 && !sq.allreal, "(x^2+x+1)^2: repeated complex pair, 0 real roots");
    check(big.real == 8 && big.neg == 4 && big.rep1 == 0 && !big.psd, "8x8 path graph: 8 simple real eigenvalues, 4 negative");
    g_ovf = 0;
    (void)mul((i128)1 << 100, (i128)1 << 100);
    check(g_ovf == 1, "int128 overflow is detected");
    g_ovf = 0;
    int c3 = 1, red = 1, s8 = 1;
    for (int i = 0; i < NP; i++) {
        int p = PRIMES[i], st = code_status(hep.frob[i]), split = code_cnt(hep.frob[i], 1) == 3;
        if (p == 7) c3 &= st == ST_RAM;
        else c3 &= st == ST_UNRAM && split == (p % 7 == 1 || p % 7 == 6) && (split || code_cnt(hep.frob[i], 3) == 1);
        red &= code_cnt(q8.frob[i], 4) == 0;
        s8 &= p % 8 == 1 ? code_cnt(q8.frob[i], 1) == 4 : code_cnt(q8.frob[i], 2) == 2;
    }
    check(c3, "heptagon cubic: 1+1+1 iff p = +-1 mod 7, else 3; only 7 ramifies");
    check(red, "x^4+1 is reducible mod all 12 primes");
    check(s8, "x^4+1 is 1+1+1+1 iff p = 1 mod 8 (17, 41), else 2+2");
    check(roots_agree(&cusp) && roots_agree(&kh) && roots_agree(&hep) && roots_agree(&ka) && roots_agree(&q8) &&
          roots_agree(&trip) && roots_agree(&sq) && roots_agree(&horn) && roots_agree(&ij) && roots_agree(&big),
          "linear-factor counts equal brute-force root counts mod every prime");
    check(code_cnt(ka.frob[0], 1) == 1 && code_status(ka.frob[0]) == ST_RAM, "radical survives multiplicity divisible by p (8x^3-6x+1 mod 3)");
    check(affine_equiv(&hep.f, &c7.f) == 1, "heptagon cubic is affinely equivalent to x^3+x^2-2x-1");
    check(affine_equiv(&hep.f, &ka.f) == 0 && hep.sig != ka.sig, "heptagon and trisection cubics are inequivalent C3 cubics");
    check(affine_equiv(&cusp.f, &d332.f) == 1 && affine_equiv(&cusp.f, &d432.f) == 0, "cusp cubic equivalent to diag(3,3,2), not diag(4,3,2)");
    Obj cube = mkseq(0), tet = mkseq(1), quint = mkseq(2), cat = mkseq(3);
    check(cube.fdz == 4 && tet.fdz == 4 && quint.fdz == 6 && cat.fdz == -1, "Z vanishing orders: n^3 4, C(n+3,3) 4, n^5 6, Catalan none");
    check(cube.fdp[0] == 2, "n^3 mod 3 has minimal order 2 (n^3 = n mod 3), so Delta^3 also vanishes");
    check(quint.fdp[1] == 2 && tet.fdp[0] == 4, "n^5 mod 5 has order 2; tetrahedral numbers keep order 4 mod 3");
    check(cube.bm[0] == 4 && tet.bm[1] == 4 && quint.bm[0] == 6 && cat.bm[0] == 6 && cat.bm[1] == 6,
          "Berlekamp-Massey: 4, 4, 6; Catalan reaches the 12-term ceiling 6, tying n^5");
    Obj dense12 = mkpoly(12,(int64_t[]){3,3,0,6,2,-5,-3,-5,-2,3,6,-4,1});
    check(dense12.real == 0 && !dense12.rep1, "dense degree twelve primitive remainders");
    Obj huge = mkpoly(4, (int64_t[]){INT64_MAX,0,0,0,1});
    check(huge.overflow && huge.slot[S_DISC] == NA, "quartic overflow is unknown");
    check(c7.disc == 49 && c7.square && c7.ram == 8, "cyclic heptagon");
    check(kh.disc == -140 && !kh.square, "nonsquare cubic");
    check(q8.disc == 256 && q8.square, "quartic discriminant");
    check(d432.disc == 4, "matrix discriminant");
    check(cusp.num == -2 && cusp.den == 1 && cusp.splits, "cusp ratio");
    check(d332.num == 2 && d332.den == 3 && !same_ratio(&cusp,&d332), "distinct cusp");
    check(!sq.splits && ij.splits, "rational splitting");
    check(cube.period[0] == 2 && tet.period[0] == 4, "binary carry period");
    check(cube.diff[0] == 2 && tet.diff[0] == 4, "binary difference profile");
    check(ka.square && (ka.ram & 2) && !(ka.ram & 8), "trisection ramification");
    /* Null: marginals preserved, strata respected, row totals invariant. */
    H[0] = hep; H[1] = tet; H[2] = cusp; nh = 3;
    M[0] = c7; M[1] = d332; M[2] = d432; M[3] = ij; M[4] = horn; M[5] = cube; M[6] = quint; nm = 7;
    score_all();
    int ok = 1, moved = 0;
    seed_rng();
    for (int t = 0; t < 2000; t++) {
        int pi[MAXOBJ], seen = 0, st = t & 1;
        slot_perm(pi, st);
        for (int j = 0; j < nm; j++) {
            seen |= 1 << pi[j];
            moved += pi[j] != j;
            if (st && (M[j].kind == K_SEQ) != (M[pi[j]].kind == K_SEQ)) ok = 0;
        }
        ok &= seen == (1 << nm) - 1;
    }
    check(ok && moved > 0, "null draws are true permutations and respect strata");
    static int hh[MAXOBJ][MAXOBJ], h2[MAXOBJ][MAXOBJ];
    run_null(0, 500, hh); run_null(0, 500, h2);
    check(!memcmp(hh, h2, sizeof hh), "null row totals invariant on every draw; rerun identical");
    check(hh[0][5] == 500 && obs[0][5] == 0, "kind-incompatible pair scores 0 and always gets p = 1");
    rng = 0;
    check(splitmix64() == 0xE220A8397B1DCDAFULL, "splitmix64 reference vector");
    for (int i = 0; i < 4; i++) state[i] = (uint64_t)i+1;
    check(xoshiro() == 11520 && xoshiro() == 0 && xoshiro() == UINT64_C(1509978240),
          "xoshiro256** reference vector");
    printf("self-test: %d/%d %s\n", checks - fails, checks, fails ? "FAIL" : "PASS");
    return fails ? 1 : 0;
}

/* ---------------------------------------------------------------- main */
static uint64_t integer_arg(const char *s) {
    char *end;
    errno = 0;
    uint64_t n = strtoull(s,&end,10);
    if (*s < '0' || *s > '9' || *end || errno) die("invalid unsigned integer option");
    return n;
}
static void set_alpha(const char *s) {
    int dot = 0;
    alpha_num = 0; alpha_den = 1;
    for (; *s; s++) {
        if (*s == '.' && !dot) { dot = 1; continue; }
        if (*s < '0' || *s > '9' || alpha_den >= 100000000000000000LL || alpha_num > alpha_den)
            die("invalid alpha");
        alpha_num = alpha_num*10 + (*s-'0');
        if (dot) alpha_den *= 10;
    }
    if (!alpha_num || alpha_num > alpha_den) die("alpha must be in (0,1]");
}

int main(int argc, char **argv) {
    if (argc == 2 && !strcmp(argv[1], "--self-test")) return self_test();
    if (argc == 2 && !strcmp(argv[1],"--version")) { puts("aletheia alg-sieve v1"); return 0; }
    const char *input = NULL, *output = NULL;
    for (int i = 1; i < argc; i++) {
        const char *arg = argv[i];
        if (arg[0] != '-') {
            if (!input) input = arg;
            else if (!output) output = arg;
            else die("too many paths");
        } else if (++i == argc) die("missing option value");
        else if (!strcmp(arg,"--input") && !input) input = argv[i];
        else if (!strcmp(arg,"--json-out") && !output) output = argv[i];
        else if (!strcmp(arg,"--perms")) {
            uint64_t n = integer_arg(argv[i]);
            if (!n || n >= INT32_MAX) die("invalid permutation count");
            PERM_B = (int)n;
        } else if (!strcmp(arg,"--seed")) SEED = integer_arg(argv[i]);
        else if (!strcmp(arg,"--alpha")) set_alpha(argv[i]);
        else die("unknown or duplicate option");
    }
    if (!input || !output) die("usage: alg_sieve INPUT.json OUTPUT.json | --self-test");
    enum { CAP = 1 << 20 };
    static char buf[CAP + 1];
    FILE *f = fopen(input, "rb");
    if (!f) die("cannot open input");
    size_t len = fread(buf, 1, CAP, f);
    if (ferror(f) || len == CAP) die("input unreadable or too large");
    fclose(f);
    if (memchr(buf, 0, len)) die("json: NUL byte");
    validate_utf8((const unsigned char *)buf);
    jp = buf;
    int root = jvalue(0);
    ws();
    if (*jp) die("json: trailing data");
    if (jn[root].type != J_OBJ) die("json: top level must be an object");
    int neutral = has(root,"source_objects") || has(root,"target_objects");
    if (neutral && (has(root,"historical_objects") || has(root,"modern_objects"))) die("mixed input keys");
    nh = load_side(root, neutral ? "source_objects" : "historical_objects", H);
    nm = load_side(root, neutral ? "target_objects" : "modern_objects", M);

    static int hits[2][MAXOBJ][MAXOBJ];
    score_all();
    run_null(0, PERM_B, hits[0]);
    run_null(1, PERM_B, hits[1]);
    for (int i = 0; i < nh; i++) for (int j = 0; j < nm; j++) {
        Pair *q = &P[np++];
        q->h = i; q->m = j; q->score = obs[i][j];
        q->hits[0] = hits[0][i][j]; q->hits[1] = hits[1][i][j];
        classify(q);
    }
    holm(0);
    holm(1);

    int sig[2] = {0, 0}, cls[5] = {0}, sigcls[2][5] = {{0}};
    static int top[MAXOBJ * MAXOBJ], lft[MAXOBJ * MAXOBJ];
    for (int i = 0; i < np; i++) {
        top[i] = lft[i] = i;
        cls[P[i].cls]++;
        for (int w = 0; w < 2; w++) if (is_sig(P[i].holm[w])) { sig[w]++; sigcls[w][P[i].cls]++; }
    }
    qsort(top, (size_t)np, sizeof *top, cmp_score);
    qsort(lft, (size_t)np, sizeof *lft, cmp_lift);

    f = fopen(output, "wb");
    if (!f) die("cannot open output");
    fprintf(f, "{\n  \"schema\": \"aletheia.alg_sieve_result.v1\",\n  \"counts\": {\"source\": %d, \"target\": %d, \"pairs\": %d},\n", nh, nm, np);
    fprintf(f, "  \"null\": {\"B\": %d, \"seed\": \"0x%" PRIX64 "\", \"rng\": \"xoshiro256**\", \"unit\": \"each invariant slot permuted independently across modern objects\", "
            "\"pooled\": \"over all modern objects\", \"stratified\": \"within spectral and within sequence objects\"},\n", PERM_B, (uint64_t)SEED);
    fprintf(f, "  \"holm_significant\": {\"alpha\": \"%" PRId64 "/%" PRId64 "\", \"pooled\": %d, \"stratified\": %d},\n  \"class_counts\": {", alpha_num, alpha_den, sig[0], sig[1]);
    for (int c = 0; c < 5; c++)
        fprintf(f, "%s\"%s\": {\"pairs\": %d, \"sig_pooled\": %d, \"sig_stratified\": %d}", c ? ", " : "", CNAME[c], cls[c], sigcls[0][c], sigcls[1][c]);
    fputs("},\n  \"source_objects\": [\n", f);
    for (int i = 0; i < nh; i++) put_obj(f, &H[i], i == nh - 1);
    fputs("  ],\n  \"target_objects\": [\n", f);
    for (int i = 0; i < nm; i++) put_obj(f, &M[i], i == nm - 1);
    fputs("  ],\n  \"pairs_by_score\": [\n", f);
    for (int i = 0; i < np; i++) put_pair(f, &P[top[i]], i == np - 1);
    fputs("  ]\n}\n", f);
    if (ferror(f) || fclose(f)) die("write failed");

    printf("objects: historical=%d modern=%d pairs=%d\n", nh, nm, np);
    printf("null: B=%d seed=0x%" PRIX64 " smallest attainable p_holm=", PERM_B, (uint64_t)SEED);
    put_frac(stdout, np);
    printf("\nholm-significant at %" PRId64 "/%" PRId64 ": pooled=%d stratified=%d\n", alpha_num, alpha_den, sig[0], sig[1]);
    for (int c = 0; c < 5; c++) printf("  class %-28s pairs=%3d sig_pooled=%3d sig_stratified=%3d\n", CNAME[c], cls[c], sigcls[0][c], sigcls[1][c]);
    printf("top by score:\n");
    for (int i = 0; i < np && i < 30; i++) line_pair(&P[top[i]]);
    printf("one-step lifts:\n");
    for (int i = 0; i < np && i < 20 && P[lft[i]].lift; i++) line_pair(&P[lft[i]]);
    return ferror(stdout) || fflush(stdout) ? 2 : 0;
}

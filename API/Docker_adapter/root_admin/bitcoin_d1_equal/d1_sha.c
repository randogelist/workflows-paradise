#include "d1_sha.h"

#include <limits.h>
#include <stddef.h>
#include <stdlib.h>
#include <string.h>

_Static_assert(CHAR_BIT == 8, "Bitcoin serialization requires 8-bit bytes");
_Static_assert(sizeof(uint32_t) == 4, "SHA-256 requires 32-bit words");
_Static_assert(sizeof(SHA_LONG) == 4, "This backend requires 32-bit SHA_LONG");

/* Primary specifications and fixtures:
 * https://nvlpubs.nist.gov/nistpubs/FIPS/NIST.FIPS.180-4.pdf
 * https://github.com/bitcoin/bitcoin/blob/master/src/kernel/chainparams.cpp
 * https://docs.infura.io/reference/bitcoin/json-rpc-methods/getblockheader/
 *
 * SHA round identities below implement the full SHA256d target condition's
 * necessary word, not a reduced-round replacement hash. With state t meaning
 * the state after t rounds of the final compression, h64 = e61. Therefore
 * raw digest word D7 = IV7 + e61 modulo 2^32. Bitcoin's highest numerical word
 * is byte_swap(D7), so D1 requires e61 == 0xa41f32e7.
 *
 * The scalar benchmark backend DOES NOT use a partial-round optimization:
 * OpenSSL evaluates full SHA256d for both arms. The known-bit constructor is
 * a separate, explicitly costed family-exclusion attempt.
 */
static const uint32_t iv[8] = {
    0x6a09e667u, 0xbb67ae85u, 0x3c6ef372u, 0xa54ff53au,
    0x510e527fu, 0x9b05688cu, 0x1f83d9abu, 0x5be0cd19u
};

static const uint32_t k256[64] = {
    0x428a2f98u, 0x71374491u, 0xb5c0fbcfu, 0xe9b5dba5u,
    0x3956c25bu, 0x59f111f1u, 0x923f82a4u, 0xab1c5ed5u,
    0xd807aa98u, 0x12835b01u, 0x243185beu, 0x550c7dc3u,
    0x72be5d74u, 0x80deb1feu, 0x9bdc06a7u, 0xc19bf174u,
    0xe49b69c1u, 0xefbe4786u, 0x0fc19dc6u, 0x240ca1ccu,
    0x2de92c6fu, 0x4a7484aau, 0x5cb0a9dcu, 0x76f988dau,
    0x983e5152u, 0xa831c66du, 0xb00327c8u, 0xbf597fc7u,
    0xc6e00bf3u, 0xd5a79147u, 0x06ca6351u, 0x14292967u,
    0x27b70a85u, 0x2e1b2138u, 0x4d2c6dfcu, 0x53380d13u,
    0x650a7354u, 0x766a0abbu, 0x81c2c92eu, 0x92722c85u,
    0xa2bfe8a1u, 0xa81a664bu, 0xc24b8b70u, 0xc76c51a3u,
    0xd192e819u, 0xd6990624u, 0xf40e3585u, 0x106aa070u,
    0x19a4c116u, 0x1e376c08u, 0x2748774cu, 0x34b0bcb5u,
    0x391c0cb3u, 0x4ed8aa4au, 0x5b9cca4fu, 0x682e6ff3u,
    0x748f82eeu, 0x78a5636fu, 0x84c87814u, 0x8cc70208u,
    0x90befffau, 0xa4506cebu, 0xbef9a3f7u, 0xc67178f2u
};

static uint32_t be32(const unsigned char *p)
{
    return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) |
           ((uint32_t)p[2] << 8) | (uint32_t)p[3];
}

static void put_le32(unsigned char *p, uint32_t x)
{
    p[0] = (unsigned char)x;
    p[1] = (unsigned char)(x >> 8);
    p[2] = (unsigned char)(x >> 16);
    p[3] = (unsigned char)(x >> 24);
}

static uint32_t swap32(uint32_t x)
{
    return ((x & 0x000000ffu) << 24) | ((x & 0x0000ff00u) << 8) |
           ((x & 0x00ff0000u) >> 8) | ((x & 0xff000000u) >> 24);
}

static uint32_t rotr(uint32_t x, unsigned n)
{
    /* Every caller uses 1 <= n <= 31. */
    return (x >> n) | (x << (32u - n));
}

static void ssl_require(int ok)
{
    if (ok != 1) abort();
}

void d1_prepare(D1Context *ctx, const unsigned char header[80])
{
    memcpy(ctx->header, header, 80);
    ssl_require(SHA256_Init(&ctx->prefix));
    ssl_require(SHA256_Update(&ctx->prefix, header, 64));
}

void d1_hash(D1Context *ctx, uint32_t nonce, unsigned char out[32])
{
    SHA256_CTX inner = ctx->prefix;
    SHA256_CTX outer;
    unsigned char tail[16];
    unsigned char digest[32];
    memcpy(tail, ctx->header + 64, sizeof tail);
    put_le32(tail + 12, nonce);
    ssl_require(SHA256_Update(&inner, tail, sizeof tail));
    ssl_require(SHA256_Final(digest, &inner));
    ssl_require(SHA256_Init(&outer));
    ssl_require(SHA256_Update(&outer, digest, sizeof digest));
    ssl_require(SHA256_Final(out, &outer));
}

int d1_target(const unsigned char raw[32])
{
    /* T1 = 65535 * 2^208; target bytes 26 and 27 are FF in little endian. */
    static const unsigned char target[32] = {[26] = 0xff, [27] = 0xff};
    for (int i = 31; i >= 0; --i) {
        if (raw[i] < target[i]) return 1;
        if (raw[i] > target[i]) return 0;
    }
    return 1;
}

/* A word w is represented iff (w & z) == 0 and (w & o) == o.
 * z and o are disjoint. All remaining bits are independently unknown.
 * The abstraction deliberately forgets correlations: it may be imprecise,
 * but all operations below overapproximate every concrete execution. */
typedef struct { uint32_t z, o; } Mask;

static Mask known(uint32_t v)
{
    Mask m = {~v, v};
    return m;
}

static Mask unknown(void)
{
    Mask m = {0, 0};
    return m;
}

static int is_unknown(Mask m) { return (m.z | m.o) == 0; }
static int is_known(Mask m) { return (m.z | m.o) == UINT32_MAX; }

static int contains(Mask m, uint32_t v)
{
    return (v & m.z) == 0 && (v & m.o) == m.o;
}

static Mask mxor(Mask a, Mask b)
{
    Mask m = {
        (a.z & b.z) | (a.o & b.o),
        (a.z & b.o) | (a.o & b.z)
    };
    return m;
}

static Mask mrotr(Mask a, unsigned n)
{
    Mask m = {rotr(a.z, n), rotr(a.o, n)};
    return m;
}

static Mask mshr(Mask a, unsigned n)
{
    Mask m = {(a.z >> n) | (UINT32_MAX << (32u - n)), a.o >> n};
    return m;
}

static Mask mch(Mask x, Mask y, Mask z)
{
    Mask m = {
        (x.o & y.z) | (x.z & z.z) | (y.z & z.z),
        (x.o & y.o) | (x.z & z.o) | (y.o & z.o)
    };
    return m;
}

static Mask mmaj(Mask x, Mask y, Mask z)
{
    Mask m = {
        (x.z & y.z) | (x.z & z.z) | (y.z & z.z),
        (x.o & y.o) | (x.o & z.o) | (y.o & z.o)
    };
    return m;
}

static Mask madd(Mask a, Mask b)
{
    if (is_known(a) && is_known(b)) return known(a.o + b.o);
    /* The Minkowski sum of the full modular word range and any nonempty
     * range is full. This shortcut remains a sound overapproximation even
     * when the actual operands are correlated. */
    if (is_unknown(a) || is_unknown(b)) return unknown();

    Mask m = {0, 0};
    unsigned carries = 1u; /* Bit 0 means carry 0 is possible. */
    for (unsigned i = 0; i < 32; ++i) {
        unsigned ax = ((a.z >> i) & 1u) ? 1u :
                      (((a.o >> i) & 1u) ? 2u : 3u);
        unsigned bx = ((b.z >> i) & 1u) ? 1u :
                      (((b.o >> i) & 1u) ? 2u : 3u);
        unsigned sums = 0, next = 0;
        for (unsigned x = 0; x < 2; ++x) if (ax & (1u << x)) {
            for (unsigned y = 0; y < 2; ++y) if (bx & (1u << y)) {
                for (unsigned c = 0; c < 2; ++c) if (carries & (1u << c)) {
                    unsigned s = x + y + c;
                    sums |= 1u << (s & 1u);
                    next |= 1u << (s >> 1);
                }
            }
        }
        if (sums == 1u) m.z |= UINT32_C(1) << i;
        if (sums == 2u) m.o |= UINT32_C(1) << i;
        carries = next;
    }
    return m; /* Overflow carry is discarded, modulo 2^32. */
}

static Mask small0(Mask x)
{
    return mxor(mxor(mrotr(x, 7), mrotr(x, 18)), mshr(x, 3));
}

static Mask small1(Mask x)
{
    return mxor(mxor(mrotr(x, 17), mrotr(x, 19)), mshr(x, 10));
}

static Mask big0(Mask x)
{
    return mxor(mxor(mrotr(x, 2), mrotr(x, 13)), mrotr(x, 22));
}

static Mask big1(Mask x)
{
    return mxor(mxor(mrotr(x, 6), mrotr(x, 11)), mrotr(x, 25));
}

static int state_unknown(const Mask s[8])
{
    for (unsigned i = 0; i < 8; ++i) if (!is_unknown(s[i])) return 0;
    return 1;
}

/* Work-state rounds only: feedforward is applied explicitly by the caller.
 * words[0..15] must be initialized; later schedule words are computed lazily.
 * Once all eight words are unknown, every later round in this abstraction
 * stays unknown: T1 contains unknown h, T2 contains unknown big0(a), and
 * shifts merely permute unknown registers. Return 0 in that case.
 */
static int mask_rounds(Mask s[8], Mask words[64], unsigned count,
                       unsigned *used)
{
    for (unsigned t = 0; t < count; ++t) {
        if (t >= 16) {
            words[t] = madd(madd(madd(words[t - 16], small0(words[t - 15])),
                                 words[t - 7]), small1(words[t - 2]));
        }
        Mask t1 = madd(madd(madd(madd(s[7], big1(s[4])),
                                mch(s[4], s[5], s[6])), known(k256[t])), words[t]);
        Mask t2 = madd(big0(s[0]), mmaj(s[0], s[1], s[2]));
        Mask next_a = madd(t1, t2);
        Mask next_e = madd(s[3], t1);
        s[7] = s[6]; s[6] = s[5]; s[5] = s[4]; s[4] = next_e;
        s[3] = s[2]; s[2] = s[1]; s[1] = s[0]; s[0] = next_a;
        ++*used;
        if (state_unknown(s)) return 0;
    }
    return 1;
}

static int gate_mask(const D1Context *ctx, uint32_t base, unsigned free_bits,
                      Mask *out, unsigned *used)
{
    *used = 0;
    *out = unknown();
    if (free_bits > 32) return 0;
    uint32_t free_mask = free_bits == 32 ? UINT32_MAX :
                         ((UINT32_C(1) << free_bits) - 1u);
    if ((base & free_mask) != 0) return 0;

    Mask start[8], s[8], words[64];
    for (unsigned i = 0; i < 8; ++i) {
        start[i] = known((uint32_t)ctx->prefix.h[i]);
        s[i] = start[i];
    }
    for (unsigned i = 0; i < 16; ++i) words[i] = known(0);
    words[0] = known(be32(ctx->header + 64));
    words[1] = known(be32(ctx->header + 68));
    words[2] = known(be32(ctx->header + 72));
    Mask nonce = {(~base) & (~free_mask), base & (~free_mask)};
    words[3].z = swap32(nonce.z);
    words[3].o = swap32(nonce.o);
    words[4] = known(0x80000000u);
    words[15] = known(640u); /* First SHA message length: 80 bytes. */

    if (!mask_rounds(s, words, 64, used)) {
        /* Feedforward leaves every first digest word unknown. In the outer
         * SHA, its first four unknown message words make all eight work
         * registers unknown by round 4, and they remain so through e61.
         * Thus returning UNKNOWN here is equivalent to continuing this
         * abstraction, not a claim that concrete output bits are random. */
        return 1;
    }
    for (unsigned i = 0; i < 8; ++i) words[i] = madd(start[i], s[i]);
    for (unsigned i = 8; i < 16; ++i) words[i] = known(0);
    words[8] = known(0x80000000u);
    words[15] = known(256u); /* Outer SHA message length: 32 bytes. */
    for (unsigned i = 0; i < 8; ++i) s[i] = known(iv[i]);
    if (!mask_rounds(s, words, 61, used)) return 1;
    *out = s[4]; /* e61; NOT h61, and no feedforward at this point. */
    return 1;
}

int d1_mask_exclude(const D1Context *ctx, uint32_t base,
                    unsigned free_bits, unsigned *rounds)
{
    Mask m;
    unsigned used;
    int valid = gate_mask(ctx, base, free_bits, &m, &used);
    if (rounds != NULL) *rounds = used;
    if (!valid) return 0;
    const uint32_t c = 0xa41f32e7u;
    return (c & m.z) != 0 || ((~c) & m.o) != 0;
}

/* Everything below is a bounded preflight executed ONLY on the authorized
 * benchmark host. No result is asserted merely because this code exists. */
static int nibble(char c)
{
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

static int unhex(const char *hex, unsigned char *out, size_t bytes)
{
    if (strlen(hex) != bytes * 2) return 0;
    for (size_t i = 0; i < bytes; ++i) {
        int a = nibble(hex[2 * i]), b = nibble(hex[2 * i + 1]);
        if (a < 0 || b < 0) return 0;
        out[i] = (unsigned char)((a << 4) | b);
    }
    return 1;
}

static int reference_hash(const unsigned char header[80], unsigned char out[32])
{
    unsigned char first[32];
    return SHA256(header, 80, first) != NULL && SHA256(first, 32, out) != NULL;
}

static Mask ternary4(unsigned code, uint32_t high)
{
    Mask m = {(~high) & 0xfffffff0u, high & 0xfffffff0u};
    for (unsigned i = 0; i < 4; ++i) {
        unsigned digit = code % 3;
        code /= 3;
        if (digit == 0) m.z |= UINT32_C(1) << i;
        if (digit == 1) m.o |= UINT32_C(1) << i;
    }
    return m;
}

static int check_mask_operations(void)
{
    /* All 3^4 masks per input; exhaustive concretizations. The second pass
     * exercises modular overflow across the full 32-bit word boundary. */
    for (unsigned pass = 0; pass < 2; ++pass) {
        uint32_t high = pass ? 0xfffffff0u : 0;
        for (unsigned ca = 0; ca < 81; ++ca) {
            Mask a = ternary4(ca, high);
            for (unsigned cb = 0; cb < 81; ++cb) {
                Mask b = ternary4(cb, 0);
                Mask sum = madd(a, b), xr = mxor(a, b);
                Mask ch = mch(a, b, known(0xa5a5a5a5u));
                Mask mj = mmaj(a, b, known(0x5a5a5a5au));
                if ((sum.z & sum.o) || (xr.z & xr.o) ||
                    (ch.z & ch.o) || (mj.z & mj.o)) return 0;
                for (uint32_t xlow = 0; xlow < 16; ++xlow) {
                    uint32_t x = high | xlow;
                    if (!contains(a, x)) continue;
                    for (uint32_t y = 0; y < 16; ++y) {
                        if (!contains(b, y)) continue;
                        if (!contains(sum, x + y) || !contains(xr, x ^ y) ||
                            !contains(ch, (x & y) ^ ((~x) & 0xa5a5a5a5u)) ||
                            !contains(mj, (x & y) ^ (x & 0x5a5a5a5au) ^
                                          (y & 0x5a5a5a5au))) return 0;
                    }
                    if (!contains(mrotr(a, 7), rotr(x, 7)) ||
                        !contains(mshr(a, 3), x >> 3)) return 0;
                }
            }
        }
    }
    return 1;
}

int d1_selfcheck(void)
{
    static const char *headers[2] = {
        "01000000"
        "0000000000000000000000000000000000000000000000000000000000000000"
        "3ba3edfd7a7b12b27ac72c3e67768f617fc81bc3888a51323a9fb8aa4b1e5e4a"
        "29ab5f49ffff001d1dac2b7c",
        "01000000"
        "6fe28c0ab6f1b372c1a6a246ae63f74f931e8365e15a089c68d6190000000000"
        "982051fd1e4ba744bbbe680e1fee14677ba1a3c3540bf7b1cdb606e857233e0e"
        "61bc6649ffff001d01e36299"
    };
    static const char *display_hash[2] = {
        "000000000019d6689c085ae165831e934ff763ae46a2a6c172b3f1b60a8ce26f",
        "00000000839a8e6886ab5951d76f411475428afc90947ee320161bbf18eb6048"
    };
    static const uint32_t historical_nonce[2] = {2083236893u, 2573394689u};
    D1Context ctx;
    unsigned char header[80], raw[32], reference[32], expected[32];
    if (!check_mask_operations()) return 0;

    for (unsigned f = 0; f < 2; ++f) {
        if (!unhex(headers[f], header, sizeof header) ||
            !unhex(display_hash[f], expected, sizeof expected)) return 0;
        d1_prepare(&ctx, header);
        if (ctx.prefix.num != 0) return 0;
        d1_hash(&ctx, historical_nonce[f], raw);
        if (!reference_hash(header, reference) || memcmp(raw, reference, 32)) return 0;
        for (unsigned i = 0; i < 32; ++i) if (raw[i] != expected[31 - i]) return 0;
        if (!d1_target(raw)) return 0;
        Mask m;
        unsigned rounds;
        if (!gate_mask(&ctx, historical_nonce[f], 0, &m, &rounds) ||
            !is_known(m) || m.o != 0xa41f32e7u || rounds != 125 ||
            d1_mask_exclude(&ctx, historical_nonce[f], 0, NULL)) return 0;
    }

    /* Compare cached and independent one-shot hashing on 1,024 new nonces.
     * Singleton mask evaluation must be exact and reproduce digest word 7. */
    if (!unhex(headers[0], header, sizeof header)) return 0;
    d1_prepare(&ctx, header);
    for (uint32_t i = 0; i < 1024; ++i) {
        uint32_t n = i * 0x9e3779b9u + 0x7f4a7c15u;
        put_le32(header + 76, n);
        d1_hash(&ctx, n, raw);
        if (!reference_hash(header, reference) || memcmp(raw, reference, 32)) return 0;
        Mask m;
        unsigned rounds;
        if (!gate_mask(&ctx, n, 0, &m, &rounds) || !is_known(m) ||
            m.o + iv[7] != be32(raw + 28) || rounds != 125) return 0;
        int excluded = d1_mask_exclude(&ctx, n, 0, NULL);
        if (excluded != (be32(raw + 28) != 0)) return 0;
    }

    /* Exhaustive inclusion for small non-singleton cubes, followed by
     * bounded inclusion samples for the primary 16-free-bit and full cubes.
     * These tests do not establish universal correctness by themselves. */
    for (unsigned f = 1; f <= 10; ++f) {
        unsigned free_bits = f <= 8 ? f : (f == 9 ? 16 : 32);
        uint32_t low = free_bits == 32 ? UINT32_MAX :
                       ((UINT32_C(1) << free_bits) - 1u);
        uint32_t base = 0x8badf00du & ~low;
        Mask m;
        unsigned rounds;
        if (!gate_mask(&ctx, base, free_bits, &m, &rounds) ||
            (m.z & m.o) != 0 || rounds > 125) return 0;
        unsigned samples = free_bits <= 8 ? (1u << free_bits) : 64u;
        int excluded = d1_mask_exclude(&ctx, base, free_bits, NULL);
        for (unsigned i = 0; i < samples; ++i) {
            uint32_t offset = free_bits <= 8 ? (uint32_t)i :
                              ((uint32_t)i * 0x9e3779b9u & low);
            uint32_t n = base | offset;
            put_le32(header + 76, n);
            if (!reference_hash(header, raw)) return 0;
            uint32_t concrete_gate = be32(raw + 28) - iv[7];
            if (!contains(m, concrete_gate) || (excluded && d1_target(raw))) return 0;
        }
    }

    /* Exact comparison boundaries, without assuming any hash attains them. */
    memset(raw, 0, sizeof raw);
    raw[26] = 0xff; raw[27] = 0xff;
    if (!d1_target(raw)) return 0;
    raw[0] = 1;
    if (d1_target(raw)) return 0;
    raw[0] = 0; raw[26] = 0xfe;
    if (!d1_target(raw)) return 0;
    raw[31] = 1;
    if (d1_target(raw)) return 0;
    return 1;
}

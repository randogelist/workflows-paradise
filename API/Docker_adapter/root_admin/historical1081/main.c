#include "pr_rng.h"
#include "pr_sha.h"

#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define SCHEMA "prime-root-historical-v1"
#define SPACE (UINT64_C(1) << 32)
enum { FIRST_HEIGHT = 799937, ROWS = 64, MODULUS = 1081, ELIGIBLE = 32768 };
enum { OWN, SWAP, UNIFORM, ARMS };
enum { MAX_SLOTS = 1u << 22, PROPOSAL_LIMIT = 4096 };

typedef struct {
    unsigned height;
    char hash[65];
    unsigned char header[80], target[32];
    uint32_t excluded;
} Template;

typedef struct {
    uint64_t *slots;
    size_t cap, used;
} NonceSet;

typedef struct { uint32_t nonce; unsigned residue; } Probe;
typedef struct { uint64_t scored, k, hits, network_hits; } Arm;
typedef struct { int64_t k, hits; uint64_t k_sq, hits_sq; } Delta;
typedef struct {
    uint64_t n, blocks, first_queries, first_hits, first_network_hits, used_count;
    Arm arm[ARMS];
    Delta vs_swap, vs_uniform;
} Stats;

static uint32_t le32(const unsigned char *p)
{
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static void set_nonce(unsigned char *header, uint32_t n)
{
    for (unsigned i = 0; i < 4; ++i)
        header[76 + i] = (unsigned char)(n >> (8u * i));
}

static bool at_most(const unsigned char x[32], const unsigned char target[32])
{
    for (unsigned i = 32; i > 0; --i)
        if (x[i-1] != target[i-1]) return x[i-1] < target[i-1];
    return true;
}

static bool decode_target(uint32_t bits, unsigned char out[32])
{
    static const unsigned char pow_limit[32] = {[26] = 0xff, [27] = 0xff};
    unsigned exponent = bits >> 24;
    uint32_t mantissa = bits & UINT32_C(0x7fffff);
    memset(out, 0, 32);
    if (bits & UINT32_C(0x800000)) return false;
    if (exponent <= 3) {
        mantissa >>= 8u * (3u - exponent);
        exponent = 3;
    }
    if (!mantissa) return false;
    for (unsigned j = 0; j < 3; ++j) {
        unsigned char b = (unsigned char)(mantissa >> (8u * j));
        unsigned pos = exponent - 3u + j;
        if (pos < 32) out[pos] = b;
        else if (b != 0) return false;
    }
    return at_most(out, pow_limit);
}

static int hex_digit(char c)
{
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    return -1;
}

static bool hex_bytes(const char *text, unsigned char *out, unsigned count)
{
    for (unsigned i = 0; i < count; ++i) {
        int hi = hex_digit(text[2*i]), lo = hex_digit(text[2*i+1]);
        if (hi < 0 || lo < 0) return false;
        out[i] = (unsigned char)(16 * hi + lo);
    }
    return true;
}

static bool load_templates(Template rows[ROWS])
{
    FILE *f = fopen("headers.tsv", "rb");
    if (!f) return false;
    char line[256];
    bool ok = fgets(line, sizeof line, f) != NULL;
    if (ok) {
        line[strcspn(line, "\r\n")] = '\0';
        ok = strcmp(line, "height\tblock_hash\theader_hex") == 0;
    }
    unsigned char previous[32];
    for (unsigned i = 0; ok && i < ROWS; ++i) {
        Template *t = &rows[i];
        t->height = FIRST_HEIGHT + i;
        char height[8];
        int hlen = snprintf(height, sizeof height, "%u", t->height);
        if (fgets(line, sizeof line, f) == NULL) { ok = false; break; }
        line[strcspn(line, "\r\n")] = '\0';
        if (hlen != 6 || strlen(line) != 232 || memcmp(line, height, 6) != 0 ||
            line[6] != '\t' || line[71] != '\t') { ok = false; break; }
        memcpy(t->hash, line + 7, 64);
        t->hash[64] = '\0';
        unsigned char expected[32], raw[32];
        if (!hex_bytes(t->hash, expected, 32) || !hex_bytes(line + 72, t->header, 80) ||
            !decode_target(le32(t->header + 72), t->target)) { ok = false; break; }
        t->excluded = le32(t->header + 76);
        pr_sha256d80(t->header, raw);
        for (unsigned j = 0; j < 32; ++j)
            if (raw[j] != expected[31-j]) ok = false;
        if (!at_most(raw, t->target) || (i && memcmp(t->header + 4, previous, 32) != 0))
            ok = false;
        memcpy(previous, raw, 32);
    }
    if (ok && (fgetc(f) != EOF || ferror(f))) ok = false;
    if (fclose(f) != 0) ok = false;
    return ok;
}

static size_t slot_for(const NonceSet *s, uint32_t n)
{
    uint32_t x = n;
    x ^= x >> 16;
    x *= UINT32_C(0x7feb352d);
    x ^= x >> 15;
    x *= UINT32_C(0x846ca68b);
    x ^= x >> 16;
    size_t i = (size_t)x & (s->cap - 1);
    uint64_t key = (uint64_t)n + 1;
    while (s->slots[i] != 0 && s->slots[i] != key)
        i = (i + 1) & (s->cap - 1);
    return i;
}

static bool grow(NonceSet *s)
{
    if (s->cap >= MAX_SLOTS) return false;
    NonceSet new_set = {NULL, s->cap ? 2 * s->cap : 1024, s->used};
    new_set.slots = calloc(new_set.cap, sizeof *new_set.slots);
    if (!new_set.slots) return false;
    for (size_t i = 0; i < s->cap; ++i) {
        uint64_t key = s->slots[i];
        if (key)
            new_set.slots[slot_for(&new_set, (uint32_t)(key - 1))] = key;
    }
    free(s->slots);
    *s = new_set;
    return true;
}

/* A widened key reserves zero for empty and represents every 32-bit nonce. */
static int reserve(NonceSet *s, uint32_t n)
{
    if (!s->cap && !grow(s)) return -1;
    size_t i = slot_for(s, n);
    if (s->slots[i]) return 0;
    if (s->used >= s->cap - s->cap / 4) {
        if (!grow(s)) return -1;
        i = slot_for(s, n);
    }
    s->slots[i] = (uint64_t)n + 1;
    ++s->used;
    return 1;
}

/* residue == MODULUS samples the entire uint32 domain. Otherwise draw an
   absolute nonce in the given class, so ordinary signed differences do not
   wrap through 2^32. Rejection preserves uniformity among remaining nonces. */
static bool fresh(NonceSet *s, PrRng *rng, unsigned residue, uint32_t *out)
{
    uint64_t count = residue == MODULUS ? SPACE : 1 + (SPACE - 1 - residue) / MODULUS;
    for (unsigned attempt = 0; attempt < PROPOSAL_LIMIT; ++attempt) {
        uint64_t index = pr_below(rng, count);
        uint32_t n = (uint32_t)(residue == MODULUS ? index : residue + MODULUS * index);
        int result = reserve(s, n);
        if (result < 0) return false;
        if (result > 0) { *out = n; return true; }
    }
    return false;
}

static unsigned shifted_residue(const unsigned char digest[32])
{
    unsigned residue = 0;
    for (unsigned i = 32; i > 0; --i)
        residue = (256u * residue + digest[i-1]) % MODULUS;
    return (residue + MODULUS - 1u) % MODULUS;
}

static unsigned zeros_in_byte(unsigned char b)
{
    unsigned k = 8;
    for (unsigned u = b; u; u &= u - 1) --k;
    return k;
}

static void accumulate(Arm *dst, const Arm *src)
{
    dst->scored += src->scored;
    dst->k += src->k;
    dst->hits += src->hits;
    dst->network_hits += src->network_hits;
}

static void record_delta(Delta *d, const Arm *own, const Arm *other)
{
    int64_t k = (int64_t)own->k - (int64_t)other->k;
    int64_t hits = (int64_t)own->hits - (int64_t)other->hits;
    d->k += k;
    d->k_sq += (uint64_t)(k * k);
    d->hits += hits;
    d->hits_sq += (uint64_t)(hits * hits);
}

static bool run_template(const Template *t, Stats *s, NonceSet *used)
{
    static const unsigned order[ARMS] = {OWN, UNIFORM, SWAP};
    static const unsigned stream_for[ARMS] = {1, 3, 2};
    PrRng rng[4];
    for (unsigned i = 0; i < 4; ++i)
        pr_seed(&rng[i], ((uint64_t)t->height << 8) + i);
    if (reserve(used, t->excluded) != 1) return false;
    unsigned char header[80], digest[32];
    memcpy(header, t->header, sizeof header);
    while (s->n < ELIGIBLE) {
        Probe pair[2];
        for (unsigned i = 0; i < 2; ++i) {
            do {
                if (!fresh(used, &rng[0], MODULUS, &pair[i].nonce)) return false;
                set_nonce(header, pair[i].nonce);
                pr_sha256d80(header, digest);
                ++s->first_queries;
                s->first_hits += digest[31] == 0;
                s->first_network_hits += at_most(digest, t->target);
            } while ((digest[31] & 0xe0u) != 0x20u);
            pair[i].residue = shifted_residue(digest);
        }
        Arm block[ARMS] = {0};
        for (unsigned i = 0; i < 2; ++i) {
            for (unsigned j = 0; j < ARMS; ++j) {
                unsigned a = order[(s->n + i + j) % ARMS];
                unsigned residue = MODULUS;
                if (a != UNIFORM) {
                    unsigned r = a == OWN ? pair[i].residue : pair[1-i].residue;
                    residue = (unsigned)(((uint64_t)pair[i].nonce + r) % MODULUS);
                }
                uint32_t candidate;
                if (!fresh(used, &rng[stream_for[a]], residue, &candidate)) return false;
                set_nonce(header, candidate);
                pr_sha256d80(header, digest);
                ++block[a].scored;
                block[a].k += zeros_in_byte(digest[31]);
                block[a].hits += digest[31] == 0;
                block[a].network_hits += at_most(digest, t->target);
            }
        }
        for (unsigned a = 0; a < ARMS; ++a) accumulate(&s->arm[a], &block[a]);
        record_delta(&s->vs_swap, &block[OWN], &block[SWAP]);
        record_delta(&s->vs_uniform, &block[OWN], &block[UNIFORM]);
        s->n += 2;
        ++s->blocks;
    }
    s->used_count = used->used;
    return true;
}

static bool valid_delta(const Stats *s, const Delta *d, unsigned other)
{
    int64_t k = (int64_t)s->arm[OWN].k - (int64_t)s->arm[other].k;
    int64_t hits = (int64_t)s->arm[OWN].hits - (int64_t)s->arm[other].hits;
    return d->k == k && d->hits == hits &&
           d->k_sq <= 256u * s->blocks && d->hits_sq <= 4u * s->blocks &&
           (uint64_t)(k * k) <= s->blocks * d->k_sq &&
           (uint64_t)(hits * hits) <= s->blocks * d->hits_sq;
}

static bool valid_stats(const Stats *s)
{
    if (s->n != ELIGIBLE || 2 * s->blocks != s->n ||
        s->used_count != 1 + s->first_queries + ARMS * s->n ||
        s->first_network_hits > s->first_hits || s->first_hits + s->n > s->first_queries)
        return false;
    for (unsigned a = 0; a < ARMS; ++a) {
        const Arm *arm = &s->arm[a];
        if (arm->scored != s->n || arm->hits > s->n || arm->network_hits > arm->hits ||
            arm->k < 8u * arm->hits || arm->k > 7u * s->n + arm->hits)
            return false;
    }
    return valid_delta(s, &s->vs_swap, SWAP) && valid_delta(s, &s->vs_uniform, UNIFORM);
}

static bool check(void)
{
    if (!pr_rng_check() || !pr_sha_check()) return false;
    unsigned char t[32], sample[32] = {0};
    if (!decode_target(UINT32_C(0x1d00ffff), t) || t[26] != 0xff || t[27] != 0xff ||
        !at_most(t, t) || !at_most(sample, t)) return false;
    sample[28] = 1;
    if (at_most(sample, t) || decode_target(UINT32_C(0x1d80ffff), t) ||
        decode_target(0, t) || decode_target(UINT32_C(0x23000001), t) ||
        !decode_target(UINT32_C(0x02010000), t) || t[1] != 1 || t[0] != 0)
        return false;
    memset(sample, 0, sizeof sample);
    if (shifted_residue(sample) != MODULUS - 1) return false;
    sample[1] = 1;
    if (shifted_residue(sample) != 255) return false;
    for (unsigned b = 0; b < 256; ++b) {
        unsigned total = 0;
        for (unsigned j = 0; j < 8; ++j) total += (b & (1u << j)) == 0;
        if (zeros_in_byte((unsigned char)b) != total) return false;
    }
    NonceSet used = {0};
    bool ok = reserve(&used, UINT32_MAX) == 1 && reserve(&used, UINT32_MAX) == 0;
    for (unsigned i = 0; ok && i < 2000; ++i) ok = reserve(&used, i) == 1;
    if (ok) ok = reserve(&used, 0) == 0 && reserve(&used, UINT32_MAX) == 0 && used.used == 2001;
    free(used.slots);
    return ok;
}

static void print_delta(const Delta *d)
{
    printf("{\"sum_k\":%" PRId64 ",\"sum_k_sq\":%" PRIu64
           ",\"sum_hits\":%" PRId64 ",\"sum_hits_sq\":%" PRIu64 "}",
           d->k, d->k_sq, d->hits, d->hits_sq);
}

static void print_row(const Template *t, const Stats *s)
{
    static const char *const names[ARMS] = {"own", "swap", "uniform"};
    uint64_t followups = ARMS * s->n;
    printf("{\"height\":%u,\"block_hash\":\"%s\",\"excluded_nonce\":%" PRIu32
           ",\"used_count\":%" PRIu64 ",\"n\":%" PRIu64 ",\"blocks\":%" PRIu64
           ",\"first_queries\":%" PRIu64 ",\"first_hits\":%" PRIu64
           ",\"first_network_hits\":%" PRIu64 ",\"unique_followups\":%" PRIu64
           ",\"physical_sha256d\":%" PRIu64 ",\"arms\":{",
           t->height, t->hash, t->excluded, s->used_count, s->n, s->blocks,
           s->first_queries, s->first_hits, s->first_network_hits,
           followups, s->first_queries + followups);
    for (unsigned a = 0; a < ARMS; ++a) {
        const Arm *arm = &s->arm[a];
        printf("%s\"%s\":{\"scored\":%" PRIu64 ",\"sum_k\":%" PRIu64
               ",\"hits\":%" PRIu64 ",\"network_hits\":%" PRIu64 "}",
               a ? "," : "", names[a], arm->scored, arm->k, arm->hits, arm->network_hits);
    }
    printf("},\"blocks_delta\":{\"own_minus_swap\":");
    print_delta(&s->vs_swap);
    printf(",\"own_minus_uniform\":");
    print_delta(&s->vs_uniform);
    printf("}}");
}

int main(int argc, char **argv)
{
    bool check_only = argc == 2 && strcmp(argv[1], "--check") == 0;
    bool stage_requested = argc == 3 && strcmp(argv[1], "--stage") == 0 &&
                           (strcmp(argv[2], "1") == 0 || strcmp(argv[2], "2") == 0);
    if (!check_only && !stage_requested) {
        fprintf(stderr, "Usage: %s --check | --stage 1 | --stage 2\n", argv[0]);
        return 2;
    }
    if (!check()) { fputs("Historical replay preflight failed.\n", stderr); return 1; }
    if (check_only) { puts("{\"schema\":\"" SCHEMA "\",\"check\":\"pass\"}"); return 0; }
    unsigned stage = (unsigned)(argv[2][0] - '0');
    Template rows[ROWS];
    if (!load_templates(rows)) { fputs("Invalid historical TSV fixture.\n", stderr); return 1; }
    Stats results[ROWS / 2] = {0};
    for (unsigned j = 0; j < ROWS / 2; ++j) {
        const Template *t = &rows[2 * j + stage - 1];
        NonceSet used = {0};
        bool complete = run_template(t, &results[j], &used);
        free(used.slots);
        if (!complete || !valid_stats(&results[j])) {
            fprintf(stderr, "Replay interrupted or count invariant failed at height %u.\n", t->height);
            return 1;
        }
    }
    printf("{\"schema\":\"" SCHEMA "\",\"stage\":%u,\"headers\":[", stage);
    for (unsigned j = 0; j < ROWS / 2; ++j) {
        if (j) putchar(',');
        print_row(&rows[2 * j + stage - 1], &results[j]);
    }
    puts("]}");
    return 0;
}

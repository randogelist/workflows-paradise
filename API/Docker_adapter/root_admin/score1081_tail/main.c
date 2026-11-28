#include "pr_rng.h"
#include "pr_sha.h"

#include <inttypes.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define SPACE (UINT64_C(1) << 32)
#define MODULUS 1081u
#define ELIGIBLE (UINT32_C(1) << 20)

static const char tag[] = "prime-root-score-v2";
static const uint64_t seeds[] = {UINT64_C(0xc0111747), UINT64_C(0xd0111747)};
_Static_assert(sizeof tag - 1 <= 32, "header tag exceeds field");

enum { OWN, SWAP, UNIFORM, ARM_COUNT };
static const char *const arm_name[] = {"own", "swap", "uniform"};

typedef struct {
    unsigned char header[80];
    uint32_t nonce;
    unsigned residue;
} Trial;

typedef struct {
    unsigned k;
    unsigned hit, hit12, hit16;
} Score;

typedef struct {
    uint64_t sum_k, hits, hits12, hits16;
} Arm;

typedef struct {
    int64_t sum_k, sum_hits;
    uint64_t sum_k_sq, sum_hits_sq;
    int64_t sum_hits12, sum_hits16;
    uint64_t sum_hits12_sq, sum_hits16_sq;
} Delta;

typedef struct {
    uint64_t n, blocks, first_queries, first_hits, unique_followups;
    uint64_t first_hits12, first_hits16;
    Arm arm[ARM_COUNT];
    Delta vs_swap, vs_uniform;
} Stage;

static void put_le(unsigned char *out, uint64_t value, unsigned width)
{
    for (unsigned i = 0; i < width; ++i) {
        out[i] = (unsigned char)value;
        value >>= 8;
    }
}

static void prepare(Trial *t, unsigned stage, uint64_t number, PrRng *templates, PrRng *nonces)
{
    memset(t->header, 0, sizeof t->header);
    put_le(t->header, 1, 4);
    memcpy(t->header + 4, tag, sizeof tag - 1);
    t->header[36] = (unsigned char)stage;
    put_le(t->header + 37, number, 8);
    pr_bytes184(templates, t->header + 45);
    put_le(t->header + 68, UINT32_C(1231006505), 4);
    put_le(t->header + 72, UINT32_C(0x1d00ffff), 4);
    t->nonce = (uint32_t)pr_below(nonces, SPACE);
    put_le(t->header + 76, t->nonce, 4);
}

static unsigned residue_from_digest(const unsigned char hash[32])
{
    unsigned r = 0;
    for (unsigned i = 32; i > 0; --i)
        r = (256u * r + hash[i - 1]) % MODULUS;
    return (r + MODULUS - 1) % MODULUS;
}

static uint32_t fresh_residue(uint32_t n, unsigned residue, PrRng *rng)
{
    /* Nonwrapping ordinary integer displacement, as in the first pilot. */
    uint64_t first = ((uint64_t)n + residue) % MODULUS;
    uint64_t count = 1 + (SPACE - 1 - first) / MODULUS;
    uint64_t index = pr_below(rng, count - (residue == 0));
    if (residue == 0 && index >= (n - first) / MODULUS)
        ++index;
    return (uint32_t)(first + MODULUS * index);
}

static Score score_bytes(unsigned char top, unsigned char next)
{
    unsigned k = 8;
    for (unsigned v = top; v != 0; v &= v - 1)
        --k;
    return (Score){k, top == 0, top == 0 && (next & 0xf0u) == 0,
                   top == 0 && next == 0};
}

static Score score_nonce(Trial *t, uint32_t n)
{
    unsigned char digest[32];
    put_le(t->header + 76, n, 4);
    pr_sha256d80(t->header, digest);
    return score_bytes(digest[31], digest[30]);
}

static void record_hit_delta(int64_t *sum, uint64_t *sum_sq,
                             uint64_t own_hits, uint64_t control_hits)
{
    int64_t hits = (int64_t)own_hits - (int64_t)control_hits;
    *sum += hits;
    *sum_sq += (uint64_t)(hits * hits);
}

static void record_delta(Delta *d, const Arm *own, const Arm *control)
{
    int64_t k = (int64_t)own->sum_k - (int64_t)control->sum_k;
    d->sum_k += k;
    d->sum_k_sq += (uint64_t)(k * k);
    record_hit_delta(&d->sum_hits, &d->sum_hits_sq, own->hits, control->hits);
    record_hit_delta(&d->sum_hits12, &d->sum_hits12_sq, own->hits12, control->hits12);
    record_hit_delta(&d->sum_hits16, &d->sum_hits16_sq, own->hits16, control->hits16);
}

static void run_stage(Stage *s, unsigned stage, uint64_t seed)
{
    PrRng streams[5];
    for (unsigned i = 0; i < 5; ++i)
        pr_seed(&streams[i], (seed << 8) + i);
    while (s->n < ELIGIBLE) {
        Trial pair[2];
        for (unsigned i = 0; i < 2; ++i) {
            unsigned char digest[32];
            do {
                prepare(&pair[i], stage, s->first_queries++, &streams[0], &streams[1]);
                pr_sha256d80(pair[i].header, digest);
                Score first = score_bytes(digest[31], digest[30]);
                s->first_hits += first.hit;
                s->first_hits12 += first.hit12;
                s->first_hits16 += first.hit16;
            } while ((digest[31] & 0xe0u) != 0x20u);
            pair[i].residue = residue_from_digest(digest);
        }
        Arm block[ARM_COUNT] = {0};
        for (unsigned i = 0; i < 2; ++i) {
            Trial *t = &pair[i];
            uint32_t m = fresh_residue(t->nonce, t->residue, &streams[2]);
            uint64_t k = pr_below(&streams[3], SPACE - 1);
            uint32_t u = (uint32_t)(k + (k >= t->nonce));
            uint32_t other = fresh_residue(t->nonce, pair[1-i].residue, &streams[4]);
            Score score[ARM_COUNT];
            score[OWN] = score_nonce(t, m);
            score[UNIFORM] = u == m ? score[OWN] : score_nonce(t, u);
            score[SWAP] = other == m ? score[OWN] :
                          other == u ? score[UNIFORM] : score_nonce(t, other);
            s->unique_followups += 1u + (u != m) + (other != m && other != u);
            for (unsigned a = 0; a < ARM_COUNT; ++a) {
                block[a].sum_k += score[a].k;
                block[a].hits += score[a].hit;
                block[a].hits12 += score[a].hit12;
                block[a].hits16 += score[a].hit16;
            }
        }
        for (unsigned a = 0; a < ARM_COUNT; ++a) {
            s->arm[a].sum_k += block[a].sum_k;
            s->arm[a].hits += block[a].hits;
            s->arm[a].hits12 += block[a].hits12;
            s->arm[a].hits16 += block[a].hits16;
        }
        record_delta(&s->vs_swap, &block[OWN], &block[SWAP]);
        record_delta(&s->vs_uniform, &block[OWN], &block[UNIFORM]);
        s->n += 2;
        ++s->blocks;
    }
}

static bool valid_hit_delta(uint64_t blocks, uint64_t own_hits, uint64_t control_hits,
                            int64_t sum, uint64_t sum_sq)
{
    int64_t hits = (int64_t)own_hits - (int64_t)control_hits;
    return sum == hits && sum_sq <= 4u * blocks &&
           (uint64_t)(hits * hits) <= blocks * sum_sq;
}

static bool valid_delta(const Stage *s, unsigned control, const Delta *d)
{
    const Arm *own = &s->arm[OWN], *other = &s->arm[control];
    int64_t k = (int64_t)own->sum_k - (int64_t)other->sum_k;
    return k == d->sum_k && d->sum_k_sq <= 256u * s->blocks &&
           (uint64_t)(k * k) <= s->blocks * d->sum_k_sq &&
           valid_hit_delta(s->blocks, own->hits, other->hits, d->sum_hits, d->sum_hits_sq) &&
           valid_hit_delta(s->blocks, own->hits12, other->hits12, d->sum_hits12, d->sum_hits12_sq) &&
           valid_hit_delta(s->blocks, own->hits16, other->hits16, d->sum_hits16, d->sum_hits16_sq);
}

static bool valid_stage(const Stage *s)
{
    if (s->n != ELIGIBLE || s->n != 2 * s->blocks ||
        s->first_hits16 > s->first_hits12 || s->first_hits12 > s->first_hits ||
        s->first_hits > s->first_queries || s->first_queries - s->first_hits < s->n ||
        s->unique_followups < s->n || s->unique_followups > ARM_COUNT * s->n)
        return false;
    for (unsigned a = 0; a < ARM_COUNT; ++a) {
        const Arm *arm = &s->arm[a];
        if (arm->hits16 > arm->hits12 || arm->hits12 > arm->hits ||
            arm->hits > s->n || arm->sum_k < 8u * arm->hits ||
            arm->sum_k > 7u * s->n + arm->hits)
            return false;
    }
    return valid_delta(s, SWAP, &s->vs_swap) && valid_delta(s, UNIFORM, &s->vs_uniform);
}

static bool check(void)
{
    if (!pr_sha_check() || !pr_rng_check())
        return false;
    static const unsigned hist_expected[9] = {1, 8, 28, 56, 70, 56, 28, 8, 1};
    unsigned hist[9] = {0};
    for (unsigned b = 0; b < 256; ++b) {
        Score score = score_bytes((unsigned char)b, 0);
        unsigned zeros = 0;
        for (unsigned bit = 0; bit < 8; ++bit)
            zeros += (b & (1u << bit)) == 0;
        if (score.k != zeros || score.hit != (b == 0) || score.hit != (score.k == 8))
            return false;
        ++hist[score.k];
    }
    for (unsigned i = 0; i < 9; ++i)
        if (hist[i] != hist_expected[i]) return false;
    /* Compare every two-byte prefix with the numeric target, including both boundaries. */
    for (unsigned prefix = 0; prefix < 65536u; ++prefix) {
        Score score = score_bytes((unsigned char)(prefix >> 8), (unsigned char)prefix);
        if (score.hit != (prefix < 256u) || score.hit12 != (prefix < 16u) ||
            score.hit16 != (prefix == 0))
            return false;
    }
    unsigned char digest[32] = {0};
    if (residue_from_digest(digest) != MODULUS - 1) return false;
    digest[1] = 1;
    if (residue_from_digest(digest) != 255) return false;
    PrRng rng;
    pr_seed(&rng, 1081);
    const uint32_t edges[] = {0, 1081, UINT32_MAX};
    for (unsigned j = 0; j < sizeof edges / sizeof edges[0]; ++j) {
        uint32_t n = edges[j];
        for (unsigned r = 0; r < MODULUS; ++r) {
            uint32_t m = fresh_residue(n, r, &rng);
            if (n == m || ((uint64_t)m + MODULUS - (n % MODULUS)) % MODULUS != r)
                return false;
        }
    }
    Arm a = {15, 1, 1, 1}, b = {7, 0, 0, 0}, c = {16, 2, 2, 0};
    Delta d = {0};
    record_delta(&d, &a, &b);
    record_delta(&d, &a, &c);
    return d.sum_k == 7 && d.sum_k_sq == 65 && d.sum_hits == 0 && d.sum_hits_sq == 2 &&
           d.sum_hits12 == 0 && d.sum_hits12_sq == 2 &&
           d.sum_hits16 == 2 && d.sum_hits16_sq == 2;
}

static void print_delta(const Delta *d)
{
    printf("{\"sum_k\":%" PRId64 ",\"sum_k_sq\":%" PRIu64
           ",\"sum_hits\":%" PRId64 ",\"sum_hits_sq\":%" PRIu64
           ",\"sum_hits12\":%" PRId64 ",\"sum_hits12_sq\":%" PRIu64
           ",\"sum_hits16\":%" PRId64 ",\"sum_hits16_sq\":%" PRIu64 "}",
           d->sum_k, d->sum_k_sq, d->sum_hits, d->sum_hits_sq,
           d->sum_hits12, d->sum_hits12_sq, d->sum_hits16, d->sum_hits16_sq);
}

static void print_stage(const Stage *s, unsigned stage, uint64_t seed)
{
    printf("{\"stage\":%u,\"seed\":%" PRIu64 ",\"n\":%" PRIu64 ",\"blocks\":%" PRIu64
           ",\"first_queries\":%" PRIu64 ",\"first_hits\":%" PRIu64
           ",\"first_hits12\":%" PRIu64 ",\"first_hits16\":%" PRIu64
           ",\"logical_hashes_per_arm\":%" PRIu64 ",\"unique_followups\":%" PRIu64
           ",\"physical_sha256d\":%" PRIu64 ",\"arms\":{",
           stage, seed, s->n, s->blocks, s->first_queries, s->first_hits,
           s->first_hits12, s->first_hits16,
           s->first_queries + s->n, s->unique_followups, s->first_queries + s->unique_followups);
    for (unsigned a = 0; a < ARM_COUNT; ++a)
        printf("%s\"%s\":{\"sum_k\":%" PRIu64 ",\"hits\":%" PRIu64
               ",\"hits12\":%" PRIu64 ",\"hits16\":%" PRIu64 "}",
               a ? "," : "", arm_name[a], s->arm[a].sum_k, s->arm[a].hits,
               s->arm[a].hits12, s->arm[a].hits16);
    printf("},\"blocks_delta\":{\"own_minus_swap\":");
    print_delta(&s->vs_swap);
    printf(",\"own_minus_uniform\":");
    print_delta(&s->vs_uniform);
    printf("}}");
}

int main(int argc, char **argv)
{
    bool check_only = argc == 2 && strcmp(argv[1], "--check") == 0;
    bool run_all = argc == 2 && strcmp(argv[1], "--run") == 0;
    bool single = argc == 3 && strcmp(argv[1], "--stage") == 0 &&
                  (strcmp(argv[2], "1") == 0 || strcmp(argv[2], "2") == 0);
    if (!check_only && !run_all && !single) {
        fprintf(stderr, "Usage: %s --check | --run | --stage 1 | --stage 2\n", argv[0]);
        return 2;
    }
    if (!check()) {
        fputs("Preflight failed.\n", stderr);
        return 1;
    }
    if (check_only) {
        printf("{\"schema\":\"%s\",\"check\":\"pass\"}\n", tag);
        return 0;
    }
    Stage result[2] = {0};
    unsigned begin = single && argv[2][0] == '2' ? 1u : 0u;
    unsigned end = single ? begin + 1u : 2u;
    for (unsigned i = begin; i < end; ++i) {
        run_stage(&result[i], i + 1, seeds[i]);
        if (!valid_stage(&result[i])) {
            fprintf(stderr, "Stage %u count invariant failed.\n", i + 1);
            return 1;
        }
    }
    printf("{\"schema\":\"%s\",\"stages\":[", tag);
    for (unsigned i = begin; i < end; ++i) {
        if (i != begin) putchar(',');
        print_stage(&result[i], i + 1, seeds[i]);
    }
    puts("]}");
    return 0;
}

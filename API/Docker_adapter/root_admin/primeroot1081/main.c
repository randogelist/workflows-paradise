#include "pr_rng.h"
#include "pr_sha.h"
#include "pr_test.h"

#include <inttypes.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define SPACE (UINT64_C(1) << 32)
#define MODULUS 1081u
#define ELIGIBLE (1u << 19)
static const uint64_t seeds[] = {UINT64_C(0xa0111747), UINT64_C(0xb0111747)};

typedef struct {
    unsigned char header[80];
    uint32_t nonce;
    unsigned residue;
} Trial;

typedef struct {
    uint32_t rule_only, control_only, both;
} Counts;

static void put_le(unsigned char *out, uint64_t value, unsigned width)
{
    for (unsigned i = 0; i < width; ++i) {
        out[i] = (unsigned char)value;
        value >>= 8;
    }
}

static void prepare(Trial *t, unsigned stage, uint64_t number, PrRng *templates, PrRng *nonces)
{
    memset(t->header, 0, sizeof(t->header));
    put_le(t->header, 1, 4);
    static const char tag[] = "prime-root-1081-v1";
    memcpy(t->header + 4, tag, sizeof(tag) - 1);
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
    /* Bitcoin compares a little-endian uint256. */
    for (unsigned i = 32; i > 0; --i)
        r = (256u * r + hash[i - 1]) % MODULUS;
    return (r + MODULUS - 1) % MODULUS;
}

static uint32_t fresh_residue(uint32_t n, unsigned residue, PrRng *rng)
{
    /* Ordinary subtraction m-n modulo 1081, with endpoints in [0,2^32). */
    uint64_t first = ((uint64_t)n + residue) % MODULUS;
    uint64_t count = 1 + (SPACE - 1 - first) / MODULUS;
    uint64_t index = pr_below(rng, count - (residue == 0));
    if (residue == 0 && index >= (n - first) / MODULUS)
        ++index;
    return (uint32_t)(first + MODULUS * index);
}

static bool hit(Trial *t, uint32_t n)
{
    unsigned char digest[32];
    put_le(t->header + 76, n, 4);
    pr_sha256d80(t->header, digest);
    return digest[31] == 0;
}

static void record(Counts *c, bool x, bool y)
{
    if (x && y)
        ++c->both;
    else if (x)
        ++c->rule_only;
    else if (y)
        ++c->control_only;
}

static bool check(void)
{
    /* First synthetic input in each Python stage, computed independently. */
    static const uint32_t first_nonce[] = {UINT32_C(2402217387), UINT32_C(1641606245)};
    static const unsigned first_residue[] = {435, 123};
    static const unsigned char expected[2][32] = {
        {0x88,0x39,0x16,0x25,0x1d,0xa1,0x40,0x7f,0x59,0x12,0x0b,0xa2,0xaf,0xfe,0xef,0x7c,
         0x81,0xf4,0xca,0xce,0x90,0x68,0xbc,0x80,0x79,0x47,0xde,0x51,0x19,0xcf,0x4b,0x4d},
        {0xde,0x2f,0xcf,0xdf,0x0f,0x1c,0x10,0x8c,0x4c,0x31,0x7e,0x32,0xe5,0x02,0x25,0xf9,
         0x45,0x5e,0xed,0xc9,0xd4,0xa8,0x8a,0xe6,0x25,0xb7,0x1d,0xda,0x58,0x66,0x68,0xef}
    };
    if (!pr_sha_check() || !pr_rng_check() || !pr_stats_check())
        return false;
    for (unsigned i = 0; i < 2; ++i) {
        PrRng templates, nonces;
        Trial t;
        unsigned char digest[32];
        pr_seed(&templates, seeds[i] << 8);
        pr_seed(&nonces, (seeds[i] << 8) + 1);
        prepare(&t, i + 1, 0, &templates, &nonces);
        pr_sha256d80(t.header, digest);
        if (t.nonce != first_nonce[i] || memcmp(digest, expected[i], 32) != 0
            || residue_from_digest(digest) != first_residue[i])
            return false;
        for (unsigned r = 0; r < MODULUS; ++r) {
            const uint32_t edges[] = {0, UINT32_MAX, t.nonce};
            for (unsigned j = 0; j < 3; ++j) {
                uint32_t n = edges[j], m = fresh_residue(n, r, &nonces);
                if (n == m || ((uint64_t)m + MODULUS - (n % MODULUS)) % MODULUS != r)
                    return false;
            }
        }
    }
    return true;
}

static bool run_stage(unsigned stage, uint64_t seed)
{
    PrRng streams[5];
    for (unsigned i = 0; i < 5; ++i)
        pr_seed(&streams[i], (seed << 8) + i);
    Counts ordinary = {0}, swapped = {0};
    uint64_t cases = 0, first_hits = 0, unique_followups = 0;
    for (uint32_t eligible = 0; eligible < ELIGIBLE; eligible += 2) {
        Trial pair[2];
        unsigned char digest[32];
        for (unsigned i = 0; i < 2; ++i) {
            do {
                prepare(&pair[i], stage, cases++, &streams[0], &streams[1]);
                pr_sha256d80(pair[i].header, digest);
                first_hits += digest[31] == 0;
            } while ((digest[31] & 0xe0u) != 0x20u);
            pair[i].residue = residue_from_digest(digest);
        }
        for (unsigned i = 0; i < 2; ++i) {
            Trial *t = &pair[i];
            uint32_t m = fresh_residue(t->nonce, t->residue, &streams[2]);
            uint64_t k = pr_below(&streams[3], SPACE - 1);
            uint32_t u = (uint32_t)(k + (k >= t->nonce));
            uint32_t s = fresh_residue(t->nonce, pair[1-i].residue, &streams[4]);
            bool mhit = hit(t, m);
            bool uhit = u == m ? mhit : hit(t, u);
            bool shit = s == m ? mhit : (s == u ? uhit : hit(t, s));
            unique_followups += 1u + (u != m) + (s != m && s != u);
            record(&ordinary, mhit, uhit);
            record(&swapped, mhit, shit);
        }
    }
    printf("stage=%u first_queries=%" PRIu64 " first_hits=%" PRIu64
           " eligible=%u logical_hashes_per_arm=%" PRIu64 " unique_hashes=%" PRIu64 "\n",
           stage, cases, first_hits, ELIGIBLE, cases + ELIGIBLE, cases + unique_followups);
    bool primary = pr_report("feedback_vs_uniform", ELIGIBLE, ordinary.rule_only,
                             ordinary.control_only, ordinary.both);
    bool specificity = pr_report("feedback_vs_swapped", ELIGIBLE, swapped.rule_only,
                                 swapped.control_only, swapped.both);
    return primary && specificity;
}

int main(int argc, char **argv)
{
    if (argc != 2 || (strcmp(argv[1], "--check") != 0 && strcmp(argv[1], "--run") != 0)) {
        fprintf(stderr, "Usage: %s --check | --run\n", argv[0]);
        return 2;
    }
    if (!check()) {
        fprintf(stderr, "Preflight failed; experiment stopped.\n");
        return 1;
    }
    puts("Preflight passed.");
    if (strcmp(argv[1], "--check") == 0)
        return 0;
    bool first = run_stage(1, seeds[0]);
    bool second = run_stage(2, seeds[1]);
    printf("replication_criterion=%s\n", first && second ? "met" : "not_met");
    return 0;
}

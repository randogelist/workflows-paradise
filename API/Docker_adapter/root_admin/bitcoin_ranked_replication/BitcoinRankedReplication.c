/*
 * Frozen ranked V2 paired replication. Compile on Netcup:
 * cc -std=c11 -O3 -Wall -Wextra -Wpedantic BitcoinRankedReplication.c -o replication -lcrypto
 * ./replication check
 * ./replication shard N   (0 <= N < 4; 2^24 eligible headers per shard)
 *
 * On consecutive pairs of independently generated eligible templates A, B,
 * evaluate the frozen two-bit nonce and the other template's proposed nonce.
 * Eight independently sampled uniform controls per header share the same nine
 * failed probes. Controls are distinct, and may coincide with either candidate.
 * Pair scores x and y are summed at pair level to preserve crossed dependence.
 */
#include <stdbool.h>
#include <stdint.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define OPENSSL_API_COMPAT 0x10101000L
#include <openssl/sha.h>

enum { MT_N = 624, MT_M = 397, NPROBES = 9, NCONTROLS = 8,
       CACHE_MAX = NPROBES + 2 + NCONTROLS, PAIR_COUNT = 1 << 23 };
static const uint32_t probes[NPROBES] = {0,1,2,4,8,16,32,64,128};
static const uint64_t seed_base = UINT64_C(0x52504c0000000000);

static void require(bool ok, const char *message) {
    if (!ok) {
        fprintf(stderr, "%s\n", message);
        exit(EXIT_FAILURE);
    }
}

typedef struct { uint32_t word[MT_N]; unsigned pos; } Random;
static void seed_words(Random *rng, const uint32_t *key, size_t len) {
    while (len > 1 && key[len - 1] == 0) --len;
    uint32_t *w = rng->word;
    w[0] = UINT32_C(19650218);
    for (unsigned i = 1; i < MT_N; ++i)
        w[i] = UINT32_C(1812433253) * (w[i-1] ^ (w[i-1] >> 30)) + i;
    unsigned i = 1;
    size_t j = 0;
    for (size_t k = (len > MT_N ? len : MT_N); k; --k) {
        w[i] = (w[i] ^ ((w[i-1] ^ (w[i-1] >> 30)) * UINT32_C(1664525)))
             + key[j] + (uint32_t)j;
        if (++i == MT_N) { w[0] = w[MT_N-1]; i = 1; }
        if (++j == len) j = 0;
    }
    for (unsigned k = 1; k < MT_N; ++k) {
        w[i] = (w[i] ^ ((w[i-1] ^ (w[i-1] >> 30)) * UINT32_C(1566083941))) - i;
        if (++i == MT_N) { w[0] = w[MT_N-1]; i = 1; }
    }
    w[0] = UINT32_C(0x80000000);
    rng->pos = MT_N;
}

static uint32_t random32(Random *rng) {
    uint32_t *w = rng->word;
    if (rng->pos == MT_N) {
        for (unsigned i = 0; i < MT_N; ++i) {
            uint32_t x = (w[i] & UINT32_C(0x80000000))
                       | (w[(i+1) % MT_N] & UINT32_C(0x7fffffff));
            w[i] = w[(i+MT_M) % MT_N] ^ (x >> 1)
                 ^ ((x & 1) ? UINT32_C(0x9908b0df) : 0);
        }
        rng->pos = 0;
    }
    uint32_t x = w[rng->pos++];
    x ^= x >> 11;
    x ^= (x << 7) & UINT32_C(0x9d2c5680);
    x ^= (x << 15) & UINT32_C(0xefc60000);
    return x ^ (x >> 18);
}

static void seed_rng(Random *rng, uint64_t seed) {
    const uint32_t key[] = {(uint32_t)seed, (uint32_t)(seed >> 32)};
    seed_words(rng, key, 2);
}

static bool contains(const uint32_t *values, size_t n, uint32_t v) {
    for (size_t i = 0; i < n; ++i) if (values[i] == v) return true;
    return false;
}
static bool control_available(const uint32_t existing[NCONTROLS], unsigned count, uint32_t candidate) {
    return !contains(probes, NPROBES, candidate) && !contains(existing, count, candidate);
}

static void sample_controls(Random *rng, uint32_t out[NCONTROLS]) {
    for (unsigned i = 0; i < NCONTROLS; ++i) {
        uint32_t candidate;
        do { candidate = random32(rng); } while (!control_available(out, i, candidate));
        out[i] = candidate;
    }
}

typedef struct { unsigned char b[32]; } Digest;
static void put_le32(unsigned char *p, uint32_t v) {
    for (unsigned i = 0; i < 4; ++i) p[i] = (unsigned char)(v >> (8*i));
}
static void make_header(unsigned char header[80], Random *jobs) {
    memset(header, 0, 80);
    put_le32(header, 1);
    for (unsigned i = 0; i < 8; ++i) put_le32(header + 36 + 4*i, random32(jobs));
    put_le32(header + 68, UINT32_C(1231006505));
    put_le32(header + 72, UINT32_C(0x1d00ffff));
}
static void double_sha(const unsigned char header[80], Digest *out) {
    unsigned char first[SHA256_DIGEST_LENGTH];
    require(SHA256(header, 80, first) && SHA256(first, sizeof first, out->b),
            "OpenSSL SHA-256 failed");
}
/* Numeric Bitcoin digests use byte 31 as the most significant byte. */
static int compare_bytes(const unsigned char *a, const unsigned char *b, unsigned n) {
    while (n) {
        --n;
        if (a[n] != b[n]) return (int)a[n] - (int)b[n];
    }
    return 0;
}
static void sum257(const Digest *a, const Digest *b, unsigned char out[33]) {
    unsigned carry = 0;
    for (unsigned i = 0; i < 32; ++i) {
        unsigned t = a->b[i] + b->b[i] + carry;
        out[i] = (unsigned char)t;
        carry = t >> 8;
    }
    out[32] = (unsigned char)carry;
}
typedef struct { uint32_t nonce; bool additive; } Ranking;
static Ranking rank_pair(const Digest values[NPROBES], const Digest *target) {
    unsigned first = 1, second = 2;
    if (compare_bytes(values[second].b, values[first].b, 32) < 0) {
        first = 2; second = 1;
    }
    /* Scanning ascending nonce and using strict < preserves the reference ties. */
    for (unsigned i = 3; i < NPROBES; ++i) {
        if (compare_bytes(values[i].b, values[first].b, 32) < 0) {
            second = first; first = i;
        } else if (compare_bytes(values[i].b, values[second].b, 32) < 0) {
            second = i;
        }
    }
    unsigned char lhs[33], rhs[33];
    sum257(&values[first], &values[second], lhs);
    sum257(&values[0], target, rhs);
    return (Ranking){probes[first] | probes[second], compare_bytes(lhs, rhs, 33) <= 0};
}

typedef struct {
    unsigned char header[80];
    SHA256_CTX prefix;
    unsigned count;
    uint32_t nonces[CACHE_MAX];
    Digest values[CACHE_MAX];
} Job;

static void cache_prefix(Job *job) {
    require(SHA256_Init(&job->prefix) && SHA256_Update(&job->prefix, job->header, 64),
            "SHA-256 prefix initialization failed");
}
static void hash_suffix(const Job *job, Digest *digest) {
    unsigned char first[32];
    SHA256_CTX inner = job->prefix;
    SHA256_CTX outer;
    require(SHA256_Update(&inner, job->header + 64, 16) && SHA256_Final(first, &inner)
            && SHA256_Init(&outer) && SHA256_Update(&outer, first, sizeof first)
            && SHA256_Final(digest->b, &outer), "SHA-256 suffix computation failed");
}
static const Digest *query(Job *job, uint32_t nonce) {
    unsigned i = 0;
    for (; i < job->count; ++i)
        if (job->nonces[i] == nonce) return &job->values[i];
    require(i < CACHE_MAX, "Query cache exhausted");
    put_le32(job->header + 76, nonce);
    hash_suffix(job, &job->values[i]);
    job->nonces[i] = nonce;
    ++job->count;
    return &job->values[i];
}
static bool passes(const Digest *value, const Digest *target) {
    return compare_bytes(value->b, target->b, 32) <= 0;
}

typedef struct {
    uint64_t total_headers, nine_misses, probe_hashes, physical_hashes;
    uint64_t pairs, same_mask_pairs, own_hits, donor_hits, both_own_donor, control_hits;
    int64_t x_sum, x_sq_sum, y_sum, y_sq_sum, xy_sum;
} Stats;

typedef struct {
    Job job;
    uint32_t mask;
} Eligible;

static void next_eligible(Random *headers, Eligible *next, const Digest *target, Stats *stats) {
    Job *job = &next->job;
    for (;;) {
        ++stats->total_headers;
        job->count = 0;
        make_header(job->header, headers);
        cache_prefix(job);
        bool early_hit = false;
        for (unsigned i = 0; i < NPROBES; ++i) {
            if (passes(query(job, probes[i]), target)) {
                early_hit = true;
                break;
            }
        }
        stats->probe_hashes += job->count;
        stats->physical_hashes += job->count;
        if (!early_hit) {
            ++stats->nine_misses;
            /* Probes are distinct and were queried in increasing bit order. */
            const Ranking ranking = rank_pair(job->values, target);
            if (ranking.additive) {
                next->mask = ranking.nonce;
                return;
            }
        }
    }
}

typedef struct { int own, donor, controls; } Outcome;
static Outcome evaluate(Eligible *header, uint32_t donor_mask, const uint32_t controls[NCONTROLS],
                        const Digest *target, Stats *stats) {
    Job *job = &header->job;
    const unsigned before = job->count;
    Outcome hits;
    hits.own = passes(query(job, header->mask), target);
    hits.donor = passes(query(job, donor_mask), target);
    hits.controls = 0;
    for (unsigned i = 0; i < NCONTROLS; ++i)
        hits.controls += passes(query(job, controls[i]), target);
    stats->physical_hashes += job->count - before;
    stats->own_hits += hits.own;
    stats->donor_hits += hits.donor;
    stats->both_own_donor += (hits.own && hits.donor);
    stats->control_hits += hits.controls;
    return hits;
}

static void observe_pair(Outcome a, Outcome b, bool same_mask, Stats *stats) {
    int64_t x = NCONTROLS*(a.own + b.own) - (a.controls + b.controls);
    int64_t y = a.own + b.own - a.donor - b.donor;
    stats->x_sum += x;
    stats->x_sq_sum += x*x;
    stats->y_sum += y;
    stats->y_sq_sum += y*y;
    stats->xy_sum += x*y;
    ++stats->pairs;
    stats->same_mask_pairs += same_mask;
}

static void report(unsigned shard, uint64_t header_seed, uint64_t control_seed, const Stats *s) {
    printf("{\"protocol\":\"ranked-replication-v1\",\"shard\":%u,"
           "\"header_seed\":%" PRIu64 ",\"control_seed\":%" PRIu64 ","
           "\"header_seed_hex\":\"%016" PRIx64 "\",\"control_seed_hex\":\"%016" PRIx64 "\","
           "\"pairs\":%" PRIu64 ",\"eligible\":%" PRIu64 ",\"total_headers\":%" PRIu64 ","
           "\"nine_misses\":%" PRIu64 ",\"probe_hashes\":%" PRIu64 ",\"physical_hashes\":%" PRIu64 ","
           "\"single_policy_queries_including_screening\":%" PRIu64 ","
           "\"own_hits\":%" PRIu64 ",\"donor_hits\":%" PRIu64 ",\"control_hits\":%" PRIu64 ","
           "\"both_own_donor\":%" PRIu64 ",\"same_mask_pairs\":%" PRIu64 ","
           "\"x_sum\":%" PRId64 ",\"x_sq_sum\":%" PRId64 ","
           "\"y_sum\":%" PRId64 ",\"y_sq_sum\":%" PRId64 ",\"xy_sum\":%" PRId64 "}\n",
           shard, header_seed, control_seed, header_seed, control_seed,
           s->pairs, 2*s->pairs, s->total_headers,
           s->nine_misses, s->probe_hashes, s->physical_hashes, s->probe_hashes + 2*s->pairs,
           s->own_hits, s->donor_hits, s->control_hits, s->both_own_donor, s->same_mask_pairs,
           s->x_sum, s->x_sq_sum, s->y_sum, s->y_sq_sum, s->xy_sum);
}

static void run(unsigned shard) {
    const uint64_t header_seed = seed_base + 2*shard, control_seed = header_seed + 1;
    Random headers, controls;
    seed_rng(&headers, header_seed);
    seed_rng(&controls, control_seed);
    Digest target;
    memset(target.b, 255, 31);
    target.b[31] = 0;
    Stats stats = {0};
    Eligible a, b;
    for (unsigned i = 0; i < PAIR_COUNT; ++i) {
        next_eligible(&headers, &a, &target, &stats);
        next_eligible(&headers, &b, &target, &stats);
        uint32_t ca[NCONTROLS], cb[NCONTROLS];
        sample_controls(&controls, ca);
        sample_controls(&controls, cb);
        Outcome ha = evaluate(&a, b.mask, ca, &target, &stats);
        Outcome hb = evaluate(&b, a.mask, cb, &target, &stats);
        observe_pair(ha, hb, a.mask == b.mask, &stats);
    }
    require(stats.x_sum == (int64_t)(NCONTROLS*stats.own_hits) - (int64_t)stats.control_hits
            && stats.y_sum == (int64_t)stats.own_hits - (int64_t)stats.donor_hits, "Inconsistent pair moments");
    report(shard, header_seed, control_seed, &stats);
}

static void check_hex(const unsigned char bytes[32], const char *expected) {
    static const char digits[] = "0123456789abcdef";
    for (unsigned i = 0; i < 32; ++i)
        require(digits[bytes[i] >> 4] == expected[2*i]
                && digits[bytes[i] & 15] == expected[2*i+1], "Unexpected reference bytes");
}
static void check_prefix_hashes(void) {
    const uint32_t nonces[] = {0,1,2,65,130,0x12345678U,UINT32_MAX,0};
    for (unsigned shape = 0; shape < 4; ++shape) {
        Job job = {0};
        for (unsigned i = 0; i < 76; ++i) job.header[i] = (unsigned char)(shape*(i+11));
        cache_prefix(&job);
        for (unsigned i = 0; i < sizeof nonces / sizeof nonces[0]; ++i) {
            Digest actual = *query(&job, nonces[i]), expected;
            unsigned char reference[80];
            memcpy(reference, job.header, sizeof reference);
            put_le32(reference + 76, nonces[i]);
            double_sha(reference, &expected);
            require(!memcmp(actual.b, expected.b, 32), "Cached SHA256d differs from reference");
        }
        require(job.count == 7, "Repeated nonce recomputed");
    }
}

static void check(void) {
    check_prefix_hashes();
    unsigned char blank[80] = {0};
    Digest golden;
    double_sha(blank, &golden);
    check_hex(golden.b, "4be7570e8f70eb093640c8468274ba759745a7aa2b7d25ab1e0421b259845014");
    Random headers, controls;
    seed_rng(&headers, seed_base);
    seed_rng(&controls, seed_base + 1);
    require(random32(&headers) == UINT32_C(315427367)
            && random32(&controls) == UINT32_C(1961838423), "PRNG fixture failed");

    Digest values[NPROBES] = {0}, target = {{10}};
    for (unsigned i = 0; i < NPROBES; ++i) values[i].b[0] = 30;
    values[0].b[0] = 29; values[1].b[0] = 15; values[7].b[0] = 24;
    Ranking ranked = rank_pair(values, &target);
    require(ranked.additive && ranked.nonce == 65, "Inclusive gate failed");
    values[0].b[0] = 28;
    require(!rank_pair(values, &target).additive, "Gate cutoff failed");
    values[0].b[0] = 60; values[2].b[0] = 15;
    require(rank_pair(values, &target).nonce == 3, "Equal digest tie failed");
    Digest full, one = {{1}};
    memset(full.b, 255, 32);
    unsigned char carry[33];
    sum257(&full, &one, carry);
    require(carry[32] == 1 && !memcmp(carry, (unsigned char[32]){0}, 32), "257-bit addition failed");

    const uint32_t candidates[NCONTROLS] = {3,65,10,11,12,13,14,15};
    require(control_available(candidates, 0, 65) && !control_available(candidates, 2, 65)
            && !control_available(candidates, 0, 4), "Uniform control overlap failed");
    uint32_t sampled[NCONTROLS];
    sample_controls(&controls, sampled);
    for (unsigned i = 0; i < NCONTROLS; ++i)
        require(control_available(sampled,i,sampled[i]), "Control sample contains a repeat");

    /* Synthetic cache: only 3 passes on A; only 65 passes on B. The partner
       choices swap which nonce is measured, and controls may reuse either. */
    Eligible a = {0}, b = {0};
    a.mask = 3; b.mask = 65;
    a.job.count = b.job.count = NCONTROLS;
    for (unsigned i = 0; i < NCONTROLS; ++i) {
        a.job.nonces[i] = b.job.nonces[i] = candidates[i];
        a.job.values[i].b[0] = (i == 0 ? 10 : 11);
        b.job.values[i].b[0] = (i == 1 ? 10 : 11);
    }
    Stats stats = {0};
    Outcome ha = evaluate(&a, b.mask, candidates, &target, &stats);
    Outcome hb = evaluate(&b, a.mask, candidates, &target, &stats);
    observe_pair(ha,hb,false,&stats);
    require(stats.x_sum==14 && stats.x_sq_sum==196 && stats.y_sum==2 && stats.y_sq_sum==4
            && stats.control_hits==2 && stats.physical_hashes==0, "Crossed success fixture failed");
    observe_pair((Outcome){0,1,2}, (Outcome){0,1,2}, false, &stats);
    require(stats.x_sum==10 && stats.x_sq_sum==212 && stats.y_sum==0 && stats.y_sq_sum==8 && stats.xy_sum==36,
            "Signed moments failed");
    puts("PASS: frozen V2 gate, SHA256d prefix, nonce controls, crossed pairs and moments.");
}

int main(int argc, char **argv) {
    if (argc == 2 && strcmp(argv[1],"check") == 0) { check(); return EXIT_SUCCESS; }
    require(argc == 3 && strcmp(argv[1],"shard") == 0 && strlen(argv[2]) == 1 &&
            argv[2][0] >= '0' && argv[2][0] <= '3', "Usage: replication check | shard 0|1|2|3");
    run((unsigned)(argv[2][0] - '0'));
    return EXIT_SUCCESS;
}

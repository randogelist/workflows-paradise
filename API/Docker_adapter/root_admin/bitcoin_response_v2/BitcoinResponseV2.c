/*
 * Paired direct-C evaluation of ranked additive two-bit nonce selection, protocol v2.
 * Build: cc -std=c11 -O3 -Wall -Wextra -Wpedantic BitcoinResponseV2.c -o BitcoinResponseV2 -lcrypto -lm
 * Use:   ./BitcoinResponseV2 check | bench
 *        ./BitcoinResponseV2 run --templates 1000000 --seed 20261130
 * Reproduces CPython Random's integer seed, getrandbits, choice and the
 * set-based sample(range(2**32), 10) used by the frozen reference script.
 */
#define _POSIX_C_SOURCE 200809L
#include <stdbool.h>
#include <stdint.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#include <math.h>
#include <time.h>
/* SHA256_CTX is value-copyable. Use the low-level API to reuse the first block. */
#define OPENSSL_API_COMPAT 0x10101000L
#include <openssl/sha.h>

enum { MT_N = 624, MT_M = 397, NPROBES = 9, NPAIRS = 28, BUDGET = 10,
       CACHE_MAX = NPROBES + 5 + BUDGET };
static const uint32_t probes[NPROBES] = {0,1,2,4,8,16,32,64,128};
static uint32_t pairs[NPAIRS], root[2];
enum Comparison {
    V2_V1, V2_UNIFORM, OLD_GATE, ADDITIVE_LOCAL, ADDITIVE_GLOBAL, CHANGED_GLOBAL, OLD_ALTERNATE, NUM_COMPARISONS
};
static const char *labels[NUM_COMPARISONS] = {
    "primary_v2_vs_v1_all",
    "v2_vs_uniform_from_scratch_all",
    "on_v1_gate_ranked_vs_uniform_root",
    "on_additive_gate_ranked_vs_uniform_two_bit",
    "on_additive_gate_ranked_vs_uniform_fresh",
    "on_changed_decisions_v2_vs_uniform_fresh",
    "on_v1_gate_ranked_vs_other_root"
};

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

static void seed_streams(Random streams[5], uint64_t seed) {
    Random master;
    const uint32_t key[] = {(uint32_t)seed, (uint32_t)(seed >> 32)};
    seed_words(&master, key, 2);
    for (unsigned s = 0; s < 5; ++s) {
        uint32_t words[8];
        for (unsigned i = 0; i < 8; ++i) words[i] = random32(&master);
        seed_words(&streams[s], words, 8);
    }
}

static uint32_t uniform_index(Random *rng, unsigned bound, unsigned bits) {
    uint32_t v;
    do { v = random32(rng) >> (32 - bits); } while (v >= bound);
    return v;
}
static bool contains(const uint32_t *values, size_t n, uint32_t v) {
    for (size_t i = 0; i < n; ++i) if (values[i] == v) return true;
    return false;
}
static uint32_t uniform_fresh(Random *rng) {
    uint32_t v;
    do { v = random32(rng); } while (contains(probes, NPROBES, v));
    return v;
}
static void baseline_choices(Random *rng, uint32_t out[BUDGET]) {
    for (unsigned i = 0; i < BUDGET; ++i) {
        uint32_t v, high;
        do {
            v = random32(rng);       /* low 32 bits of getrandbits(33) */
            high = random32(rng) >> 31;
        } while (high || contains(out, i, v));
        out[i] = v;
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

static uint32_t mod_power(uint32_t base, uint32_t exp) {
    const uint64_t modulus = UINT64_C(136279841);
    uint64_t x = base, result = 1;
    while (exp) {
        if (exp & 1) result = result * x % modulus;
        x = x * x % modulus;
        exp >>= 1;
    }
    return (uint32_t)result;
}
static void setup_classes(void) {
    const uint32_t order = UINT32_C(13627984);
    unsigned p = 0, r = 0;
    for (unsigned i = 1; i < NPROBES; ++i)
        for (unsigned j = i+1; j < NPROBES; ++j) {
            uint32_t n = probes[i] | probes[j];
            pairs[p++] = n;
            if (mod_power(n, order) == 1) {
                require(r < 2, "Unexpected prime-root class size"); root[r++] = n;
            }
        }
    require(p == 28 && r == 2 && root[0] == 65 && root[1] == 130,
            "Unexpected prime-root partition");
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
    uint64_t misses, additive_gates, old_gates, changed, physical, shared_queries, baseline_queries;
    uint64_t paired[NUM_COMPARISONS][4];
} Totals;

static void observe(uint64_t counts[4], bool a, bool b) {
    ++counts[2 * (unsigned)a + (unsigned)b];
}

static void trial(Random streams[5], const Digest *target, Totals *out) {
    Job job = {0};
    make_header(job.header, &streams[0]);
    cache_prefix(&job);
    uint32_t global = uniform_fresh(&streams[1]);
    uint32_t root_draw = root[uniform_index(&streams[2], 2, 2)];
    uint32_t local = pairs[uniform_index(&streams[3], 28, 5)];
    uint32_t baseline[BUDGET];
    baseline_choices(&streams[4], baseline);
    Digest values[NPROBES];
    bool v2_hit = false, v1_hit, baseline_hit = false;
    for (unsigned i = 0; i < NPROBES; ++i) {
        ++out->shared_queries;
        values[i] = *query(&job, probes[i]);
        if (passes(&values[i], target)) { v2_hit = true; break; }
    }
    v1_hit = v2_hit;
    if (!v2_hit) {
        ++out->misses;
        ++out->shared_queries;
        Ranking ranked = rank_pair(values, target);
        bool old_gate = ranked.additive && contains(root, 2, ranked.nonce);
        uint32_t v2_nonce = ranked.additive ? ranked.nonce : global;
        uint32_t v1_nonce = old_gate ? root_draw : global;
        v2_hit = passes(query(&job, v2_nonce), target);
        v1_hit = passes(query(&job, v1_nonce), target);
        if (ranked.additive) {
            ++out->additive_gates;
            bool global_hit = passes(query(&job, global), target);
            observe(out->paired[ADDITIVE_GLOBAL], v2_hit, global_hit);
            observe(out->paired[ADDITIVE_LOCAL], v2_hit, passes(query(&job, local), target));
            if (v1_nonce != v2_nonce) {
                ++out->changed;
                observe(out->paired[CHANGED_GLOBAL], v2_hit, global_hit);
            }
            if (old_gate) {
                ++out->old_gates;
                observe(out->paired[OLD_GATE], v2_hit, v1_hit);
                uint32_t alternate = ranked.nonce == root[0] ? root[1] : root[0];
                observe(out->paired[OLD_ALTERNATE], v2_hit, passes(query(&job, alternate), target));
            }
        }
    }
    for (unsigned i = 0; i < BUDGET; ++i) {
        ++out->baseline_queries;
        if (passes(query(&job, baseline[i]), target)) { baseline_hit = true; break; }
    }
    observe(out->paired[V2_V1], v2_hit, v1_hit);
    observe(out->paired[V2_UNIFORM], v2_hit, baseline_hit);
    out->physical += job.count;
}

static void print_number(double value, bool defined) {
    if (defined) printf("%.17g", value);
    else fputs("null", stdout);
}
static void report_pair(const uint64_t c[4]) {
    uint64_t n = c[0] + c[1] + c[2] + c[3];
    uint64_t discordant = c[1] + c[2], control_hits = c[1] + c[3];
    double delta = (double)c[2] - (double)c[1];
    double gap = fmax(0, delta);
    double bound = discordant ? exp(-gap * gap / (2.0 * (double)discordant)) : 1;
    printf("{\"n\":%" PRIu64 ",\"rule_only\":%" PRIu64 ",\"control_only\":%" PRIu64
           ",\"both\":%" PRIu64 ",\"neither\":%" PRIu64, n, c[2], c[1], c[3], c[0]);
    double denom = n ? (double)n : 1;
    fputs(",\"rule_hit_rate\":", stdout); print_number((c[2]+c[3])/denom, n != 0);
    fputs(",\"control_hit_rate\":", stdout); print_number(control_hits/denom, n != 0);
    fputs(",\"absolute_lift\":", stdout); print_number(delta/denom, n != 0);
    fputs(",\"relative_lift\":", stdout);
    print_number(delta/(control_hits ? (double)control_hits : 1), control_hits != 0);
    fputs(",\"one_sided_p_upper_bound\":", stdout); print_number(bound, n != 0);
    putchar('}');
}
static void run(uint64_t templates, uint64_t seed) {
    Random streams[5];
    Totals t = {0};
    Digest target;
    memset(target.b, 255, 31); target.b[31] = 0;
    seed_streams(streams, seed);
    for (uint64_t i = 0; i < templates; ++i) trial(streams, &target, &t);
    const uint64_t *alt = t.paired[OLD_ALTERNATE];
    printf("{\n \"v1_gate_coin_averaged_absolute_lift\":");
    print_number(((double)alt[2] - (double)alt[1]) / (2.0 * (t.old_gates ? (double)t.old_gates : 1)),
                 t.old_gates != 0);
    printf(",\n \"protocol\":\"bitcoin-ranked-additive-v2\",\"templates\":%" PRIu64
           ",\"seed\":%" PRIu64 ",\n \"target_hex\":\"", templates, seed);
    for (unsigned i = 32; i; --i) printf("%02x", (unsigned)target.b[i-1]);
    printf("\",\"v1_root_class\":[65,130],\n \"nine_misses\":%" PRIu64
           ",\"additive_gates\":%" PRIu64 ",\"v1_gates\":%" PRIu64
           ",\"changed_tenth_nonce\":%" PRIu64 ",\n \"v2_logical_queries\":%" PRIu64
           ",\"v1_logical_queries\":%" PRIu64 ",\"uniform_logical_queries\":%" PRIu64
           ",\n \"physical_hashes_for_all_comparisons\":%" PRIu64
           ",\"uncached_sha256_compressions\":%" PRIu64
           ",\"prefix_cached_sha256_compressions\":%" PRIu64 ",\n \"matched_comparisons\":{",
           t.misses, t.additive_gates, t.old_gates, t.changed, t.shared_queries, t.shared_queries,
           t.baseline_queries, t.physical, 3*t.physical, templates+2*t.physical);
    for (unsigned i = 0; i < NUM_COMPARISONS; ++i) {
        printf("%s\n  \"%s\":", i ? "," : "", labels[i]);
        report_pair(t.paired[i]);
    }
    puts("\n }}");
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
    require(mod_power(2, 13627984) == 1 && mod_power(2, 6813992) != 1
            && mod_power(2, 16) != 1, "Multiplicative order check failed");
    unsigned char header[80] = {0};
    Digest hash;
    double_sha(header, &hash);
    check_hex(hash.b, "4be7570e8f70eb093640c8468274ba759745a7aa2b7d25ab1e0421b259845014");

    Random streams[5]; seed_streams(streams, UINT64_C(20261128));
    make_header(header, &streams[0]);
    check_hex(header + 36, "a0517573f29df2ff702d6d49c5b185253dd59d1e56470e26665eef03bd00ce0a");
    require(uniform_fresh(&streams[1]) == UINT32_C(2101015915)
            && uniform_index(&streams[2],2,2) == 1
            && uniform_index(&streams[3],28,5) == 9, "CPython single-choice fixture failed");
    uint32_t sample[BUDGET];
    const uint32_t expected[BUDGET] = {2979341961u,3148165722u,4050974179u,1277263346u,
        269370947u,3297178027u,2137204767u,2591221989u,3587318554u,1562647181u};
    baseline_choices(&streams[4], sample);
    require(memcmp(sample, expected, sizeof sample) == 0, "CPython sample fixture failed");

    Digest values[NPROBES] = {0}, target = {{10}};
    for (unsigned i = 0; i < NPROBES; ++i) values[i].b[0] = 30;
    values[0].b[0] = 29; values[1].b[0] = 15; values[7].b[0] = 24;
    Ranking rank = rank_pair(values, &target);
    require(rank.additive && rank.nonce == 65, "Inclusive additive gate or pair selection failed");
    values[0].b[0] = 28;
    require(!rank_pair(values, &target).additive, "Strict gate rejection failed");
    values[0].b[0] = 60; values[2].b[0] = 15;
    rank = rank_pair(values, &target);
    require(rank.additive && rank.nonce == 3 && !contains(root, 2, rank.nonce),
            "Tie order or expanded additive gate failed");
    Digest full, one = {{1}}, zero = {{0}};
    memset(full.b, 255, sizeof full.b);
    unsigned char sum[33];
    sum257(&full, &one, sum);
    require(sum[32] == 1 && memcmp(sum, zero.b, 32) == 0, "257-bit addition failed");
    full.b[31] = 0;
    require(passes(&full, &full), "Inclusive target failed");
    one.b[31] = 1;
    require(!passes(&one, &full), "Little-endian threshold check failed");
    puts("PASS: prefix-cached SHA256d equals one-shot; CPython sampling, V1/V2 gates, tie order and threshold checks.");
}

/* Fixed crossover for the compression shortcut alone. No policy lookups or
 * PRNG calls are timed. Each arm hashes the same 80-byte jobs and ten nonces. */
enum { BENCH_TEMPLATES = 10000, BENCH_REPEATS = 8 };
static const uint32_t bench_nonces[BUDGET] = {0, 1, 2, 4, 8, 16, 32, 64, 128, 65};
typedef struct { unsigned char header[80]; } BenchHeader;
typedef struct { uint64_t lane[4]; } Fingerprint;

static void full_low_level(const unsigned char header[80], Digest *digest) {
    SHA256_CTX inner, outer;
    unsigned char first[32];
    require(SHA256_Init(&inner) && SHA256_Update(&inner, header, 80) && SHA256_Final(first, &inner)
            && SHA256_Init(&outer) && SHA256_Update(&outer, first, sizeof first)
            && SHA256_Final(digest->b, &outer), "SHA-256 full computation failed");
}

static void consume(Fingerprint *sum, const Digest *digest) {
    /* An order-sensitive, noncryptographic checksum covering every output byte. */
    for (unsigned i = 0; i < 4; ++i) {
        uint64_t word;
        memcpy(&word, digest->b + i*sizeof word, sizeof word);
        uint64_t x = sum->lane[i];
        sum->lane[i] = ((x << 7) | (x >> 57)) ^ word;
    }
}

static uint64_t monotonic_ns(void) {
    struct timespec t;
    require(clock_gettime(CLOCK_MONOTONIC, &t) == 0, "Monotonic clock unavailable");
    return (uint64_t)t.tv_sec * UINT64_C(1000000000) + (uint64_t)t.tv_nsec;
}

static uint64_t timed_hashes(const BenchHeader *headers, unsigned count, bool cached, Fingerprint *total) {
    Job job;
    *total = (Fingerprint){{0, 1, 2, 3}};
    uint64_t start = monotonic_ns();
    for (unsigned i = 0; i < count; ++i) {
        memcpy(job.header, headers[i].header, sizeof job.header);
        if (cached) cache_prefix(&job);
        for (unsigned n = 0; n < BUDGET; ++n) {
            Digest result;
            put_le32(job.header + 76, bench_nonces[n]);
            if (cached) hash_suffix(&job, &result);
            else full_low_level(job.header, &result);
            consume(total, &result);
        }
    }
    return monotonic_ns() - start;
}

static void print_times(const uint64_t *values) {
    putchar('[');
    for (unsigned i = 0; i < BENCH_REPEATS; ++i)
        printf("%s%" PRIu64, i ? "," : "", values[i]);
    putchar(']');
}

static void benchmark(void) {
    BenchHeader *headers = calloc(BENCH_TEMPLATES, sizeof *headers);
    require(headers != NULL, "Benchmark header allocation failed");
    Random streams[5];
    seed_streams(streams, UINT64_C(20261131)); /* independent fixed timing fixture */
    for (unsigned i = 0; i < BENCH_TEMPLATES; ++i) make_header(headers[i].header, &streams[0]);
    uint64_t times[2][BENCH_REPEATS], sums[2] = {0, 0};
    Fingerprint check[2], stable = {{0, 0, 0, 0}};
    for (unsigned arm = 0; arm < 2; ++arm) timed_hashes(headers, 64, arm == 1, &check[arm]);
    require(memcmp(&check[0], &check[1], sizeof stable) == 0, "Warm-up checksum mismatch");
    for (unsigned r = 0; r < BENCH_REPEATS; ++r) {
        for (unsigned phase = 0; phase < 2; ++phase) {
            unsigned arm = (r + phase) % 2;
            times[arm][r] = timed_hashes(headers, BENCH_TEMPLATES, arm == 1, &check[arm]);
            require(times[arm][r] > 0, "Invalid benchmark timing");
            sums[arm] += times[arm][r];
        }
        require(memcmp(&check[0], &check[1], sizeof stable) == 0, "Benchmark checksum mismatch");
        if (r == 0) stable = check[0];
        else require(memcmp(&stable, &check[0], sizeof stable) == 0, "Benchmark checksum changed");
    }
    free(headers);
    printf("{\"protocol\":\"sha256d-prefix-crossover-v1\",\"templates_per_repeat\":%d,"
           "\"nonces_per_template\":%d,\"repeats\":%d,\"hashes_per_arm\":%d,"
           "\"full_total_ns\":%" PRIu64 ",\"cached_total_ns\":%" PRIu64 ",\"full_ns\":",
           BENCH_TEMPLATES, BUDGET, BENCH_REPEATS, BENCH_TEMPLATES*BUDGET*BENCH_REPEATS, sums[0], sums[1]);
    print_times(times[0]);
    fputs(",\"cached_ns\":", stdout);
    print_times(times[1]);
    fputs(",\"checksum_match\":true,\"digest_checksum\":\"", stdout);
    for (unsigned i = 0; i < 4; ++i) printf("%016" PRIx64, stable.lane[i]);
    printf("\",\"speedup\":%.17g}\n", (double)sums[0] / (double)sums[1]);
}

static uint64_t number(const char *s) {
    require(*s != '\0' && strspn(s, "0123456789") == strlen(s), "Expected unsigned decimal integer");
    errno = 0;
    uintmax_t value = strtoumax(s, NULL, 10);
    require(!errno && value <= UINT64_MAX, "Unsigned integer out of range");
    return (uint64_t)value;
}
int main(int argc, char **argv) {
    setup_classes();
    if (argc == 2 && strcmp(argv[1], "check") == 0) { check(); return EXIT_SUCCESS; }
    if (argc == 2 && strcmp(argv[1], "bench") == 0) { benchmark(); return EXIT_SUCCESS; }
    const char *usage = "Usage: BitcoinResponseV2 check | bench | run --templates N --seed SEED";
    require(argc == 6 && strcmp(argv[1], "run") == 0, usage);
    bool got_templates = false, got_seed = false;
    uint64_t templates = 0, seed = 0;
    for (int i = 2; i < argc; i += 2) {
        if (!got_templates && strcmp(argv[i], "--templates") == 0) {
            templates = number(argv[i+1]); got_templates = true;
        } else if (!got_seed && strcmp(argv[i], "--seed") == 0) {
            seed = number(argv[i+1]); got_seed = true;
        } else require(false, usage);
    }
    require(templates > 0 && templates <= UINT64_MAX / (3*CACHE_MAX), "Template count outside safe range");
    run(templates, seed);
    return EXIT_SUCCESS;
}

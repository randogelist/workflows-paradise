#define _POSIX_C_SOURCE 200809L

/* Static preparation only: compile and run on the authorized Netcup host. */
#include <errno.h>
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "d1_sha.h"

#define MAIN_SEED UINT64_C(20261129)
#define TEMPLATE_ATTEMPTS (UINT64_C(1) << 26)
#define SHARD_ATTEMPTS (UINT64_C(1) << 28)
#define NONCE_COUNT (UINT64_C(1) << 32)
#define REGION_SIZE UINT64_C(65536)
#define REGIONS_PER_TEMPLATE 65536u
#define CERTIFICATE_REGION_LIMIT 8u
#define SHARDS 16u
#define TEMPLATES_PER_SHARD 4u
#define MAX_ROWS 16u
#define MAX_RECORDED_WINNERS 32u

enum { ARM_BASELINE = 0, ARM_CANDIDATE = 1 };

typedef struct {
    uint64_t attempt;
    uint64_t arm_attempt;
    uint32_t nonce;
    unsigned char header[80];
    unsigned char hash[32];
} Winner;

typedef struct {
    uint64_t template_id;
    unsigned base_id;
    unsigned overflow_index;
    unsigned arm;
    uint64_t requested_attempts;
    uint64_t arm_attempt_start;
    uint64_t attempts;
    uint64_t hits_d1;
    uint64_t hits24;
    uint64_t hits28;
    uint64_t certificate_calls;
    uint64_t certified_regions;
    uint64_t excluded_nonces;
    unsigned certified_region_positions[CERTIFICATE_REGION_LIMIT];
    unsigned max_certificate_rounds;
    double time_seconds;
    double certificate_seconds;
    int template_exhausted;
    int min_hash_set;
    unsigned char header_nonce0[80];
    unsigned char min_hash[32];
    uint32_t min_nonce;
    uint64_t min_attempt;
    uint64_t first_hit_attempt;
    unsigned winner_count;
    uint64_t unrecorded_winners;
    Winner winners[MAX_RECORDED_WINNERS];
} Row;

typedef struct {
    Row rows[MAX_ROWS];
    unsigned row_count;
    unsigned recorded_winners;
    uint64_t arm_attempts[2];
    const char *error;
} ShardResult;

static const unsigned char COINBASE_TAG[] = "d1-equal-attempts-v1";
static const char GENESIS_HASH_RAW[] =
    "6fe28c0ab6f1b372c1a6a246ae63f74f931e8365e15a089c68d6190000000000";

static void put_le32(unsigned char *p, uint32_t v) {
    unsigned i;
    for (i = 0; i < 4; ++i) p[i] = (unsigned char)(v >> (8u * i));
}

static void put_le64(unsigned char *p, uint64_t v) {
    unsigned i;
    for (i = 0; i < 8; ++i) p[i] = (unsigned char)(v >> (8u * i));
}

static uint32_t get_le32(const unsigned char *p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static uint64_t get_le64(const unsigned char *p) {
    uint64_t v = 0;
    unsigned i;
    for (i = 0; i < 8; ++i) v |= (uint64_t)p[i] << (8u * i);
    return v;
}

static int from_hex(unsigned char *out, const char *hex, size_t bytes) {
    size_t i;
    static const char digits[] = "0123456789abcdef";
    if (strlen(hex) != 2 * bytes) return 0;
    for (i = 0; i < bytes; ++i) {
        const char *a = strchr(digits, hex[2 * i]);
        const char *b = strchr(digits, hex[2 * i + 1]);
        if (a == NULL || b == NULL) return 0;
        out[i] = (unsigned char)(((unsigned)(a - digits) << 4) |
                                (unsigned)(b - digits));
    }
    return 1;
}

static void print_hex(const unsigned char *p, size_t n, int reverse) {
    static const char digits[] = "0123456789abcdef";
    size_t i;
    putchar('"');
    for (i = 0; i < n; ++i) {
        unsigned char v = p[reverse ? n - 1 - i : i];
        putchar(digits[v >> 4]);
        putchar(digits[v & 15u]);
    }
    putchar('"');
}

static int now_seconds(double *out) {
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts) != 0) return 0;
    *out = (double)ts.tv_sec + (double)ts.tv_nsec / 1000000000.0;
    return 1;
}

static uint64_t mix64(uint64_t z) {
    z = (z ^ (z >> 30)) * UINT64_C(0xbf58476d1ce4e5b9);
    z = (z ^ (z >> 27)) * UINT64_C(0x94d049bb133111eb);
    return z ^ (z >> 31);
}

/* Each xor-shift and odd multiplication is a bijection of 32-bit words.
   This is a seeded pseudorandom-looking permutation, not a uniform draw
   from all (2^32)! permutations and not a cryptographic PRP claim. */
static uint32_t permute32(uint32_t x, uint64_t key) {
    x ^= (uint32_t)key;
    x ^= x >> 16;
    x *= UINT32_C(0x7feb352d);
    x ^= x >> 15;
    x *= UINT32_C(0x846ca68b);
    x ^= x >> 16;
    return x ^ (uint32_t)(key >> 32);
}

/* The corresponding 16-bit bijection; all multipliers are odd. */
static uint16_t permute16(uint16_t input, uint64_t key) {
    uint32_t x = (uint32_t)input ^ ((uint32_t)key & UINT32_C(0xffff));
    x = (x * UINT32_C(0x9e37)) & UINT32_C(0xffff);
    x ^= x >> 7;
    x = (x * UINT32_C(0x85eb)) & UINT32_C(0xffff);
    x ^= x >> 9;
    return (uint16_t)(x ^ ((uint32_t)(key >> 32) & UINT32_C(0xffff)));
}

/* A 100-byte, one-input/one-output coinbase transaction. Its scriptSig is
   01 01 24 || ASCII tag (20 bytes) || seed LE64 || template_id LE64.
   The sole 50 BTC output has scriptPubKey OP_RETURN. This is offline. */
static size_t make_coinbase(uint64_t template_id, unsigned char tx[100]) {
    size_t p = 0;
    memset(tx, 0, 100);
    put_le32(tx + p, 1); p += 4;
    tx[p++] = 1;
    p += 32;
    put_le32(tx + p, UINT32_C(0xffffffff)); p += 4;
    tx[p++] = 39;
    tx[p++] = 1; tx[p++] = 1; tx[p++] = 36;
    memcpy(tx + p, COINBASE_TAG, sizeof(COINBASE_TAG) - 1);
    p += sizeof(COINBASE_TAG) - 1;
    put_le64(tx + p, MAIN_SEED); p += 8;
    put_le64(tx + p, template_id); p += 8;
    put_le32(tx + p, UINT32_C(0xffffffff)); p += 4;
    tx[p++] = 1;
    put_le64(tx + p, UINT64_C(5000000000)); p += 8;
    tx[p++] = 1; tx[p++] = 0x6a;
    put_le32(tx + p, 0); p += 4;
    return p;
}

static int make_header(uint64_t template_id, unsigned char header[80]) {
    unsigned char tx[100], first[32], merkle[32], parent[32];
    size_t tx_size = make_coinbase(template_id, tx);
    if (tx_size != sizeof(tx) || sizeof(COINBASE_TAG) - 1 != 20 ||
        !from_hex(parent, GENESIS_HASH_RAW, sizeof(parent))) return 0;
    if (SHA256(tx, tx_size, first) == NULL ||
        SHA256(first, sizeof(first), merkle) == NULL) return 0;
    memset(header, 0, 80);
    put_le32(header, 1);
    memcpy(header + 4, parent, 32);
    memcpy(header + 36, merkle, 32);
    put_le32(header + 68, UINT32_C(1231469665));
    put_le32(header + 72, UINT32_C(0x1d00ffff));
    put_le32(header + 76, 0);
    return 1;
}

/* No benchmark hashes here. These byte-layout checks run only on Netcup. */
static int construction_check(void) {
    unsigned char tx[100], h0[80], h1[80], first[32], merkle[32], parent[32];
    if (make_coinbase(0, tx) != 100 || sizeof(COINBASE_TAG) - 1 != 20)
        return 0;
    if (get_le32(tx) != 1 || tx[4] != 1 ||
        get_le32(tx + 37) != UINT32_C(0xffffffff) || tx[41] != 39 ||
        tx[42] != 1 || tx[43] != 1 || tx[44] != 36 ||
        memcmp(tx + 45, COINBASE_TAG, 20) != 0 ||
        get_le64(tx + 65) != MAIN_SEED || get_le64(tx + 73) != 0 ||
        get_le32(tx + 81) != UINT32_C(0xffffffff) || tx[85] != 1 ||
        get_le64(tx + 86) != UINT64_C(5000000000) ||
        tx[94] != 1 || tx[95] != 0x6a || get_le32(tx + 96) != 0)
        return 0;
    {
        unsigned i;
        for (i = 5; i < 37; ++i) if (tx[i] != 0) return 0;
    }
    if (!make_header(0, h0) || !make_header(1, h1) ||
        !from_hex(parent, GENESIS_HASH_RAW, sizeof(parent))) return 0;
    if (SHA256(tx, 100, first) == NULL || SHA256(first, 32, merkle) == NULL)
        return 0;
    return get_le32(h0) == 1 && memcmp(h0 + 4, parent, 32) == 0 &&
           memcmp(h0 + 36, merkle, 32) == 0 &&
           memcmp(h0 + 36, h1 + 36, 32) != 0 &&
           get_le32(h0 + 68) == UINT32_C(1231469665) &&
           get_le32(h0 + 72) == UINT32_C(0x1d00ffff) &&
           get_le32(h0 + 76) == 0;
}

static int hash_less(const unsigned char a[32], const unsigned char b[32]) {
    int i;
    for (i = 31; i >= 0; --i) {
        if (a[i] != b[i]) return a[i] < b[i];
    }
    return 0;
}

static void account_hash(ShardResult *result, Row *row, uint32_t nonce,
                         const unsigned char hash[32]) {
    ++row->attempts;
    if (!row->min_hash_set || hash_less(hash, row->min_hash)) {
        memcpy(row->min_hash, hash, 32);
        row->min_hash_set = 1;
        row->min_nonce = nonce;
        row->min_attempt = row->attempts;
    }
    if (hash[31] == 0 && hash[30] == 0 && hash[29] == 0) {
        ++row->hits24;
        if ((hash[28] & 0xf0u) == 0) ++row->hits28;
    }
    if (d1_target(hash)) {
        ++row->hits_d1;
        if (row->first_hit_attempt == 0) row->first_hit_attempt = row->attempts;
        if (result->recorded_winners < MAX_RECORDED_WINNERS) {
            Winner *w = &row->winners[row->winner_count++];
            ++result->recorded_winners;
            w->attempt = row->attempts;
            w->arm_attempt = row->arm_attempt_start + row->attempts;
            w->nonce = nonce;
            memcpy(w->header, row->header_nonce0, 80);
            put_le32(w->header + 76, nonce);
            memcpy(w->hash, hash, 32);
        } else {
            ++row->unrecorded_winners;
            result->error = "winner_record_capacity_exceeded";
            /* Preserve equal attempts: continue, then fail the receipt. */
        }
    }
}

static int run_template(ShardResult *result, Row *row) {
    D1Context ctx;
    unsigned char hash[32];
    double start, end;
    uint64_t key;
    if (!now_seconds(&start)) { result->error = "clock_failure"; return 0; }
    if (!make_header(row->template_id, row->header_nonce0)) {
        result->error = "template_construction_failure"; return 0;
    }
    d1_prepare(&ctx, row->header_nonce0);
    key = mix64(MAIN_SEED ^ mix64(row->template_id +
        (row->arm == ARM_BASELINE ? UINT64_C(0x75a82f6b09e43cd1) :
                                   UINT64_C(0xc8e2941357ab60df))));
    if (row->arm == ARM_BASELINE) {
        uint64_t i;
        for (i = 0; i < NONCE_COUNT && row->attempts < row->requested_attempts; ++i) {
            uint32_t nonce = permute32((uint32_t)i, key);
            d1_hash(&ctx, nonce, hash);
            account_hash(result, row, nonce, hash);
        }
    } else {
        unsigned region;
        for (region = 0; region < REGIONS_PER_TEMPLATE &&
                         row->attempts < row->requested_attempts; ++region) {
            uint32_t base = (uint32_t)permute16((uint16_t)region, key) << 16;
            uint64_t inner_key = mix64(key ^ (uint64_t)base ^
                                      UINT64_C(0x4f3b2981de60a7c5));
            uint32_t j;
            if (region < CERTIFICATE_REGION_LIMIT) {
                double cert_start, cert_end;
                unsigned rounds = 0;
                int empty;
                if (!now_seconds(&cert_start)) {
                    result->error = "clock_failure"; return 0;
                }
                empty = d1_mask_exclude(&ctx, base, 16, &rounds);
                if (!now_seconds(&cert_end)) {
                    result->error = "clock_failure"; return 0;
                }
                ++row->certificate_calls;
                row->certificate_seconds += cert_end - cert_start;
                if (rounds > row->max_certificate_rounds)
                    row->max_certificate_rounds = rounds;
                if (empty != 0 && empty != 1) {
                    result->error = "invalid_certificate_return"; return 0;
                }
                if (empty == 1) {
                    row->certified_region_positions[row->certified_regions] = region;
                    ++row->certified_regions;
                    row->excluded_nonces += REGION_SIZE;
                    continue;
                }
            }
            for (j = 0; j < (uint32_t)REGION_SIZE &&
                        row->attempts < row->requested_attempts; ++j) {
                uint32_t nonce = base | (uint32_t)permute16((uint16_t)j, inner_key);
                d1_hash(&ctx, nonce, hash);
                account_hash(result, row, nonce, hash);
            }
        }
    }
    row->template_exhausted =
        row->attempts + row->excluded_nonces == NONCE_COUNT;
    if (!now_seconds(&end)) { result->error = "clock_failure"; return 0; }
    row->time_seconds = end - start;
    return 1;
}

static uint64_t template_id_for(unsigned base_id, unsigned arm, unsigned overflow) {
    if (overflow == 0) return (uint64_t)base_id;
    return UINT64_C(64) + (uint64_t)base_id + UINT64_C(64) *
           (UINT64_C(2) * ((uint64_t)overflow - 1) + (uint64_t)arm);
}

static int run_arm_for_base(ShardResult *result, unsigned base_id, unsigned arm) {
    uint64_t remaining = TEMPLATE_ATTEMPTS;
    unsigned overflow = 0;
    while (remaining != 0) {
        Row *row;
        if (result->row_count >= MAX_ROWS) {
            result->error = "row_capacity_exceeded"; return 0;
        }
        row = &result->rows[result->row_count++];
        memset(row, 0, sizeof(*row));
        row->template_id = template_id_for(base_id, arm, overflow);
        row->base_id = base_id;
        row->overflow_index = overflow;
        row->arm = arm;
        row->requested_attempts = remaining;
        row->arm_attempt_start = result->arm_attempts[arm];
        if (!run_template(result, row)) return 0;
        result->arm_attempts[arm] += row->attempts;
        remaining -= row->attempts;
        if (remaining != 0 && !row->template_exhausted) {
            result->error = "incomplete_quota_without_exhaustion"; return 0;
        }
        ++overflow;
    }
    return 1;
}

static void print_winner(const Winner *w) {
    printf("{\"attempt\":%" PRIu64 ",\"arm_attempt\":%" PRIu64
           ",\"nonce\":%" PRIu32 ",\"header\":",
           w->attempt, w->arm_attempt, w->nonce);
    print_hex(w->header, 80, 0);
    printf(",\"hash_raw\":"); print_hex(w->hash, 32, 0);
    printf(",\"hash_display\":"); print_hex(w->hash, 32, 1);
    putchar('}');
}

static void print_row(const Row *r) {
    unsigned i;
    printf("{\"template_id\":%" PRIu64 ",\"base_id\":%u,\"overflow_index\":%u"
           ",\"arm\":\"%s\",\"requested_attempts\":%" PRIu64
           ",\"arm_attempt_start\":%" PRIu64 ",\"attempts\":%" PRIu64
           ",\"full_hashes\":%" PRIu64 ",\"point_probes\":0,\"repeated_attempts\":0"
           ",\"time_seconds\":%.9f,\"hits_d1\":%" PRIu64
           ",\"hits24\":%" PRIu64 ",\"hits28\":%" PRIu64
           ",\"certificate_calls\":%" PRIu64 ",\"certified_regions\":%" PRIu64
           ",\"excluded_nonces\":%" PRIu64 ",\"certificate_seconds\":%.9f"
           ",\"max_certificate_rounds\":%u,\"template_exhausted\":%s"
           ",\"header_nonce0\":",
           r->template_id, r->base_id, r->overflow_index,
           r->arm == ARM_BASELINE ? "baseline" : "candidate",
           r->requested_attempts, r->arm_attempt_start, r->attempts, r->attempts,
           r->time_seconds, r->hits_d1, r->hits24, r->hits28,
           r->certificate_calls, r->certified_regions, r->excluded_nonces,
           r->certificate_seconds, r->max_certificate_rounds,
           r->template_exhausted ? "true" : "false");
    print_hex(r->header_nonce0, 80, 0);
    printf(",\"min_hash\":");
    if (r->min_hash_set) print_hex(r->min_hash, 32, 1); else printf("null");
    printf(",\"min_nonce\":");
    if (r->min_hash_set) printf("%" PRIu32, r->min_nonce); else printf("null");
    printf(",\"min_attempt\":");
    if (r->min_hash_set) printf("%" PRIu64, r->min_attempt); else printf("null");
    printf(",\"certified_region_positions\":[");
    for (i = 0; i < r->certified_regions; ++i) {
        if (i != 0) putchar(',');
        printf("%u", r->certified_region_positions[i]);
    }
    putchar(']');
    printf(",\"first_hit_attempt\":");
    if (r->first_hit_attempt != 0) printf("%" PRIu64, r->first_hit_attempt);
    else printf("null");
    printf(",\"unrecorded_winners\":%" PRIu64 ",\"winners\":[", r->unrecorded_winners);
    for (i = 0; i < r->winner_count; ++i) {
        if (i != 0) putchar(',');
        print_winner(&r->winners[i]);
    }
    printf("]}");
}

static int run_shard(unsigned shard) {
    ShardResult *result = (ShardResult *)calloc(1, sizeof(*result));
    unsigned local, i;
    int preflight, pass;
    if (result == NULL) {
        printf("{\"schema\":\"d1.equal.shard.v1\",\"pass\":false,"
               "\"shard\":%u,\"error\":\"allocation_failure\",\"rows\":[]}\n", shard);
        return 1;
    }
    preflight = d1_selfcheck() == 1 && construction_check();
    if (!preflight) result->error = "preflight_failure";
    for (local = 0; preflight && local < TEMPLATES_PER_SHARD; ++local) {
        unsigned base_id = shard * TEMPLATES_PER_SHARD + local;
        unsigned first = base_id & 1u;
        if (!run_arm_for_base(result, base_id, first) ||
            !run_arm_for_base(result, base_id, first ^ 1u)) break;
    }
    pass = preflight && result->error == NULL &&
           result->arm_attempts[0] == SHARD_ATTEMPTS &&
           result->arm_attempts[1] == SHARD_ATTEMPTS;
    if (!pass && result->error == NULL) result->error = "attempt_quota_mismatch";
    printf("{\"schema\":\"d1.equal.shard.v1\",\"pass\":%s,\"shard\":%u"
           ",\"seed\":%" PRIu64 ",\"attempts_per_arm\":%" PRIu64
           ",\"nominal_templates\":4,\"attempts_per_nominal_template\":%" PRIu64
           ",\"actual_attempts\":{\"baseline\":%" PRIu64 ",\"candidate\":%" PRIu64 "}"
           ",\"preflight_passed\":%s,\"preflight_in_primary\":false"
           ",\"late_early_gate_active\":false,\"stop_after_hit\":false"
           ",\"error\":",
           pass ? "true" : "false", shard, MAIN_SEED, SHARD_ATTEMPTS,
           TEMPLATE_ATTEMPTS, result->arm_attempts[0], result->arm_attempts[1],
           preflight ? "true" : "false");
    if (result->error != NULL) printf("\"%s\"", result->error); else printf("null");
    printf(",\"rows\":[");
    for (i = 0; i < result->row_count; ++i) {
        if (i != 0) putchar(',');
        print_row(&result->rows[i]);
    }
    printf("]}\n");
    free(result);
    return pass ? 0 : 1;
}

int main(int argc, char **argv) {
    if (argc == 2 && strcmp(argv[1], "--check") == 0) {
        int sha_ok = d1_selfcheck() == 1;
        int construction_ok = construction_check();
        int pass = sha_ok && construction_ok;
        printf("{\"schema\":\"d1.equal.check.v1\",\"pass\":%s"
               ",\"seed\":%" PRIu64 ",\"sha_selfcheck\":%s"
               ",\"coinbase_header_check\":%s,\"validation_only\":true"
               ",\"primary_attempts\":0,\"coinbase_bytes\":100"
               ",\"late_early_gate_active\":false}\n",
               pass ? "true" : "false", MAIN_SEED,
               sha_ok ? "true" : "false", construction_ok ? "true" : "false");
        return pass ? 0 : 1;
    }
    if (argc == 3 && strcmp(argv[1], "--shard") == 0) {
        unsigned long value;
        char *end = NULL;
        if (argv[2][0] < '0' || argv[2][0] > '9') goto usage;
        errno = 0;
        value = strtoul(argv[2], &end, 10);
        if (errno != 0 || end == argv[2] || *end != '\0' || value >= SHARDS)
            goto usage;
        return run_shard((unsigned)value);
    }
usage:
    fprintf(stderr, "Usage: %s --check | --shard 0..15\n", argv[0]);
    return 2;
}

#include "pr_rng.h"
#include "pr_sha.h"

#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define SCHEMA "prime-root-winner-class-v1"
#define SPACE (UINT64_C(1) << 32)
enum { FIRST_HEIGHT = 799937, STAGE_SIZE = 32, MODULUS = 1081, ELIGIBLE = 32768 };
enum { MAX_SLOTS = 1u << 22, PROPOSAL_LIMIT = 4096 };
enum { PREFIX_BYTES = 76, ROW_BYTES = 6 + 1 + 2 * PREFIX_BYTES + 1 };

typedef struct {
    unsigned height;
    unsigned char prefix[PREFIX_BYTES];
} Input;

typedef struct {
    uint64_t *slots;
    size_t cap, used;
} NonceSet;

typedef struct {
    uint32_t own, own_zero, swap, swap_zero;
} Bin;

typedef struct {
    uint64_t probes;
    unsigned eligible;
    Bin bins[MODULUS];
} Histogram;

typedef struct { uint32_t nonce; unsigned residue; } Probe;

static void set_nonce(unsigned char *header, uint32_t n)
{
    for (unsigned i = 0; i < 4; ++i)
        header[76 + i] = (unsigned char)(n >> (8u * i));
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

static unsigned shifted_residue(const unsigned char digest[32])
{
    unsigned residue = 0;
    for (unsigned i = 32; i > 0; --i)
        residue = (256u * residue + digest[i-1]) % MODULUS;
    return (residue + MODULUS - 1u) % MODULUS;
}

static bool load_stage(Input inputs[STAGE_SIZE], unsigned stage)
{
    for (unsigned i = 0; i < STAGE_SIZE; ++i) {
        Input *item = &inputs[i];
        item->height = FIRST_HEIGHT + stage - 1 + 2 * i;
        char row[ROW_BYTES], label[8];
        int length = snprintf(label, sizeof label, "%u\t", item->height);
        if (length != 7 || fread(row, 1, sizeof row, stdin) != sizeof row ||
            memcmp(row, label, 7) != 0 || row[ROW_BYTES - 1] != '\n' ||
            !hex_bytes(row + 7, item->prefix, PREFIX_BYTES))
            return false;
    }
    return fgetc(stdin) == EOF && !ferror(stdin);
}

static bool fresh_nonce(NonceSet *seen, PrRng *rng, uint32_t *out)
{
    for (unsigned i = 0; i < PROPOSAL_LIMIT; ++i) {
        uint32_t n = (uint32_t)pr_below(rng, SPACE);
        int inserted = reserve(seen, n);
        if (inserted < 0) return false;
        if (inserted > 0) { *out = n; return true; }
    }
    return false;
}

static bool eligible_probe(unsigned char header[80], PrRng *rng, NonceSet *seen,
                           uint64_t *count, Probe *p)
{
    unsigned char digest[32];
    do {
        if (!fresh_nonce(seen, rng, &p->nonce)) return false;
        set_nonce(header, p->nonce);
        pr_sha256d80(header, digest);
        ++*count;
    } while ((digest[31] & 0xe0u) != 0x20u);
    p->residue = shifted_residue(digest);
    return true;
}

static unsigned absolute_class(uint32_t n, unsigned displacement)
{
    return ((n % MODULUS) + displacement) % MODULUS;
}

static void record_pair(Histogram *h, const Probe pair[2])
{
    for (unsigned i = 0; i < 2; ++i) {
        unsigned own = pair[i].residue, swap = pair[1-i].residue;
        Bin *a = &h->bins[absolute_class(pair[i].nonce, own)];
        Bin *b = &h->bins[absolute_class(pair[i].nonce, swap)];
        ++a->own;
        a->own_zero += own == 0;
        ++b->swap;
        b->swap_zero += swap == 0;
    }
    h->eligible += 2;
}

static bool valid_counts(const Histogram *h)
{
    uint64_t own = 0, swap = 0, own_zero = 0, swap_zero = 0;
    for (unsigned i = 0; i < MODULUS; ++i) {
        const Bin *b = &h->bins[i];
        if (b->own_zero > b->own || b->swap_zero > b->swap) return false;
        own += b->own;
        swap += b->swap;
        own_zero += b->own_zero;
        swap_zero += b->swap_zero;
    }
    return h->eligible == ELIGIBLE && h->probes >= h->eligible &&
           own == h->eligible && swap == h->eligible && own_zero == swap_zero;
}

static bool run(const Input *item, Histogram *h)
{
    PrRng rng;
    pr_seed(&rng, ((uint64_t)item->height << 8) + 177);
    NonceSet seen = {0};
    unsigned char header[80] = {0};
    memcpy(header, item->prefix, PREFIX_BYTES);
    bool ok = true;
    while (h->eligible < ELIGIBLE) {
        Probe pair[2];
        if (!eligible_probe(header, &rng, &seen, &h->probes, &pair[0]) ||
            !eligible_probe(header, &rng, &seen, &h->probes, &pair[1])) {
            ok = false;
            break;
        }
        record_pair(h, pair);
    }
    if (seen.used != h->probes) ok = false;
    free(seen.slots);
    return ok && valid_counts(h);
}

static bool check(void)
{
    if (!pr_sha_check() || !pr_rng_check()) return false;
    unsigned char digest[32] = {0};
    if (shifted_residue(digest) != MODULUS - 1) return false;
    digest[1] = 1;
    if (shifted_residue(digest) != 255) return false;
    const Probe pair[2] = {{1080, 3}, {1, 0}};
    Histogram test = {0};
    record_pair(&test, pair);
    if (test.eligible != 2 || test.bins[2].own != 1 || test.bins[2].own_zero ||
        test.bins[1].own != 1 || test.bins[1].own_zero != 1 ||
        test.bins[1080].swap != 1 || test.bins[1080].swap_zero != 1 ||
        test.bins[4].swap != 1 || test.bins[4].swap_zero)
        return false;
    NonceSet seen = {0};
    bool ok = reserve(&seen, UINT32_MAX) == 1 && reserve(&seen, UINT32_MAX) == 0;
    for (unsigned i = 0; ok && i < 2000; ++i) ok = reserve(&seen, i) == 1;
    ok = ok && reserve(&seen, 0) == 0 && reserve(&seen, UINT32_MAX) == 0 && seen.used == 2001;
    free(seen.slots);
    return ok;
}

static bool print_header(unsigned height, const Histogram *h)
{
    if (printf("H %u %" PRIu64 " %u\n", height, h->probes, h->eligible) < 0) return false;
    for (unsigned i = 0; i < MODULUS; ++i) {
        const Bin *b = &h->bins[i];
        if (printf("C %u %" PRIu32 " %" PRIu32 " %" PRIu32 " %" PRIu32 "\n",
                   i, b->own, b->own_zero, b->swap, b->swap_zero) < 0)
            return false;
    }
    return true;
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
    if (!check()) { fputs("Winner-class preflight failed.\n", stderr); return 1; }
    if (check_only) {
        return puts("{\"schema\":\"" SCHEMA "\",\"check\":\"pass\"}") == EOF ? 1 : 0;
    }
    unsigned stage = (unsigned)(argv[2][0] - '0');
    Input inputs[STAGE_SIZE];
    if (!load_stage(inputs, stage)) { fputs("Invalid prefix input.\n", stderr); return 1; }
    Histogram *results = calloc(STAGE_SIZE, sizeof *results);
    if (!results) { fputs("Histogram allocation failed.\n", stderr); return 1; }
    bool ok = true;
    for (unsigned i = 0; i < STAGE_SIZE; ++i) {
        if (!run(&inputs[i], &results[i])) {
            fprintf(stderr, "Distinct probes unavailable or counts invalid at %u.\n", inputs[i].height);
            ok = false;
            break;
        }
    }
    if (ok) {
        for (unsigned i = 0; i < STAGE_SIZE; ++i)
            if (!print_header(inputs[i].height, &results[i])) { ok = false; break; }
        if (fflush(stdout) == EOF) ok = false;
    }
    free(results);
    return ok ? 0 : 1;
}


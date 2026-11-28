/* Rank the fixed three-root prediction on archived Bitcoin mainnet headers. */
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <openssl/sha.h>

enum { HEADER_BYTES = 80, HASH_BYTES = 32, MAX_HEADERS = 2016 };
typedef struct { unsigned char b[HASH_BYTES]; } Digest;
typedef struct { unsigned rank, votes, tie; } Score;

static void fail(const char *message)
{
    fprintf(stderr, "%s\n", message);
    exit(EXIT_FAILURE);
}

static Digest single_hash(const void *data, size_t size)
{
    Digest out;
    if (SHA256(data, size, out.b) == NULL)
        fail("SHA256 failed");
    return out;
}

static Digest header_hash(const unsigned char *header)
{
    Digest first = single_hash(header, HEADER_BYTES);
    return single_hash(first.b, HASH_BYTES);
}

static uint32_t le32(const unsigned char *p)
{
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static Digest hash_at(const unsigned char *header, uint32_t nonce)
{
    unsigned char copy[HEADER_BYTES];
    memcpy(copy, header, sizeof copy);
    for (unsigned i = 0; i < 4; ++i)
        copy[76+i] = (unsigned char)(nonce >> (8*i));
    return header_hash(copy);
}

/* SHA256d bytes represent the protocol integer in little-endian order. */
static int cmp_digest(const Digest *left, const Digest *right)
{
    for (int i = HASH_BYTES - 1; i >= 0; --i) {
        if (left->b[i] < right->b[i]) return -1;
        if (left->b[i] > right->b[i]) return 1;
    }
    return 0;
}

static void encode_hex(const unsigned char *in, char *out, int reverse)
{
    static const char hex[] = "0123456789abcdef";
    for (size_t i = 0; i < HASH_BYTES; ++i) {
        unsigned char x = in[reverse ? HASH_BYTES - 1 - i : i];
        out[2*i] = hex[x >> 4];
        out[2*i+1] = hex[x & 15u];
    }
    out[2*HASH_BYTES] = '\0';
}

static Digest verify_header(const unsigned char *header)
{
    static const Digest target = { .b = { [26] = 255, [27] = 255 } };
    Digest hash = header_hash(header);
    if (le32(header+72) != UINT32_C(0x1d00ffff))
        fail("unexpected compact target");
    if (cmp_digest(&hash, &target) > 0)
        fail("proof of work failed");
    return hash;
}

static unsigned least_of_three(const Digest values[3])
{
    unsigned best = 0;
    for (unsigned j = 1; j < 3; ++j)
        if (cmp_digest(&values[j], &values[best]) < 0)
            best = j;
    return best; /* Ties go to the lowest index in the frozen root list. */
}

static Score score_header(const unsigned char *header)
{
    static const uint32_t roots[] = {65, 130, 4160};
    static const uint32_t probes[] = {1, 194, 4096};
    static const uint32_t offsets[] = {64, 131, 4161, 4226};
    static const unsigned index[3][3] = {{0,1,2}, {1,0,3}, {2,3,0}};
    uint32_t w = le32(header+76);
    Digest neighbors[4];
    Score score = {1,0,0};
    for (unsigned j = 0; j < 4; ++j) {
        neighbors[j] = hash_at(header, w ^ offsets[j]);
        if (j > 0 && cmp_digest(&neighbors[j], &neighbors[0]) < 0)
            ++score.rank;
        for (unsigned k = 0; k < j; ++k)
            if (cmp_digest(&neighbors[k], &neighbors[j]) == 0)
                score.tie = 1;
    }
    for (unsigned i = 0; i < 3; ++i) {
        uint32_t anchor = w ^ roots[i];
        Digest actual[3], table[3];
        for (unsigned j = 0; j < 3; ++j) {
            actual[j] = hash_at(header, anchor ^ probes[j]);
            table[j] = neighbors[index[i][j]];
            if (cmp_digest(&actual[j], &table[j]) != 0)
                fail("neighbor reconstruction mismatch");
        }
        unsigned selected = least_of_three(actual);
        if (selected != least_of_three(table))
            fail("ranked candidate mismatch");
        if (selected == i)
            ++score.votes;
    }
    static const unsigned expected_votes[] = {3, 1, 0, 0};
    if (!score.tie && score.votes != expected_votes[score.rank-1])
        fail("rank-to-votes mismatch");
    return score;
}

static unsigned unhex(char c)
{
    if (c >= '0' && c <= '9') return (unsigned)(c - '0');
    if (c >= 'a' && c <= 'f') return 10u + (unsigned)(c - 'a');
    fail("bad fixture hex");
    return 0;
}

static void check(void)
{
    static const char raw[] =
        "01000000"
        "0000000000000000000000000000000000000000000000000000000000000000"
        "3ba3edfd7a7b12b27ac72c3e67768f617fc81bc3888a51323a9fb8aa4b1e5e4a"
        "29ab5f49ffff001d1dac2b7c";
    static const char expected[] =
        "000000000019d6689c085ae165831e934ff763ae46a2a6c172b3f1b60a8ce26f";
    unsigned char header[HEADER_BYTES];
    char id[65];
    if (strlen(raw) != 2*HEADER_BYTES) fail("genesis fixture size");
    for (unsigned i = 0; i < HEADER_BYTES; ++i)
        header[i] = (unsigned char)((unhex(raw[2*i]) << 4) | unhex(raw[2*i+1]));
    Digest hash = verify_header(header);
    encode_hex(hash.b, id, 1);
    Score score = score_header(header);
    if (strcmp(id, expected) || score.rank != 4 || score.votes != 0 || score.tie)
        fail("genesis verification failed");
    puts("PASS: genesis PoW, digest order and three-way equivalence.");
}

static void audit(const char *filename, unsigned first)
{
    FILE *fp = fopen(filename, "rb");
    if (!fp || fseek(fp, 0, SEEK_END)) fail("cannot open headers");
    long bytes = ftell(fp);
    if (bytes <= 0 || bytes > MAX_HEADERS*HEADER_BYTES || bytes % HEADER_BYTES)
        fail("invalid header file size");
    rewind(fp);
    unsigned char *data = malloc((size_t)bytes);
    if (!data || fread(data, 1, (size_t)bytes, fp) != (size_t)bytes ||
        fgetc(fp) != EOF || ferror(fp) || fclose(fp))
        fail("cannot read headers");
    unsigned count = (unsigned)(bytes / HEADER_BYTES);
    if (first >= MAX_HEADERS || count > MAX_HEADERS-first)
        fail("header height out of bounds");
    char ranks[MAX_HEADERS+1], votes[MAX_HEADERS+1];
    char first_prev[65], last_hash[65], dataset_sha[65];
    Digest previous = {{0}}, dataset = single_hash(data, (size_t)bytes);
    unsigned ties = 0;
    encode_hex(data+4, first_prev, 1);
    for (unsigned i = 0; i < count; ++i) {
        const unsigned char *header = data+(size_t)i*HEADER_BYTES;
        if (i && memcmp(header+4, previous.b, HASH_BYTES))
            fail("broken header chain");
        previous = verify_header(header);
        Score s = score_header(header);
        ranks[i] = (char)('0'+s.rank);
        votes[i] = (char)('0'+s.votes);
        ties += s.tie;
    }
    ranks[count] = votes[count] = '\0';
    encode_hex(previous.b, last_hash, 1);
    encode_hex(dataset.b, dataset_sha, 0);
    printf("{\"first_height\":%u,\"last_height\":%u,\"first_prev\":\"%s\","
           "\"last_hash\":\"%s\",\"ranks\":\"%s\",\"votes\":\"%s\","
           "\"ties\":%u,\"accepted_proofs\":%u,\"dataset_sha256\":\"%s\"}\n",
           first,first+count-1,first_prev,last_hash,ranks,votes,ties,count,dataset_sha);
    free(data);
}

int main(int argc, char **argv)
{
    if (argc == 2 && strcmp(argv[1], "check") == 0) {
        check();
        return EXIT_SUCCESS;
    }
    if (argc != 3) fail("usage: audit headers.bin FIRST_HEIGHT | audit check");
    char *end;
    errno = 0;
    unsigned long h = strtoul(argv[2], &end, 10);
    if (errno || *end || end == argv[2] || h >= MAX_HEADERS)
        fail("invalid first height");
    audit(argv[1], (unsigned)h);
    return EXIT_SUCCESS;
}

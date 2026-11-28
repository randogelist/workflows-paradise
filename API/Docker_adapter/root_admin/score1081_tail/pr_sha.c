#include "pr_sha.h"

#include <limits.h>
#include <stdint.h>
#include <string.h>

_Static_assert(CHAR_BIT == 8, "Bitcoin headers require 8-bit bytes");

/* FIPS 180-4, sections 4.2.2, 5.3.3 and 6.2.2. */
static const uint32_t initial[8] = {
    0x6a09e667u, 0xbb67ae85u, 0x3c6ef372u, 0xa54ff53au,
    0x510e527fu, 0x9b05688cu, 0x1f83d9abu, 0x5be0cd19u
};

static const uint32_t constants[64] = {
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

static uint32_t rotate_right(uint32_t x, unsigned n)
{
    return (x >> n) | (x << (32u - n));
}

static uint32_t load_be32(const unsigned char *src)
{
    return ((uint32_t)src[0] << 24) | ((uint32_t)src[1] << 16) |
           ((uint32_t)src[2] << 8) | (uint32_t)src[3];
}

static void store_be32(unsigned char *dst, uint32_t x)
{
    dst[0] = (unsigned char)(x >> 24);
    dst[1] = (unsigned char)(x >> 16);
    dst[2] = (unsigned char)(x >> 8);
    dst[3] = (unsigned char)x;
}

static void compress(uint32_t state[8], const unsigned char block[64])
{
    uint32_t word[64];
    for (unsigned i = 0; i < 16; ++i) {
        word[i] = load_be32(block + 4 * i);
    }
    for (unsigned i = 16; i < 64; ++i) {
        uint32_t x = word[i - 15], y = word[i - 2];
        uint32_t sigma0 = rotate_right(x, 7) ^ rotate_right(x, 18) ^ (x >> 3);
        uint32_t sigma1 = rotate_right(y, 17) ^ rotate_right(y, 19) ^ (y >> 10);
        word[i] = word[i - 16] + sigma0 + word[i - 7] + sigma1;
    }

    uint32_t a = state[0], b = state[1], c = state[2], d = state[3];
    uint32_t e = state[4], f = state[5], g = state[6], h = state[7];
    for (unsigned i = 0; i < 64; ++i) {
        uint32_t sigma1 = rotate_right(e, 6) ^ rotate_right(e, 11) ^ rotate_right(e, 25);
        uint32_t choose = (e & f) ^ (~e & g);
        uint32_t tmp1 = h + sigma1 + choose + constants[i] + word[i];
        uint32_t sigma0 = rotate_right(a, 2) ^ rotate_right(a, 13) ^ rotate_right(a, 22);
        uint32_t majority = (a & b) ^ (a & c) ^ (b & c);
        uint32_t tmp2 = sigma0 + majority;
        h = g;
        g = f;
        f = e;
        e = d + tmp1;
        d = c;
        c = b;
        b = a;
        a = tmp1 + tmp2;
    }
    state[0] += a;
    state[1] += b;
    state[2] += c;
    state[3] += d;
    state[4] += e;
    state[5] += f;
    state[6] += g;
    state[7] += h;
}

void pr_sha256d80(const unsigned char header[80], unsigned char raw_digest[32])
{
    uint32_t state[8];
    unsigned char tail[64] = {0};
    unsigned char second[64] = {0};

    memcpy(state, initial, sizeof state);
    compress(state, header);
    memcpy(tail, header + 64, 16);
    tail[16] = 0x80;
    store_be32(tail + 60, 80u * 8u);
    compress(state, tail);

    for (unsigned i = 0; i < 8; ++i) {
        store_be32(second + 4 * i, state[i]);
    }
    second[32] = 0x80;
    store_be32(second + 60, 32u * 8u);
    memcpy(state, initial, sizeof state);
    compress(state, second);
    for (unsigned i = 0; i < 8; ++i) {
        store_be32(raw_digest + 4 * i, state[i]);
    }
}

bool pr_sha_check(void)
{
    /* Mainnet block zero. The conventional display hash reverses these bytes. */
    static const unsigned char genesis[80] = {
        0x01, [36] = 0x3b, 0xa3, 0xed, 0xfd, 0x7a, 0x7b, 0x12, 0xb2,
        0x7a, 0xc7, 0x2c, 0x3e, 0x67, 0x76, 0x8f, 0x61,
        0x7f, 0xc8, 0x1b, 0xc3, 0x88, 0x8a, 0x51, 0x32,
        0x3a, 0x9f, 0xb8, 0xaa, 0x4b, 0x1e, 0x5e, 0x4a,
        0x29, 0xab, 0x5f, 0x49, 0xff, 0xff, 0x00, 0x1d,
        0x1d, 0xac, 0x2b, 0x7c
    };
    static const unsigned char expected[32] = {
        0x6f, 0xe2, 0x8c, 0x0a, 0xb6, 0xf1, 0xb3, 0x72,
        0xc1, 0xa6, 0xa2, 0x46, 0xae, 0x63, 0xf7, 0x4f,
        0x93, 0x1e, 0x83, 0x65, 0xe1, 0x5a, 0x08, 0x9c,
        0x68, 0xd6, 0x19, 0x00, 0x00, 0x00, 0x00, 0x00
    };
    unsigned char result[32];
    pr_sha256d80(genesis, result);
    return memcmp(result, expected, sizeof result) == 0;
}

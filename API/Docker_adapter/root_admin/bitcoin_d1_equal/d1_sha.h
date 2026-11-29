#ifndef D1_SHA_H
#define D1_SHA_H

/* The persistent SHA256_CTX API is used intentionally for a cached midstate.
 * Both benchmark arms use precisely this same backend. */
#ifndef OPENSSL_API_COMPAT
#define OPENSSL_API_COMPAT 0x10100000L
#endif
#include <openssl/sha.h>
#include <stdint.h>

typedef struct {
    unsigned char header[80];
    SHA256_CTX prefix;
} D1Context;

/* Cache the first 64 bytes. The header's original nonce is ignored by hash(). */
void d1_prepare(D1Context *ctx, const unsigned char header[80]);
void d1_hash(D1Context *ctx, uint32_t nonce, unsigned char out[32]);

/* Interpret raw SHA256d bytes as Bitcoin's little-endian integer. */
int d1_target(const unsigned char raw[32]);

/* Sound known-bit overapproximation for numeric nonces
 * [base, base + 2^free_bits), where base is aligned and 0 <= free_bits <= 32.
 * Return 1 only on a contradiction with the necessary D1 gate; 0 is UNKNOWN.
 * Invalid cube arguments also return UNKNOWN. No candidate is sampled here.
 * rounds, if non-NULL, receives the number of abstract rounds evaluated.
 * Construction/checking costs belong in the structural arm's elapsed time.
 */
int d1_mask_exclude(const D1Context *ctx, uint32_t base,
                    unsigned free_bits, unsigned *rounds);

/* Run only on the authorized benchmark host. Returns 1 on success, 0 on error.
 * Tests are validation work, not primary benchmark candidate attempts. */
int d1_selfcheck(void);

#endif

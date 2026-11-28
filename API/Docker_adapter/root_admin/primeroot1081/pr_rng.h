#ifndef PR_RNG_H
#define PR_RNG_H

#include <stdbool.h>
#include <stdint.h>

typedef struct {
    uint32_t words[624];
    unsigned index;
} PrRng;

void pr_seed(PrRng *rng, uint64_t seed);
uint32_t pr_u32(PrRng *rng);
/* Precondition: 1 <= bound <= 2^32. Matches random.Random.randrange(bound). */
uint64_t pr_below(PrRng *rng, uint64_t bound);
/* Matches random.Random.getrandbits(184).to_bytes(23, "little"). */
void pr_bytes184(PrRng *rng, unsigned char out[23]);
bool pr_rng_check(void);

#endif

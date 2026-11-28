#ifndef PR_SHA_H
#define PR_SHA_H

#include <stdbool.h>

/* Accepts 80 serialized header bytes. Returns SHA-256 output byte order. */
void pr_sha256d80(const unsigned char header[80], unsigned char raw_digest[32]);
bool pr_sha_check(void);

#endif

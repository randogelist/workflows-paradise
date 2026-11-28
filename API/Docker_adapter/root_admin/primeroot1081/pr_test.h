#ifndef PR_TEST_H
#define PR_TEST_H

#include <stdbool.h>
#include <stdint.h>

/* Print the paired results. True means valid counts, more rule hits, and
   one-sided exact conditional binomial p <= 0.05. No pairs returns false. */
bool pr_report(const char *label, uint32_t pairs, uint32_t rule_only,
               uint32_t control_only, uint32_t both);
bool pr_stats_check(void);

#endif

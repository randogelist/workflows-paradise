#include "pr_test.h"

#include <float.h>
#include <inttypes.h>
#include <math.h>
#include <stdio.h>

/* Binomial(n, 1/2) right-tail mass divided by the first mass in that
   tail. The initial index is at or above the upper mode, so these
   terms decrease. Their remaining sum has a geometric upper bound. */
static long double scaled_right_tail(uint32_t n, uint32_t first)
{
    long double term = 1.0L;
    long double sum = 1.0L;

    for (uint32_t j = first; j < n; ++j) {
        long double remaining_bound = term * (n - j) / (2.0L * j + 1.0L - n);
        if (remaining_bound <= LDBL_EPSILON * sum)
            break;
        term *= (long double)(n - j) / (j + 1.0L);
        sum += term;
    }
    return sum;
}

/* log of the mass ratio P(X=k)/P(X=mode). Near the mode log1p avoids
   subtracting large log-factorials at the significance threshold. */
static long double log_mode_ratio(uint32_t n, uint32_t mode, uint32_t k)
{
    if ((long double)(k - mode) <= 8.0L * sqrtl(n + 1.0L)) {
        long double result = 0.0L;
        for (uint32_t j = mode; j < k; ++j)
            result += log1pl((n - 2.0L * j - 1.0L) / (j + 1.0L));
        return result;
    }
    return (lgammal(mode + 1.0L) - lgammal(k + 1.0L))
         + (lgammal((n - mode) + 1.0L) - lgammal((n - k) + 1.0L));
}

/* Natural logarithm of the inclusive, one-sided exact-binomial tail.
   mode_scale is the total mass measured in units of the upper mode. */
static long double paired_log_p(uint32_t rule_only, uint32_t control_only)
{
    uint32_t n = rule_only + control_only;
    if (rule_only == 0)
        return 0.0L;
    uint32_t mode = n / 2 + n % 2;
    bool complement = rule_only <= n / 2;
    uint32_t k = complement ? n - rule_only + 1 : rule_only;
    long double mode_scale = 2.0L * scaled_right_tail(n, mode);
    if (n % 2 == 0)
        mode_scale -= 1.0L;
    long double log_tail = log_mode_ratio(n, mode, k)
                         + logl(scaled_right_tail(n, k) / mode_scale);
    return complement ? log1pl(-expl(log_tail)) : log_tail;
}

bool pr_report(const char *label, uint32_t pairs, uint32_t rule_only,
               uint32_t control_only, uint32_t both)
{
    uint64_t counted = (uint64_t)rule_only + control_only + both;
    if (label == NULL || pairs == 0 || counted > pairs) {
        fprintf(stderr, "Invalid paired counts or label for %s\n",
                label == NULL ? "(null)" : label);
        return false;
    }

    long double log_p = paired_log_p(rule_only, control_only);
    long double difference = ((long double)rule_only - control_only) / pairs;
    bool passes = rule_only > control_only && log_p <= logl(0.05L);
    /* Keep the displayed p-value meaningful even below the exponent range
       of long double. Its base-10 exponent fits in a long long for uint32 n. */
    long double ln10 = logl(10.0L);
    long long exponent = (long long)floorl(log_p / ln10);
    long double mantissa = expl(log_p - exponent * ln10);
    printf("%s pairs=%" PRIu32 " rule_only=%" PRIu32 " control_only=%" PRIu32
           " both=%" PRIu32 " neither=%" PRIu32 " rule_hits=%" PRIu32
           " control_hits=%" PRIu32 " paired_difference=%.12Lg"
           " p_one_sided=%.12Lfe%+lld pass=%s\n",
           label, pairs, rule_only, control_only, both, (uint32_t)(pairs - counted),
           rule_only + both, control_only + both, difference, mantissa, exponent,
           passes ? "yes" : "no");
    return passes;
}

bool pr_stats_check(void)
{
    /* (8,2) is just above 5%, (9,2) is below it. (2,8) checks that
       reflection uses a strict lower complement for the inclusive tail. */
    const struct {
        uint32_t rule_only;
        uint32_t control_only;
        long double expected_p;
    } cases[] = {
        {0, 0, 1.0L}, {0, 10, 1.0L}, {3, 0, 0.125L},
        {5, 5, 638.0L / 1024.0L}, {5, 4, 0.5L},
        {8, 2, 56.0L / 1024.0L}, {9, 2, 67.0L / 2048.0L},
        {2, 8, 1013.0L / 1024.0L}
    };
    for (size_t i = 0; i < sizeof(cases) / sizeof(cases[0]); ++i) {
        long double actual = expl(paired_log_p(cases[i].rule_only, cases[i].control_only));
        if (!(fabsl(actual - cases[i].expected_p) <= 64.0L * LDBL_EPSILON))
            return false;
    }
    /* This also exercises the log-factorial branch beyond direct exponent range. */
    long double all_hits = paired_log_p(100000, 0);
    return fabsl(all_hits + 100000.0L * logl(2.0L))
        <= 512.0L * LDBL_EPSILON * fabsl(all_hits);
}

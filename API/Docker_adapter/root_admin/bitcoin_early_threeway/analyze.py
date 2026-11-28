"""Analyze the early mainnet ranking audit.

Usage: python3 analyze.py report.json  (use - to read JSON from stdin).
Input is a list of native shards or an object with a shards list. The fixed
cohort is heights 1 through 2015. Each character of ranks/votes is one block.
"""

import argparse
import json
import math
import sys
from pathlib import Path


FIRST = 1
LAST = 2015
GENESIS = "000000000019d6689c085ae165831e934ff763ae46a2a6c172b3f1b60a8ce26f"
FINAL_HASH = "00000000693067b0e6b440bc51450b9f3850561b07f6d3c021c54fbd6abb9763"
VOTES_BY_RANK = {"1": "3", "2": "1", "3": "0", "4": "0"}


def unpack(report):
    shards = report.get("shards") if isinstance(report, dict) else report
    if not isinstance(shards, list) or not shards:
        raise ValueError("expected a nonempty list of shards")
    for shard in shards:
        if not isinstance(shard, dict):
            raise ValueError("expected a shard object")
        if any(type(shard.get(key)) is not int for key in ("first_height", "last_height", "ties")):
            raise ValueError("each shard needs integer heights and tie count")

    expected_height = FIRST
    check_links = any("first_prev" in s or "last_hash" in s for s in shards)
    previous_hash = GENESIS
    ranks, votes = [], []
    tie_count = 0
    for shard in sorted(shards, key=lambda s: s["first_height"]):
        first, last = shard["first_height"], shard["last_height"]
        if first != expected_height or not first <= last <= LAST:
            raise ValueError(f"gap, overlap or out-of-range heights at {first}..{last}")
        count = last - first + 1
        rank_string, vote_string = shard.get("ranks"), shard.get("votes")
        for digits, allowed in ((rank_string, "1234"), (vote_string, "0123")):
            if not isinstance(digits, str) or len(digits) != count or set(digits) - set(allowed):
                raise ValueError(f"invalid rank or vote encoding at heights {first}..{last}")
        if not 0 <= shard["ties"] <= count:
            raise ValueError(f"invalid tie count at heights {first}..{last}")
        if not shard["ties"] and any(VOTES_BY_RANK[r] != v for r, v in zip(rank_string, vote_string)):
            raise ValueError(f"rank-vote mismatch at heights {first}..{last}")
        if "accepted_proofs" in shard and shard["accepted_proofs"] != count:
            raise ValueError(f"proof count mismatch at heights {first}..{last}")
        if check_links:
            if shard.get("first_prev") != previous_hash or not shard.get("last_hash"):
                raise ValueError(f"broken native shard boundary at height {first}")
            previous_hash = shard["last_hash"]
        ranks.append(rank_string)
        votes.append(vote_string)
        tie_count += shard["ties"]
        expected_height = last + 1
    if expected_height != LAST + 1:
        raise ValueError("incomplete cohort")
    if check_links and previous_hash != FINAL_HASH:
        raise ValueError("last native shard hash differs from the pinned height-2015 hash")
    return "".join(ranks), "".join(votes), tie_count


def describe(first, ranks, votes):
    n = len(ranks)
    total = sum(int(vote) for vote in votes)
    return {
        "first_height": first, "last_height": first + n - 1, "blocks": n,
        "central_digest_ranks_1_to_4": [ranks.count(str(i)) for i in range(1, 5)],
        "correct_root_choices": total, "possible_reverse_starts": 3 * n,
        "mean_block_score": total / (3 * n),
    }


def chance_test(n, observed):
    # Integer coefficients of P=(2+z+z^3)^n, from
    # (2+z+z^3)P' = n(1+3z^2)P. Denominator 4^n counts all rank assignments.
    denominator = 4**n
    older, previous, coefficient = 0, 0, 2**n
    cumulative = tail = 0
    low = high = None
    for k in range(3 * n + 1):
        if k:
            numerator = (n - k + 1) * coefficient + (3 * n - k + 3) * older
            new_coefficient, remainder = divmod(numerator, 2 * k)
            if remainder or new_coefficient < 0:
                raise ArithmeticError("invalid null coefficient")
            older, previous, coefficient = previous, coefficient, new_coefficient
        cumulative += coefficient
        if k >= observed:
            tail += coefficient
        if low is None and 40 * cumulative >= denominator:
            low = k
        if high is None and 40 * cumulative >= 39 * denominator:
            high = k
    if cumulative != denominator:
        raise ArithmeticError("incorrect total null probability")
    return {
        "null": "independent, exchangeable, tie-free ranks for the four digests per block",
        "one_sided_p_at_least_observed": tail / denominator,
        "exact_tail_numerator": str(tail), "exact_tail_denominator": str(denominator),
        "null_mean_score": 1 / 3,
        "null_95pct_reference_score_quantiles": [low / (3 * n), high / (3 * n)],
        "one_sided_95pct_upper_mean_assuming_independent_blocks_hoeffding":
            min(1.0, observed / (3 * n) + math.sqrt(math.log(20) / (2 * n))),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", help="path to report JSON, or - for stdin")
    args = parser.parse_args()
    try:
        raw = sys.stdin.read() if args.report == "-" else Path(args.report).read_text(encoding="utf-8")
        ranks, votes, ties = unpack(json.loads(raw))
    except (ValueError, OSError) as exc:
        parser.exit(2, f"Invalid report: {exc}\n")
    full = describe(FIRST, ranks, votes)
    split = len(ranks) // 2
    result = {
        "cohort": full,
        "descriptive_halves": [
            describe(FIRST, ranks[:split], votes[:split]),
            describe(FIRST + split, ranks[split:], votes[split:]),
        ],
        "blocks_with_ties": ties,
        "inference": {"unavailable": "the prespecified rank null requires tie-free digests"}
            if ties else chance_test(len(ranks), full["correct_root_choices"]),
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()

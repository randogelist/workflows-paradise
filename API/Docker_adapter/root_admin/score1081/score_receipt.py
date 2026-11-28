"""Validate the two-stage prime-root score receipt and compute its fixed decisions."""

import json
from math import erfc, sqrt


N = 1 << 20
B = N // 2
SEEDS = (0xC0111747, 0xD0111747)
ARMS = ("own", "swap", "uniform")
COMPARISONS = ("own_minus_swap", "own_minus_uniform")
STAGE_COUNTS = ("first_queries", "first_hits", "logical_hashes_per_arm",
                "unique_followups", "physical_sha256d")
MOMENTS = ("sum_k", "sum_k_sq", "sum_hits", "sum_hits_sq")


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _unique_object(pairs):
    obj = dict(pairs)
    _require(len(obj) == len(pairs), "Duplicate JSON field")
    return obj


def _integer_token(value):
    _require(len(value) <= 21, "Integer too large")
    return int(value)


def _reject_number(_):
    raise ValueError("Expected an integer")


def _shape(obj, names):
    _require(type(obj) is dict and obj.keys() == set(names), "Unexpected evidence fields")


def _integer(value, lo=0, hi=(1 << 64) - 1):
    _require(type(value) is int and lo <= value <= hi, "Integer outside valid range")
    return value


def _two(items):
    _require(type(items) is list and len(items) == 2, "Expected two stages")
    return items


def _test(total, squares, own, control, limit):
    # limit is the maximum absolute difference for a whole two-header block.
    _require(total == own - control, "Paired sum differs from arm totals")
    _require((squares - total) % 2 == 0, "Invalid second-moment parity")
    # Integer convexity: minimum squares at adjacent values about the mean.
    q, r = divmod(abs(total), B)
    minimum = B * q * q + r * (2 * q + 1)
    # Maximum squares at endpoints +/-limit, with at most one interior value.
    r = (total + limit * B) % (2 * limit)
    maximum = B * limit * limit - r * (2 * limit - r)
    # Summed |own-control| cannot exceed the total available successes or failures.
    max_abs_sum = min(own + control, 2 * limit * B - own - control)
    _require(minimum <= squares <= min(maximum, limit * max_abs_sum),
             "Impossible paired second moment")
    # All products remain integers until the final standard-error calculation.
    scatter = B * squares - total * total
    standard_error_total = sqrt(scatter / (B - 1))
    z = total / standard_error_total if scatter else None
    p = erfc(z / sqrt(2.0)) / 2.0 if scatter else None
    return {"delta_per_header": total / N, "se_per_header": standard_error_total / N,
            "z": z, "p_one_sided": p,
            "positive_significant": p is not None and total > 0 and p <= 0.05}


def _stage(data, stage, seed):
    _shape(data, ("stage", "seed", "n", "blocks", *STAGE_COUNTS, "arms", "blocks_delta"))
    _integer(data["stage"], stage, stage)
    _integer(data["n"], N, N)
    _integer(data["blocks"], B, B)
    if type(data["seed"]) is str:
        _require(data["seed"] == hex(seed), "Incorrect seed")
    else:
        _integer(data["seed"], seed, seed)
    counts = {key: _integer(data[key]) for key in STAGE_COUNTS}
    first = counts["first_queries"]
    unique = counts["unique_followups"]
    _require(first >= counts["first_hits"] + N and counts["logical_hashes_per_arm"] == first + N
             and N <= unique <= 3 * N and counts["physical_sha256d"] == first + unique,
             "Inconsistent physical or logical hash counts")
    _shape(data["arms"], ARMS)
    arms = {}
    for arm in ARMS:
        raw = data["arms"][arm]
        _shape(raw, ("sum_k", "hits"))
        hits = _integer(raw["hits"], 0, N)
        score = _integer(raw["sum_k"], 8 * hits, 7 * N + hits)
        arms[arm] = {"sum_k": score, "hits": hits}
    _shape(data["blocks_delta"], COMPARISONS)
    moments, comparisons = {}, {}
    for name, control_name in zip(COMPARISONS, ARMS[1:]):
        raw = data["blocks_delta"][name]
        _shape(raw, MOMENTS)
        m = {"sum_k": _integer(raw["sum_k"], -16 * B, 16 * B),
             "sum_k_sq": _integer(raw["sum_k_sq"], 0, 256 * B),
             "sum_hits": _integer(raw["sum_hits"], -2 * B, 2 * B),
             "sum_hits_sq": _integer(raw["sum_hits_sq"], 0, 4 * B)}
        moments[name] = m
        tests = {}
        for key, arm_field, per_header, label in (
                ("sum_k", "sum_k", 8, "score"), ("sum_hits", "hits", 1, "hits")):
            tests[label] = _test(m[key], m[key + "_sq"], arms["own"][arm_field],
                                 arms[control_name][arm_field], 2 * per_header)
            # Each header comparing different values needs an extra physical query.
            # For a two-header block x,y, (x+y)^2 <= 2(x^2+y^2).
            _require(abs(m[key]) <= (unique - N) * per_header and
                     m[key + "_sq"] <= 2 * (unique - N) * per_header ** 2,
                     "Too few distinct queries for observed differences")
        comparisons[name] = tests
    return {"stage": stage, "seed": seed, "n": N, "blocks": B, **counts,
            "arms": arms, "blocks_delta": moments, "comparisons": comparisons}


def verify_output(output: str) -> dict:
    """Read only the inner worker JSON. Reject duplicate keys or inconsistent evidence."""
    _require(type(output) is str and len(output) <= 16384 and output.isascii(),
             "Invalid score output")
    try:
        raw = json.loads(output, object_pairs_hook=_unique_object, parse_int=_integer_token,
                         parse_float=_reject_number, parse_constant=_reject_number)
    except RecursionError as error:
        raise ValueError("Excessive JSON nesting") from error
    _shape(raw, ("schema", "stages", "parallel", "joint_alive_ns"))
    _require(raw["schema"] == "prime-root-score-v2", "Wrong score evidence schema")
    stages = [_stage(item, i, SEEDS[i - 1]) for i, item in enumerate(_two(raw["stages"]), 1)]
    joint = _integer(raw["joint_alive_ns"])
    parallel = []
    for i, item in enumerate(_two(raw["parallel"]), 1):
        _shape(item, ("stage", "pid", "start_ns", "end_ns"))
        _integer(item["stage"], i, i)
        pid = _integer(item["pid"], 1)
        start, end = _integer(item["start_ns"]), _integer(item["end_ns"])
        _require(start <= joint <= end, "Stages do not share the observed live interval")
        parallel.append({"stage": i, "pid": pid, "start_ns": start, "end_ns": end})
    _require(parallel[0]["pid"] != parallel[1]["pid"], "Expected two distinct processes")
    score_replicates = all(s["comparisons"][name]["score"]["positive_significant"]
                           for s in stages for name in COMPARISONS)
    hits_confirmed = score_replicates and all(stages[1]["comparisons"][name]["hits"]
                                              ["positive_significant"] for name in COMPARISONS)
    return {"schema": "prime-root-score-v2", "stages": stages, "parallel": parallel,
            "joint_alive_ns": joint, "score_replicates": score_replicates,
            "proxy_hit_confirmed": hits_confirmed}

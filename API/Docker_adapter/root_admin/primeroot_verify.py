"""Validate the complete stdout of one prime-root-1081-v1 --run invocation."""

from decimal import Decimal, localcontext
from math import comb
import re


ELIGIBLE = 1 << 19
_STAGE = ("first_queries", "first_hits", "eligible", "logical_hashes_per_arm", "unique_hashes")
_COUNTS = ("pairs", "rule_only", "control_only", "both", "neither", "rule_hits", "control_hits")
_EXTRA = ("paired_difference", "p_one_sided", "pass")
_UINT = re.compile(r"0|[1-9][0-9]{0,19}")
_DIFF = re.compile(r"-?(?:0|1|0?\.[0-9]{1,16}|[1-9](?:\.[0-9]{1,16})?e-[0-9]{2})")
_PROB = re.compile(r"(?:[1-9]|10)\.[0-9]{12}e[+-][0-9]{1,6}")
_CUTOFF = Decimal("0.05")


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _fields(line, label, names):
    tokens = line.split(" ")
    _require(len(tokens) == len(names) + 1 and tokens[0] == label, "Unexpected report line")
    values = {}
    for token, name in zip(tokens[1:], names):
        key, equals, value = token.partition("=")
        _require(key == name and equals == "=" and value, "Unexpected report field")
        values[name] = value
    return values


def _uint(value):
    _require(_UINT.fullmatch(value), "Invalid unsigned count")
    number = int(value)
    _require(number < 1 << 64, "Count out of range")
    return number


def _p_value(wins, losses):
    """Inclusive Bin(wins+losses,1/2) upper tail, with exact initial mass."""
    if not wins:
        return Decimal(1)
    n = wins + losses
    reflect = wins <= n // 2
    k = n - wins + 1 if reflect else wins
    term = Decimal(comb(n, k)) / Decimal(1 << n)
    total = term
    for j in range(k, n):
        # Successive ratios decrease. This bounds the entire omitted tail.
        if term * (n - j) <= total * Decimal("1e-31") * (2 * j + 1 - n):
            break
        term = term * (n - j) / (j + 1)
        total += term
    return 1 - total if reflect else total


def _passes(wins, losses, p):
    if wins <= losses:
        return False
    if abs(p - _CUTOFF) > Decimal("1e-27"):
        return p <= _CUTOFF
    # Settle a numerically indistinguishable threshold by integer arithmetic.
    n = wins + losses
    term = numerator = comb(n, wins)
    denominator = 1 << n
    for j in range(wins, n):
        if 20 * numerator > denominator:
            return False
        term = term * (n - j) // (j + 1)
        numerator += term
    return 20 * numerator <= denominator


def _comparison(line, label):
    fields = _fields(line, label, _COUNTS + _EXTRA)
    counts = {key: _uint(fields[key]) for key in _COUNTS}
    n, wins, losses, both, neither, rule, control = (counts[key] for key in _COUNTS)
    _require(n == ELIGIBLE and wins + losses + both + neither == n
             and rule == wins + both and control == losses + both, "Inconsistent paired counts")
    _require(_DIFF.fullmatch(fields["paired_difference"]) and _PROB.fullmatch(fields["p_one_sided"]),
             "Invalid decimal field")
    difference = (Decimal(wins) - losses) / n
    shown_difference = Decimal(fields["paired_difference"])
    _require(shown_difference == Decimal(format(difference, ".12g")), "Incorrect paired difference")
    shown_p = Decimal(fields["p_one_sided"])
    p = _p_value(wins, losses)
    # Allow C's rounded mantissa and long-double log-gamma error in remote tails.
    _require(0 < shown_p <= 1 and abs(shown_p - p) <= p * Decimal("1e-11"),
             "Incorrect one-sided probability")
    passed = _passes(wins, losses, p)
    _require(fields["pass"] == ("yes" if passed else "no"), "Incorrect paired decision")
    return {**counts, "paired_difference": float(difference),
            "p_one_sided": str(shown_p), "pass": passed}


def verify_output(text: str) -> dict:
    """Return validated, whitelisted evidence or raise ValueError."""
    _require(isinstance(text, str) and len(text) <= 4096 and text.isascii(), "Invalid report")
    lines = text.replace("\r\n", "\n").removesuffix("\n").split("\n")
    _require(len(lines) == 8 and lines[0] == "Preflight passed.", "Incomplete or extra report lines")
    result = {}
    passed = True
    with localcontext() as ctx:
        ctx.prec = 40
        ctx.Emin, ctx.Emax = -999999, 999999
        for stage, offset in ((1, 1), (2, 4)):
            fields = _fields(lines[offset], f"stage={stage}", _STAGE)
            counts = {key: _uint(fields[key]) for key in _STAGE}
            first, hits, n, logical, unique = (counts[key] for key in _STAGE)
            _require(n == ELIGIBLE and hits + n <= first and logical == first + n,
                     "Inconsistent stage counts")
            uniform = _comparison(lines[offset + 1], "feedback_vs_uniform")
            swapped = _comparison(lines[offset + 2], "feedback_vs_swapped")
            _require(uniform["rule_hits"] == swapped["rule_hits"], "Inconsistent shared arm")
            # A pair with differing outcomes necessarily used different headers.
            extra = sum(max(uniform[key], swapped[key]) for key in ("rule_only", "control_only"))
            _require(logical + extra <= unique <= first + 3 * n, "Inconsistent unique hash count")
            result[f"stage{stage}"] = {**counts, "feedback_vs_uniform": uniform,
                                      "feedback_vs_swapped": swapped}
            passed = passed and uniform["pass"] and swapped["pass"]
    criterion = "met" if passed else "not_met"
    _require(lines[7] == "replication_criterion=" + criterion, "Incorrect replication criterion")
    return {**result, "replication_criterion": criterion}

"""Score archived winner-class predictions after both predictor processes terminate."""

from fractions import Fraction
import importlib.util
import json
import math
from pathlib import Path
import re


_DIR = Path(__file__).resolve().parent
_SOURCE = _DIR.parent / "historical1081" / "historical_verify.py"
if not _SOURCE.is_file() and _DIR.name == "ci" and _DIR.parent.name == "winner-class":
    _SOURCE = _DIR.parent.parent / "historical-replay" / "ci" / "historical_verify.py"
_spec = importlib.util.spec_from_file_location("_pinned_historical_verify", _SOURCE)
_hist = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_hist)
verify_headers = _hist.verify_headers


TAG = "prime-root-winner-class-v1"
MOD = 1081
L = 32768
FRESH = (1 << 32) - 1
MAX_PROBES = 3145728
ARMS = ("own", "swap")
CONTRASTS = ("own_minus_swap", "own_minus_uniform")
COUNTS = ("own", "own_zero", "swap", "swap_zero", "own_total", "swap_total",
          "own_zero_total", "swap_zero_total")
ROW_COLUMNS = ("height", "winner_class", "class_size", "first_queries", "eligible", *COUNTS,
               "own_relative_likelihood", "swap_relative_likelihood", "own_winner_probability",
               "swap_winner_probability", "histogram_sha256")
_SHA = re.compile(r"[0-9a-f]{64}")
_need, _shape, _array, _int = _hist._need, _hist._shape, _hist._array, _hist._int


def _sha(value):
    _need(type(value) is str and _SHA.fullmatch(value), "Invalid histogram digest")
    return value


def _test(diffs):
    m = len(diffs)
    total = sum(diffs)
    scatter = m*sum(d*d for d in diffs) - total*total
    se_total = math.sqrt(float(scatter/(m-1)))
    mean, se = float(total/m), se_total/m
    t = float(total)/se_total if scatter else None
    p = _hist._student_upper(t, m-1) if scatter else None
    width = 2.039513446396408*se
    return {"mean_difference": mean, "se": se, "t": t, "df": m-1, "p_one_sided": p,
            "ci95": [mean-width, mean+width] if scatter else None,
            "positive_significant": p is not None and total > 0 and p <= 0.05}


def _row(raw, header):
    _shape(raw, ("height","winner_class","first_queries","eligible", *COUNTS, "histogram_sha256"))
    height = _int(raw["height"], header["height"], header["height"])
    winner_class = header["nonce"] % MOD
    _int(raw["winner_class"], winner_class, winner_class)
    queries = _int(raw["first_queries"], L, MAX_PROBES)
    _int(raw["eligible"], L, L)
    h = _sha(raw["histogram_sha256"])
    class_size = (FRESH - winner_class)//MOD + 1
    rel = {}
    for a in ARMS:
        _int(raw[a + "_total"], L, L)
        all_zero = _int(raw[a + "_zero_total"], 0, L)
        matches = _int(raw[a], 0, L)
        zero = _int(raw[a + "_zero"], max(0, matches+all_zero-L), min(matches, all_zero))
        # Only a zero displacement removes the current probe from this action class.
        rel[a] = Fraction(FRESH, L)*(Fraction(matches-zero, class_size)+Fraction(zero, class_size-1))
    _need(raw["own_zero_total"] == raw["swap_zero_total"], "Swap did not preserve zero residues")
    compact = [height, winner_class, class_size, queries, L, *(raw[k] for k in COUNTS),
               *(float(rel[a]) for a in ARMS), *(float(rel[a]/FRESH) for a in ARMS), h]
    return compact, rel


def verify_output(output: str, headers) -> dict:
    """Validate the inner aggregate report against verify_headers() metadata."""
    _need(type(output) is str and len(output) <= 64*1024 and output.isascii(), "Invalid winner report")
    try:
        raw = json.loads(output, object_pairs_hook=_hist._object, parse_int=_hist._int_token,
                         parse_constant=_hist._reject, parse_float=_hist._reject)
    except RecursionError as e:
        raise ValueError("Excessive JSON nesting") from e
    _shape(raw, ("schema","stages","parallel","joint_alive_ns","predictions_sealed_ns"))
    _need(raw["schema"] == TAG and len(headers) == 64, "Wrong report or header set")
    joint = _int(raw["joint_alive_ns"])
    sealed = _int(raw["predictions_sealed_ns"])
    parallel = []
    for i, rec in enumerate(_array(raw["parallel"], 2),1):
        _shape(rec, ("stage","pid","start_ns","end_ns"))
        _int(rec["stage"], i, i)
        pid = _int(rec["pid"], 1)
        start, end = _int(rec["start_ns"]), _int(rec["end_ns"])
        _need(start <= joint <= end <= sealed, "Invalid prediction timing")
        parallel.append({"stage": i, "pid": pid, "start_ns": start, "end_ns": end})
    _need(parallel[0]["pid"] != parallel[1]["pid"], "Expected two independent worker processes")
    stages, digests = [], set()
    min_class_bytes = sum(len(f"C {a} 0 0 0 0\n") for a in range(MOD))
    for i, stage in enumerate(_array(raw["stages"], 2), 1):
        _shape(stage, ("stage","headers","histogram_bytes","histogram_sha256"))
        _int(stage["stage"], i, i)
        stage_sha = _sha(stage["histogram_sha256"])
        table = []
        samples = {a: [] for a in ARMS}
        totals = dict.fromkeys(COUNTS, 0)
        first = 0
        base_bytes = 0
        for rec, meta in zip(_array(stage["headers"], 32), headers[i-1::2]):
            compact, rel = _row(rec, meta)
            table.append(compact)
            for a in ARMS:
                samples[a].append(rel[a])
            for k in COUNTS:
                totals[k] += rec[k]
            first += rec["first_queries"]
            base_bytes += len(f"H {meta['height']} {rec['first_queries']} {L}\n") + min_class_bytes
            _need(rec["histogram_sha256"] not in digests, "Repeated histogram digest")
            digests.add(rec["histogram_sha256"])
        size = _int(stage["histogram_bytes"], base_bytes, base_bytes+32*MOD*16)
        _need(stage_sha not in digests, "Repeated stage digest")
        digests.add(stage_sha)
        own, swap = samples["own"], samples["swap"]
        tests = {"own_minus_swap": _test([a-b for a,b in zip(own, swap)]),
                 "own_minus_uniform": _test([a-1 for a in own])}
        averages = {a: float(sum(samples[a])/32) for a in ARMS}
        stages.append({"stage": i, "templates": 32, "predictions": 32*L, "first_queries": first,
                       "histogram_sha256": stage_sha, "histogram_bytes": size, "counts": totals,
                       "raw_class_matches_reference_L_over_1081": 32*L/MOD,
                       "mean_normalized_likelihood": {**averages, "uniform": 1.0},
                       "mean_archived_winner_probability_per_draw":
                           {a: v/FRESH for a,v in {**averages, "uniform": 1.0}.items()},
                       "comparisons": tests, "template_rows": table})
    passed = all(s["comparisons"][c]["positive_significant"] for s in stages for c in CONTRASTS)
    return {"schema": TAG, "archive_sha256": _hist.FILE_SHA, "parallel": parallel,
            "joint_alive_ns": joint, "predictions_sealed_ns": sealed, "modulus": MOD,
            "predictions_per_template": L, "equal_template_weight_per_stage": 1/32,
            "uniform_archived_winner_probability": 1/FRESH,
            "template_row_columns": list(ROW_COLUMNS), "stages": stages,
            "winner_class_alignment": passed}

"""Verify the pinned public headers and the historical replay's aggregate evidence."""

import hashlib
import json
import math


TAG = "prime-root-historical-v1"
FILE_SHA = "c8e50a6ac9d222610a01f2a28e8d1c8d4a15778183969d85bd82e7569e024e57"
FIRST = 799937
ANCHOR = "00000000000000000002a7c4c1e48d76c5a37902165a270156b7a8d72728a054"
PARENT = "0000000000000000000330dab31c98d327c06629ca35e6a060e3016dd1af9034"
NBITS = 0x17053894
TARGET = (NBITS & 0x007fffff) << (8 * ((NBITS >> 24) - 3))
N = 32768
B = N // 2
ARMS = ("own", "swap", "uniform")
ARM_KEYS = ("scored", "sum_k", "hits", "network_hits")
COMPARISONS = ("own_minus_swap", "own_minus_uniform")
MOMENTS = ("sum_k", "sum_k_sq", "sum_hits", "sum_hits_sq")
COUNTS = ("first_queries", "first_hits", "first_network_hits", "unique_followups", "physical_sha256d")
ROW_COLUMNS = ("height", "excluded_nonce", "used_count", *COUNTS,
               *(a+"_"+k for a in ARMS for k in ARM_KEYS),
               *(c+"_"+k for c in COMPARISONS for k in MOMENTS))


def _need(condition, message):
    if not condition:
        raise ValueError(message)


def verify_headers(raw: bytes) -> tuple:
    """Return metadata in height order after verifying the exact archived TSV and PoW."""
    _need(type(raw) is bytes and hashlib.sha256(raw).hexdigest() == FILE_SHA, "Wrong header archive")
    rows = raw.decode("ascii").splitlines()
    _need(len(rows) == 65 and rows[0] == "height\tblock_hash\theader_hex", "Wrong header archive format")
    previous = bytes.fromhex(PARENT)[::-1]
    result = []
    for height, line in enumerate(rows[1:], FIRST):
        h, block_hash, wire = line.split("\t")
        header = bytes.fromhex(wire)
        _need(h == str(height) and len(header) == 80, "Invalid height or serialization")
        digest = hashlib.sha256(hashlib.sha256(header).digest()).digest()
        bits = int.from_bytes(header[72:76], "little")
        _need(header[4:36] == previous and digest[::-1].hex() == block_hash,
              "Invalid header link or block hash")
        _need(bits == NBITS and int.from_bytes(digest, "little") <= TARGET, "Invalid archival PoW")
        result.append({"height": height, "hash": block_hash, "nonce": int.from_bytes(header[76:], "little"),
                       "target": TARGET, "nbits": bits})
        previous = digest
    _need(result[-1]["height"] == 800000 and result[-1]["hash"] == ANCHOR, "Wrong endpoint anchor")
    return tuple(result)


def _object(pairs):
    obj = dict(pairs)
    _need(len(obj) == len(pairs), "Duplicate JSON field")
    return obj


def _int_token(s):
    _need(len(s) <= 21, "Integer too large")
    return int(s)


def _reject(_):
    raise ValueError("Unexpected noninteger number")


def _shape(obj, keys):
    _need(type(obj) is dict and obj.keys() == set(keys), "Unexpected evidence fields")


def _array(items, length):
    _need(type(items) is list and len(items) == length, "Wrong evidence array length")
    return items


def _int(value, low=0, high=(1 << 64) - 1):
    _need(type(value) is int and low <= value <= high, "Invalid evidence integer")
    return value


def _betacf(a, b, x):
    """Lentz continued fraction for the incomplete beta on its convergent side."""
    small = 1e-300
    def safe(v):
        return v if abs(v) > small else math.copysign(small, v)
    c = 1.0
    d = 1.0 / safe(1.0 - (a+b)*x/(a+1))
    h = d
    for m in range(1, 257):
        i = 2*m
        for term in (m*(b-m)*x/((a+i-1)*(a+i)),
                     -(a+m)*(a+b+m)*x/((a+i)*(a+i+1))):
            d = 1.0 / safe(1.0 + term*d)
            c = safe(1.0 + term/c)
            step = d*c
            h *= step
        if abs(step - 1.0) < 2e-15:
            return h
    raise ValueError("Student tail failed to converge")


def _student_upper(t, df):
    if t == 0:
        return 0.5
    # Evaluate both x and 1-x directly for small and large t.
    t2 = t*t
    x, y = df/(df+t2), t2/(df+t2)
    a, b = df/2.0, 0.5
    factor = math.exp(math.lgamma(a+b) - math.lgamma(a) - math.lgamma(b)
                      + a*math.log(x) + b*math.log(y))
    beta = (factor*_betacf(a, b, x)/a if x < (a+1)/(a+b+2)
            else 1.0 - factor*_betacf(b, a, y)/b)
    return beta/2.0 if t > 0 else 1.0-beta/2.0


def _template_test(differences):
    m = len(differences)
    total = sum(differences)
    scatter = m*sum(x*x for x in differences) - total*total
    se_total = math.sqrt(scatter/(m-1))
    delta, se = total/(m*N), se_total/(m*N)
    t = total/se_total if scatter else None
    p = _student_upper(t, m-1) if scatter else None
    critical = 2.039513446396408  # two-sided 95% Student critical value, df=31
    return {"delta_per_header": delta, "se_per_header": se, "t": t, "df": m-1,
            "p_one_sided": p, "ci95": [delta-critical*se, delta+critical*se] if scatter else None,
            "positive_significant": p is not None and total > 0 and p <= 0.05}


def _moments(raw, own, other, limit):
    total, squares = raw
    _int(total, -B*limit, B*limit)
    _int(squares, 0, B*limit*limit)
    _need(total == own - other and (squares-total) % 2 == 0, "Inconsistent paired block moments")
    q, r = divmod(abs(total), B)
    lower = B*q*q + r*(2*q+1)
    edge = (total + B*limit) % (2*limit)
    upper = B*limit*limit - edge*(2*limit-edge)
    def max_squares(mass):
        quotient, remainder = divmod(mass, limit)
        return quotient*limit*limit + remainder*remainder
    upper = min(upper, max_squares(own)+max_squares(other),
                max_squares(B*limit-own)+max_squares(B*limit-other))
    _need(lower <= squares <= upper, "Impossible paired second moment")


def _row(row, header):
    _shape(row, ("height","block_hash","n","blocks","used_count","excluded_nonce", *COUNTS,
                 "arms","blocks_delta"))
    height = _int(row["height"], header["height"], header["height"])
    _need(row["block_hash"] == header["hash"], "Historical block mismatch")
    excluded = _int(row["excluded_nonce"], header["nonce"], header["nonce"])
    _int(row["n"], N, N)
    _int(row["blocks"], B, B)
    cnt = {k: _int(row[k]) for k in COUNTS}
    first, first_hits, first_real, unique, physical = (cnt[k] for k in COUNTS)
    used = _int(row["used_count"], 1, 1 << 32)
    _need(first >= N+first_hits and first_real <= first_hits and unique == 3*N
          and physical == first+unique and used == physical+1, "Inconsistent nonce accounting")
    _shape(row["arms"], ARMS)
    arms = {}
    for a in ARMS:
        src = row["arms"][a]
        _shape(src, ARM_KEYS)
        hits = _int(src["hits"], 0, N)
        arms[a] = {"scored": _int(src["scored"], N, N),
                   "sum_k": _int(src["sum_k"], 8*hits, 7*N+hits), "hits": hits,
                   "network_hits": _int(src["network_hits"], 0, hits)}
    _shape(row["blocks_delta"], COMPARISONS)
    compact = [height, excluded, used, *cnt.values(), *(arms[a][k] for a in ARMS for k in ARM_KEYS)]
    for c, other in zip(COMPARISONS, ARMS[1:]):
        src = row["blocks_delta"][c]
        _shape(src, MOMENTS)
        _moments((src["sum_k"], src["sum_k_sq"]), arms["own"]["sum_k"], arms[other]["sum_k"], 16)
        _moments((src["sum_hits"], src["sum_hits_sq"]), arms["own"]["hits"], arms[other]["hits"], 2)
        compact.extend(src[k] for k in MOMENTS)
    return cnt, arms, compact


def verify_output(output: str, headers) -> dict:
    """Check inner worker JSON against metadata returned by verify_headers()."""
    _need(type(output) is str and len(output) <= 64*1024 and output.isascii(), "Invalid worker output")
    try:
        raw = json.loads(output, object_pairs_hook=_object, parse_int=_int_token,
                         parse_constant=_reject, parse_float=_reject)
    except RecursionError as e:
        raise ValueError("Excessive JSON nesting") from e
    _shape(raw, ("schema","stages","parallel","joint_alive_ns"))
    _need(raw["schema"] == TAG and len(headers) == 64, "Wrong schema or header set")
    joint = _int(raw["joint_alive_ns"])
    parallel = []
    for i, record in enumerate(_array(raw["parallel"], 2), 1):
        _shape(record, ("stage","pid","start_ns","end_ns"))
        _int(record["stage"], i, i)
        pid = _int(record["pid"], 1)
        start, end = _int(record["start_ns"]), _int(record["end_ns"])
        _need(start <= joint <= end, "Worker intervals do not overlap at observation")
        parallel.append({"stage": i, "pid": pid, "start_ns": start, "end_ns": end})
    _need(parallel[0]["pid"] != parallel[1]["pid"], "Wrong worker identity")
    probability = (TARGET + 1)/(1 << 256)
    stages = []
    for i, stage in enumerate(_array(raw["stages"], 2), 1):
        _shape(stage, ("stage","headers"))
        _int(stage["stage"], i, i)
        sums = dict.fromkeys(COUNTS, 0)
        arms = {a: dict.fromkeys(ARM_KEYS, 0) for a in ARMS}
        deltas = {c: {"score": [], "hits": []} for c in COMPARISONS}
        table = []
        for native, meta in zip(_array(stage["headers"], 32), headers[i-1::2]):
            cnt, values, compact = _row(native, meta)
            table.append(compact)
            for k in COUNTS:
                sums[k] += cnt[k]
            for a in ARMS:
                for k in ARM_KEYS:
                    arms[a][k] += values[a][k]
            for c, other in zip(COMPARISONS, ARMS[1:]):
                for endpoint, key in (("score","sum_k"),("hits","hits")):
                    deltas[c][endpoint].append(values["own"][key] - values[other][key])
        tests = {c: {k: _template_test(d) for k, d in ends.items()} for c, ends in deltas.items()}
        exp_arm = 32*N*probability
        stages.append({"stage": i, "templates": 32, "eligible_per_template": N, "counts": sums,
                       "arms": arms, "comparisons": tests, "template_rows": table,
                       "ideal_expected_network_hits": {"candidate_per_arm": exp_arm,
                           "screen_exposure": sums["first_queries"]*probability,
                           "physical_exposure": sums["physical_sha256d"]*probability},
                       "ideal_candidate_arm_chance_any": -math.expm1(32*N*math.log1p(-probability))})
    score = all(s["comparisons"][c]["score"]["positive_significant"] for s in stages for c in COMPARISONS)
    hit = all(stages[1]["comparisons"][c]["hits"]["positive_significant"] for c in COMPARISONS)
    return {"schema": TAG, "archive_sha256": FILE_SHA, "nbits": NBITS, "target_hex": f"{TARGET:064x}",
            "ideal_network_hit_probability": probability, "template_row_columns": list(ROW_COLUMNS),
            "parallel": parallel, "joint_alive_ns": joint, "stages": stages, "score_replicates": score,
            "stage2_hit_passes_both": hit, "proxy_hit_confirmed": score and hit}

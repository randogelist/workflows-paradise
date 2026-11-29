"""Independent receipt and witness verification for the frozen D1 experiment.

Prepare and inspect this source locally; execute it only in the authorized
verification workflow. Nothing runs merely by importing this module. Public
entry points accept decoded JSON objects and raise ValueError on rejection.

This verifies every reported D1 winner and minimum witness with full-message
Python hashlib SHA256d. It does not replay billions of attempts, prove that a
reported minimum is globally minimal, or independently reprove mask certificates.
The frozen executable, its preflight, and the bound execution receipt remain
part of the evidence for counts and certificate decisions.
"""

import hashlib
import math
import struct


SEED = 20261129
SHARDS = 16
TEMPLATES_PER_SHARD = 4
TEMPLATE_ATTEMPTS = 1 << 26
SHARD_ATTEMPTS = 1 << 28
ARM_ATTEMPTS = 1 << 32
REGION_SIZE = 1 << 16
CERTIFICATE_LIMIT = 8
UINT32_MASK = (1 << 32) - 1
UINT64_MASK = (1 << 64) - 1
D1_TARGET = 65535 << 208
ARMS = ("baseline", "candidate")
ARM_SALT = {
    "baseline": 0x75A82F6B09E43CD1,
    "candidate": 0xC8E2941357AB60DF,
}
PARENT_RAW_HEX = (
    "6fe28c0ab6f1b372c1a6a246ae63f74f931e8365e15a089c68d6190000000000"
)
COINBASE_TAG = b"d1-equal-attempts-v1"

SHARD_FIELDS = set("""
    schema pass shard seed attempts_per_arm nominal_templates
    attempts_per_nominal_template actual_attempts preflight_passed
    preflight_in_primary late_early_gate_active stop_after_hit error rows
""".split())
ROW_FIELDS = set("""
    template_id base_id overflow_index arm requested_attempts arm_attempt_start
    attempts full_hashes point_probes repeated_attempts time_seconds hits_d1
    hits24 hits28 certificate_calls certified_regions excluded_nonces
    certificate_seconds max_certificate_rounds template_exhausted header_nonce0
    min_hash min_nonce min_attempt certified_region_positions first_hit_attempt
    unrecorded_winners winners
""".split())
WINNER_FIELDS = set("""
    attempt arm_attempt nonce header hash_raw hash_display
""".split())


def _require(condition, code):
    if not condition:
        raise ValueError(code)


def _object(value, fields, code):
    _require(type(value) is dict and set(value) == fields, code)


def _integer(value, low, high, code):
    # bool is deliberately rejected even though Python makes it an int subclass.
    _require(type(value) is int and low <= value <= high, code)
    return value


def _exact_integer(value, expected, code):
    return _integer(value, expected, expected, code)


def _time(value, positive, code):
    _require(type(value) in (int, float), code)
    try:
        number = float(value)
    except (ValueError, OverflowError):
        raise ValueError(code) from None
    _require(math.isfinite(number), code)
    _require(number > 0 if positive else number >= 0, code)
    return number


def _hex(value, byte_count, code):
    _require(type(value) is str and len(value) == 2 * byte_count, code)
    _require(all(c in "0123456789abcdef" for c in value), code)
    return bytes.fromhex(value)


def _sha256d(message):
    return hashlib.sha256(hashlib.sha256(message).digest()).digest()


def _header_nonce0(template_id):
    """Reconstruct the 100-byte fresh coinbase and the complete 80-byte header."""
    script = b"\x01\x01\x24" + COINBASE_TAG + struct.pack("<QQ", SEED, template_id)
    _require(len(COINBASE_TAG) == 20 and len(script) == 39, "D1_V_SCRIPT_LAYOUT")
    coinbase = (
        struct.pack("<I", 1)
        + b"\x01"
        + bytes(32)
        + struct.pack("<I", UINT32_MASK)
        + bytes((len(script),))
        + script
        + struct.pack("<I", UINT32_MASK)
        + b"\x01"
        + struct.pack("<Q", 5000000000)
        + b"\x01\x6a"
        + struct.pack("<I", 0)
    )
    _require(len(coinbase) == 100, "D1_V_COINBASE_LAYOUT")
    merkle_raw = _sha256d(coinbase)
    header = (
        struct.pack("<I", 1)
        + bytes.fromhex(PARENT_RAW_HEX)
        + merkle_raw
        + struct.pack("<III", 1231469665, 0x1D00FFFF, 0)
    )
    _require(len(header) == 80, "D1_V_HEADER_LAYOUT")
    return header


def _mix64(z):
    z &= UINT64_MASK
    z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & UINT64_MASK
    z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & UINT64_MASK
    return (z ^ (z >> 31)) & UINT64_MASK


def _permute32(x, key):
    x = (x ^ (key & UINT32_MASK)) & UINT32_MASK
    x ^= x >> 16
    x = (x * 0x7FEB352D) & UINT32_MASK
    x ^= x >> 15
    x = (x * 0x846CA68B) & UINT32_MASK
    x ^= x >> 16
    return x ^ (key >> 32)


def _permute16(x, key):
    x ^= key & 0xFFFF
    x = (x * 0x9E37) & 0xFFFF
    x ^= x >> 7
    x = (x * 0x85EB) & 0xFFFF
    x ^= x >> 9
    return x ^ ((key >> 32) & 0xFFFF)


def _nonce_at(arm, template_id, rank, skipped):
    """Reconstruct a one-based point rank without enumerating earlier points.

    Bijection argument: xor with a constant is invertible; x xor (x >> r)
    has inverse y xor (y >> r) xor (y >> 2r) ... within the word width;
    every multiplication constant is odd and hence invertible modulo 2^w.
    Composing these maps proves each fixed-key word permutation bijective.
    Candidate high words are distinct, each low-word map is bijective, and
    removing whole disjoint regions preserves injectivity. Together with
    distinct template headers this proves per-arm distinctness of the frozen
    schedule, conditional on the executable following that schedule.
    """
    key = _mix64(SEED ^ _mix64((template_id + ARM_SALT[arm]) & UINT64_MASK))
    if arm == "baseline":
        return _permute32(rank - 1, key)
    region, low_position = divmod(rank - 1, REGION_SIZE)
    for omitted in skipped:
        if omitted <= region:
            region += 1
    _require(region < REGION_SIZE, "D1_V_REGION_EXHAUSTED")
    base = _permute16(region, key) << 16
    inner_key = _mix64(key ^ base ^ 0x4F3B2981DE60A7C5)
    return base | _permute16(low_position, inner_key)


def verify_shard(result, shard):
    """Validate one raw d1.equal.shard.v1 object; return a small stable summary."""
    _integer(shard, 0, SHARDS - 1, "D1_V_EXPECTED_SHARD")
    _object(result, SHARD_FIELDS, "D1_V_SHARD_FIELDS")
    _require(result["schema"] == "d1.equal.shard.v1", "D1_V_SCHEMA")
    _require(result["pass"] is True and result["error"] is None, "D1_V_STATUS")
    for field, expected in (
        ("shard", shard), ("seed", SEED), ("attempts_per_arm", SHARD_ATTEMPTS),
        ("nominal_templates", TEMPLATES_PER_SHARD),
        ("attempts_per_nominal_template", TEMPLATE_ATTEMPTS),
    ):
        _exact_integer(result[field], expected, "D1_V_" + field.upper())
    _require(result["preflight_passed"] is True, "D1_V_PREFLIGHT")
    for field in ("preflight_in_primary", "late_early_gate_active", "stop_after_hit"):
        _require(result[field] is False, "D1_V_" + field.upper())
    _object(result["actual_attempts"], set(ARMS), "D1_V_ACTUAL_FIELDS")
    for arm in ARMS:
        _exact_integer(result["actual_attempts"][arm], SHARD_ATTEMPTS, "D1_V_ACTUAL_QUOTA")

    rows = result["rows"]
    _require(type(rows) is list and len(rows) == 8, "D1_V_ROW_COUNT")
    # Overflow is impossible under this frozen budget: even eight exclusions
    # leave 2^32 - 8*2^16 > 2^26 available nonces per template.
    expected_rows = []
    for base in range(4 * shard, 4 * shard + 4):
        first = base & 1
        expected_rows.extend(((base, ARMS[first]), (base, ARMS[first ^ 1])))
    arm_totals = {arm: 0 for arm in ARMS}
    header_cache = {}
    total_winners = 0

    for row, (base, arm) in zip(rows, expected_rows):
        _object(row, ROW_FIELDS, "D1_V_ROW_FIELDS")
        _require(type(row["arm"]) is str and row["arm"] == arm, "D1_V_ARM_ORDER")
        for field, expected in (
            ("template_id", base), ("base_id", base), ("overflow_index", 0),
            ("requested_attempts", TEMPLATE_ATTEMPTS),
            ("arm_attempt_start", arm_totals[arm]),
            ("attempts", TEMPLATE_ATTEMPTS), ("full_hashes", TEMPLATE_ATTEMPTS),
            ("point_probes", 0), ("repeated_attempts", 0), ("unrecorded_winners", 0),
        ):
            _exact_integer(row[field], expected, "D1_V_ROW_" + field.upper())
        _require(row["template_exhausted"] is False, "D1_V_UNEXPECTED_EXHAUSTION")
        elapsed = _time(row["time_seconds"], True, "D1_V_ROW_TIME")
        cert_time = _time(row["certificate_seconds"], arm == "candidate", "D1_V_CERT_TIME")
        _require(cert_time <= elapsed, "D1_V_CERT_TIME_SUBSET")
        for field in ("hits_d1", "hits24", "hits28"):
            _integer(row[field], 0, TEMPLATE_ATTEMPTS, "D1_V_" + field.upper())
        _require(row["hits_d1"] <= row["hits28"] <= row["hits24"], "D1_V_HIT_NESTING")

        calls = _integer(row["certificate_calls"], 0, CERTIFICATE_LIMIT, "D1_V_CERT_CALLS")
        regions = _integer(row["certified_regions"], 0, calls, "D1_V_CERT_REGIONS")
        excluded = _exact_integer(row["excluded_nonces"], regions * REGION_SIZE, "D1_V_EXCLUDED")
        max_rounds = _integer(row["max_certificate_rounds"], 0, 125, "D1_V_CERT_ROUNDS")
        skipped = row["certified_region_positions"]
        _require(type(skipped) is list and len(skipped) == regions, "D1_V_SKIPPED_LIST")
        for position in skipped:
            _integer(position, 0, CERTIFICATE_LIMIT - 1, "D1_V_SKIPPED_POSITION")
        _require(skipped == sorted(set(skipped)), "D1_V_SKIPPED_ORDER")
        if arm == "baseline":
            _require(calls == regions == excluded == max_rounds == 0 and cert_time == 0,
                     "D1_V_BASELINE_CERTIFICATES")
        else:
            _require(calls == CERTIFICATE_LIMIT and max_rounds >= 1, "D1_V_CANDIDATE_CALLS")
            _require(regions == 0 or max_rounds == 125, "D1_V_EMPTY_GATE_ROUNDS")
        _require(TEMPLATE_ATTEMPTS + excluded < 1 << 32, "D1_V_NONCE_CAPACITY")

        if base not in header_cache:
            header_cache[base] = _header_nonce0(base)
        header0 = header_cache[base]
        _require(_hex(row["header_nonce0"], 80, "D1_V_HEADER_HEX") == header0,
                 "D1_V_TEMPLATE_HEADER")
        minimum_display = _hex(row["min_hash"], 32, "D1_V_MIN_HASH")
        min_nonce = _integer(row["min_nonce"], 0, UINT32_MASK, "D1_V_MIN_NONCE")
        min_attempt = _integer(row["min_attempt"], 1, TEMPLATE_ATTEMPTS, "D1_V_MIN_ATTEMPT")
        _require(min_nonce == _nonce_at(arm, base, min_attempt, skipped), "D1_V_MIN_RANK")
        minimum_raw = _sha256d(header0[:76] + struct.pack("<I", min_nonce))
        _require(minimum_raw[::-1] == minimum_display, "D1_V_MIN_REHASH")
        minimum_value = int.from_bytes(minimum_raw, "little")
        _require((row["hits_d1"] > 0) == (minimum_value <= D1_TARGET), "D1_V_MIN_D1")
        _require((row["hits24"] > 0) == (minimum_value < 1 << 232), "D1_V_MIN_24")
        _require((row["hits28"] > 0) == (minimum_value < 1 << 228), "D1_V_MIN_28")

        winners = row["winners"]
        _require(type(winners) is list and len(winners) == row["hits_d1"], "D1_V_WINNER_COUNT")
        total_winners += len(winners)
        _require(total_winners <= 32, "D1_V_WINNER_CAPACITY")
        previous_attempt = 0
        seen_nonces = set()
        winner_minimum = None
        for winner in winners:
            _object(winner, WINNER_FIELDS, "D1_V_WINNER_FIELDS")
            attempt = _integer(winner["attempt"], 1, TEMPLATE_ATTEMPTS, "D1_V_WINNER_ATTEMPT")
            _require(attempt > previous_attempt, "D1_V_WINNER_ORDER")
            previous_attempt = attempt
            _exact_integer(winner["arm_attempt"], arm_totals[arm] + attempt, "D1_V_WINNER_ARM_RANK")
            nonce = _integer(winner["nonce"], 0, UINT32_MASK, "D1_V_WINNER_NONCE")
            _require(nonce not in seen_nonces, "D1_V_DUPLICATE_WINNER")
            seen_nonces.add(nonce)
            _require(nonce == _nonce_at(arm, base, attempt, skipped), "D1_V_WINNER_RANK")
            header = _hex(winner["header"], 80, "D1_V_WINNER_HEADER_HEX")
            _require(header == header0[:76] + struct.pack("<I", nonce), "D1_V_WINNER_HEADER")
            raw = _sha256d(header)
            _require(_hex(winner["hash_raw"], 32, "D1_V_WINNER_RAW_HEX") == raw,
                     "D1_V_WINNER_REHASH")
            _require(_hex(winner["hash_display"], 32, "D1_V_WINNER_DISPLAY_HEX") == raw[::-1],
                     "D1_V_WINNER_DISPLAY")
            value = int.from_bytes(raw, "little")
            _require(value <= D1_TARGET, "D1_V_WINNER_TARGET")
            candidate = (value, attempt, nonce)
            if winner_minimum is None or candidate < winner_minimum:
                winner_minimum = candidate
        if winners:
            _exact_integer(row["first_hit_attempt"], winners[0]["attempt"], "D1_V_FIRST_HIT")
            _require(winner_minimum == (minimum_value, min_attempt, min_nonce),
                     "D1_V_WINNER_MINIMUM")
        else:
            _require(row["first_hit_attempt"] is None, "D1_V_EMPTY_FIRST_HIT")
        arm_totals[arm] += TEMPLATE_ATTEMPTS

    _require(arm_totals == result["actual_attempts"], "D1_V_ARM_SUMS")
    _require(len(header_cache) == 4 and len(set(header_cache.values())) == 4,
             "D1_V_TEMPLATE_COLLISION")
    return {
        "schema": "d1.equal.verification.v1",
        "pass": True,
        "shard": shard,
        "templates": 4,
        "rows": 8,
        "attempts": arm_totals,
        "winner_headers_rehashed": total_winners,
        "minimum_witnesses_rehashed": 8,
        "coinbases_rehashed": 4,
        "verification_sha256d_calls": 12 + total_winners,
        "verification_in_primary": False,
        "full_attempt_stream_replayed": False,
        "region_certificates_independently_reproved": False,
    }


def aggregate_shards(results):
    """Accept all 16 raw shard objects and return a machine-readable summary.

    Authentication and identical source/binary identity are checked by the relay
    outside this function. Results here contain no authenticated source hashes.
    """
    _require(type(results) is list and len(results) == SHARDS, "D1_V_AGGREGATE_COUNT")
    seen_shards = set()
    verified = []
    for result in results:
        _require(type(result) is dict and "shard" in result, "D1_V_AGGREGATE_OBJECT")
        shard = _integer(result["shard"], 0, SHARDS - 1, "D1_V_AGGREGATE_SHARD")
        _require(shard not in seen_shards, "D1_V_DUPLICATE_SHARD")
        seen_shards.add(shard)
        verified.append(verify_shard(result, shard))
    _require(seen_shards == set(range(SHARDS)), "D1_V_MISSING_SHARD")

    all_rows = [row for result in sorted(results, key=lambda r: r["shard"])
                for row in result["rows"]]
    template_headers = {}
    prefix_owners = {}
    row_keys = set()
    for row in all_rows:
        template = row["template_id"]
        key = (row["arm"], template)
        _require(key not in row_keys, "D1_V_DUPLICATE_GLOBAL_ROW")
        row_keys.add(key)
        prefix = row["header_nonce0"][:152]
        if template in template_headers:
            _require(template_headers[template] == prefix, "D1_V_PAIRED_TEMPLATE_MISMATCH")
        else:
            _require(prefix not in prefix_owners, "D1_V_GLOBAL_TEMPLATE_COLLISION")
            template_headers[template] = prefix
            prefix_owners[prefix] = template
    _require(set(template_headers) == set(range(64)), "D1_V_GLOBAL_TEMPLATE_IDS")
    _require(row_keys == {(arm, template) for arm in ARMS for template in range(64)},
             "D1_V_GLOBAL_ROW_KEYS")

    arms = {}
    for arm in ARMS:
        rows = [row for row in all_rows if row["arm"] == arm]
        counts = {
            field: sum(row[field] for row in rows)
            for field in ("attempts", "full_hashes", "hits_d1", "hits24", "hits28",
                          "certificate_calls", "certified_regions", "excluded_nonces",
                          "point_probes", "repeated_attempts", "unrecorded_winners")
        }
        _require(counts["attempts"] == ARM_ATTEMPTS, "D1_V_GLOBAL_ATTEMPTS")
        seconds = math.fsum(row["time_seconds"] for row in rows)
        cert_seconds = math.fsum(row["certificate_seconds"] for row in rows)
        _time(seconds, True, "D1_V_GLOBAL_TIME")
        _time(cert_seconds, arm == "candidate", "D1_V_GLOBAL_CERT_TIME")
        hashrate = counts["attempts"] / seconds
        _time(hashrate, True, "D1_V_HASHRATE")
        arms[arm] = dict(
            counts,
            seconds=seconds,
            hashrate=hashrate,
            certificate_seconds=cert_seconds,
            max_certificate_rounds=max(row["max_certificate_rounds"] for row in rows),
            timed_template_coinbase_sha256d_calls=len(rows),
            timed_cached_prefix_preparations=len(rows),
        )

    p_d1 = (D1_TARGET + 1) / (1 << 256)
    preflights = 2 * SHARDS  # --check, then the repeated embedded --shard check.
    return {
        "schema": "d1.equal.aggregate.v1",
        "pass": True,
        "seed": SEED,
        "shards": SHARDS,
        "templates": 64,
        "rows": len(all_rows),
        "attempts_per_arm": ARM_ATTEMPTS,
        "target_hex": format(D1_TARGET, "064x"),
        "target_comparison": "unsigned little-endian raw SHA256d digest <= target",
        "arms": arms,
        "candidate_to_baseline_seconds_ratio": arms["candidate"]["seconds"] / arms["baseline"]["seconds"],
        "candidate_to_baseline_hashrate_ratio": arms["candidate"]["hashrate"] / arms["baseline"]["hashrate"],
        "seconds_definition": (
            "Sum of timed row durations, including certificate and template setup work; "
            "excludes preflight and verification. This is not parallel batch wall time."
        ),
        "hashrate_definition": "Point attempts divided by summed row seconds, in attempts/second.",
        "uniform_digest_reference": {
            "assumption": "Uniform 256-bit digests for unbiased point selection; not an established candidate prediction.",
            "p_d1": p_d1,
            "p_d1_numerator_decimal": str(D1_TARGET + 1),
            "p_d1_denominator_power_of_two": 256,
            "expected_d1_hits_per_arm": ARM_ATTEMPTS * p_d1,
            "p24": 2.0 ** -24,
            "p28": 2.0 ** -28,
            "expected_hits24_per_arm": ARM_ATTEMPTS * 2.0 ** -24,
            "expected_hits28_per_arm": ARM_ATTEMPTS * 2.0 ** -28,
            "iid_reference_probability_zero_d1_hits": math.exp(ARM_ATTEMPTS * math.log1p(-p_d1)),
            "diagnostics_are_nested": True,
        },
        "validation_separate_from_primary": {
            "primary_attempts": 0,
            "embedded_shard_preflights": SHARDS,
            "additional_worker_checks_prescribed": SHARDS,
            "prescribed_successful_preflights": preflights,
            "sha_selfcheck_sha256d_calls_per_preflight": 2690,
            "coinbase_construction_sha256d_calls_per_preflight": 3,
            "prescribed_preflight_sha256d_calls": preflights * 2693,
            "prescribed_preflight_abstract_gate_calls": preflights * 2072,
            "prescribed_sha_selfcheck_cached_prefix_preparations": preflights * 3,
            "worker_check_receipts_verified_separately_by_relay": True,
            "sha256d_calls_in_this_aggregate_verification": sum(
                item["verification_sha256d_calls"] for item in verified
            ),
            "other_relay_verifier_passes_not_in_that_count": True,
        },
        "verification_scope": {
            "all_reported_d1_winners_rehashed": True,
            "all_minimum_witnesses_rehashed": True,
            "all_template_coinbases_reconstructed": True,
            "all_reported_witness_ranks_checked": True,
            "full_attempt_stream_replayed": False,
            "global_minimality_independently_replayed": False,
            "region_certificates_independently_reproved": False,
            "authenticated_source_and_binary_binding_required_from_relay": True,
            "per_arm_distinctness": "Follows from frozen bijections, disjoint regions, and verified template uniqueness.",
        },
        "interpretation": (
            "Fixed-budget functionality and timing pilot, with about one reference D1 hit per arm. "
            "It is not a proof of predictive enrichment, general mining acceleration, or a worst-case hit guarantee. "
            "The arms share templates and can overlap in candidate headers; their counts are not independent replicates."
        ),
    }

"""Check the replay against every frozen integer and validate the nested counts."""

ARMS = ("own", "swap", "uniform")
CONTROLS = ("swap", "uniform")
THRESHOLDS = ("12", "16")
PROVENANCE = {
    "run_id": 46144283662,
    "source_commit": "7229543dbf4b4cfaff9e669d01fb9f4dfec8dff2",
    "original_receipt_sha256": "ab1e0cbc7a3695f561cfdf0781f53b5956a8483c2d5a2306744c8e9bd95b0e2e",
}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def verify_frozen(record, reference, extra):
    """Require the frozen keys and integer values, allowing only declared additions."""
    require(type(record) is dict and set(record) == set(reference) | set(extra),
            "Unexpected replay fields")
    for key, expected in reference.items():
        if type(expected) is dict:
            continue
        require(type(expected) is int and type(record[key]) is int and record[key] == expected,
                f"Frozen value mismatch for {key}")
    for key in extra:
        require(type(record[key]) is int, f"Noninteger replay count for {key}")


def check_nesting(record, prefix):
    base = prefix + "hits"
    require(0 <= record[base + "16"] <= record[base + "12"] <= record[base],
            f"Incorrect threshold nesting for {base}")


def verify_result(result, reference):
    require(type(reference) is dict and set(reference) == set(PROVENANCE) | {"stages"} and
            all(reference[key] == value for key, value in PROVENANCE.items()),
            "Incorrect original receipt")
    require(type(result) is dict and set(result) == {"schema", "check", "stages"} and
            result["schema"] == "prime-root-score-v2-tail" and result["check"] == "pass",
            "Incorrect replay schema or failed preflight")
    require(type(result["stages"]) is list and type(reference["stages"]) is list and
            len(result["stages"]) == len(reference["stages"]) == 2,
            "Expected two replay stages")

    for actual, frozen in zip(result["stages"], reference["stages"]):
        verify_frozen(actual, frozen, ("first_hits12", "first_hits16"))
        check_nesting(actual, "first_")
        require(type(actual["arms"]) is dict and set(actual["arms"]) == set(ARMS),
                "Incorrect replay arms")
        for name in ARMS:
            arm = actual["arms"][name]
            verify_frozen(arm, frozen["arms"][name], ("hits12", "hits16"))
            check_nesting(arm, "")

        comparisons = actual["blocks_delta"]
        require(type(comparisons) is dict and set(comparisons) == set(frozen["blocks_delta"]),
                "Incorrect replay comparisons")
        for control in CONTROLS:
            name = "own_minus_" + control
            delta = comparisons[name]
            new_fields = ("sum_hits12", "sum_hits12_sq", "sum_hits16", "sum_hits16_sq")
            verify_frozen(delta, frozen["blocks_delta"][name], new_fields)
            for threshold in THRESHOLDS:
                key = "hits" + threshold
                own = actual["arms"]["own"][key]
                other = actual["arms"][control][key]
                total = delta["sum_" + key]
                squares = delta["sum_" + key + "_sq"]
                blocks = actual["blocks"]
                # Each paired block difference is an integer in [-2,2].
                require(total == own - other and (squares - total) % 2 == 0 and
                        abs(total) <= squares <= min(4 * blocks, 2 * (own + other)) and
                        total * total <= blocks * squares,
                        "Inconsistent paired moments at " + threshold + " bits")
    return result

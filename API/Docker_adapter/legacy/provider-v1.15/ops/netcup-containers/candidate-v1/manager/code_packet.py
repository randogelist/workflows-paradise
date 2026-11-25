"""Pure code-packet validator. No filesystem writes, networking or execution.

Trust: caller authenticates the exact lease/work/plan, verifies source bytes
and authorizes paths. Return values are staging data, not proof or admission.
"""
import hashlib
import json
import re

TOOLCHAIN = "leanprover/lean4:v4.33.0"
LIMIT = 32 * 1024**2
FILE_LIMIT = 8 * 1024**2
MAX_AMENDMENTS = 256
HEX = re.compile(r"[0-9a-f]{64}\Z")
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{2,127}\Z")
MODULE = re.compile(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)*\Z")
PATH = re.compile(r"[A-Za-z0-9_.+/-]{1,512}\Z")
PACKET_KEYS = {
    "schema", "request_id", "lease_sha256", "base_inventory_sha256",
    "resulting_inventory_sha256", "environment_lock_sha256", "toolchain",
    "dependency_mode", "files", "cmd"
}
PLAN_KEYS = {"schema", "request_id", "lease_sha256", "allowed_paths", "cmd"}

def require(ok, reason):
    if not ok:
        raise ValueError(reason)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode("utf-8")

def digest(value):
    return sha(canonical(value))

def is_hash(x):
    return isinstance(x, str) and HEX.fullmatch(x) is not None

def unique_pairs(pairs):
    out = {}
    for k, v in pairs:
        require(k not in out, "DUPLICATE_JSON_KEY")
        out[k] = v
    return out

def reject_constant(value):
    raise ValueError("INVALID_JSON_CONSTANT")

def decode(data, limit):
    require(isinstance(data, bytes) and 0 < len(data) <= limit,
            "PAYLOAD_SIZE")
    return json.loads(data.decode("utf-8", "strict"),
                      object_pairs_hook=unique_pairs,
                      parse_constant=reject_constant)

def valid_path(path):
    return (isinstance(path, str) and PATH.fullmatch(path) is not None
            and all(part not in ("", ".", "..", ".git")
                    for part in path.split("/")))

def lean_path(path):
    return (valid_path(path) and path.endswith(".lean")
            and path.split("/")[-1].lower() != "lakefile.lean"
            and all(not part.startswith(".") for part in path.split("/")))

def verify_inventory(inventory):
    require(isinstance(inventory, dict), "INVALID_INVENTORY")
    for path, h in inventory.items():
        require(valid_path(path) and is_hash(h), "INVALID_INVENTORY_ENTRY")
        parts = path.split("/")
        require(not any("/".join(parts[:i]) in inventory
                        for i in range(1, len(parts))),
                "FILE_DIRECTORY_COLLISION")

def validate_cmd(cmd):
    require(isinstance(cmd, dict) and set(cmd) == {"operation", "modules"},
            "COMMAND_FIELDS")
    op, modules = cmd["operation"], cmd["modules"]
    require(op in ("CHECK", "BUILD", "NATIVE"), "COMMAND_NOT_ALLOWED")
    require(isinstance(modules, list) and 1 <= len(modules) <= 20
            and all(isinstance(m, str) and len(m) <= 256
                    and MODULE.fullmatch(m) for m in modules)
            and len(set(modules)) == len(modules), "INVALID_MODULES")
    require(op != "CHECK" or len(modules) == 1, "CHECK_ONE_MODULE")
    return {"CHECK": "check", "BUILD": "build", "NATIVE": "native"}[op]

def validate(packet_bytes, work, plan_bytes, current_inventory):
    """work and plan are independently authorized by the caller.

    This function verifies their digest binding but does not authenticate
    caller/registry, source contents, package origin, scope or execution.
    """
    packet = decode(packet_bytes, LIMIT)
    plan = decode(plan_bytes, 1024**2)
    require(isinstance(packet, dict) and set(packet) == PACKET_KEYS
            and packet["schema"] == "spinal-code-packet-v1",
            "PACKET_FIELDS")
    require(isinstance(plan, dict) and set(plan) == PLAN_KEYS
            and plan["schema"] == "spinal-code-plan-v1", "PLAN_FIELDS")
    require(isinstance(work, dict) and
            work.get("schema") == "spinal-work-request-v1",
            "WORK_SCHEMA")
    req = packet["request_id"]
    require(isinstance(req, str) and ID.fullmatch(req)
            and req == work.get("request_id") == plan["request_id"],
            "REQUEST_MISMATCH")
    require(isinstance(work.get("lease"), dict) and
            packet["lease_sha256"] == plan["lease_sha256"] ==
            digest(work["lease"]), "LEASE_MISMATCH")
    require(sha(packet_bytes) == work.get("overlay_sha256") and
            isinstance(work.get("overlay_ref"), str) and
            re.fullmatch(r"artifact:[1-9][0-9]{0,19}", work["overlay_ref"]),
            "OVERLAY_IDENTITY")
    require(sha(plan_bytes) == work.get("plan_sha256"), "PLAN_HASH_MISMATCH")
    require(packet["toolchain"] == work.get("toolchain") == TOOLCHAIN
            and packet["dependency_mode"] == "CACHE_ONLY", "ENVIRONMENT")
    require(is_hash(packet["environment_lock_sha256"]) and
            packet["environment_lock_sha256"] ==
            work.get("environment_lock_sha256"), "ENVIRONMENT_LOCK")
    verify_inventory(current_inventory)
    require(packet["base_inventory_sha256"] == digest(current_inventory),
            "STALE_SOURCE_INVENTORY")
    operation = validate_cmd(packet["cmd"])
    require(packet["cmd"] == plan["cmd"] and packet["cmd"]["modules"] ==
            work.get("target_modules"), "COMMAND_PLAN_MISMATCH")
    allowed = plan["allowed_paths"]
    require(isinstance(allowed, list) and all(lean_path(p) for p in allowed)
            and len(allowed) == len(set(allowed)), "INVALID_PLAN_PATHS")
    rows = packet["files"]
    require(isinstance(rows, list) and len(rows) <= MAX_AMENDMENTS,
            "AMENDMENT_COUNT")
    seen, result, staging = set(), dict(current_inventory), []
    for row in rows:
        require(isinstance(row, dict) and set(row) ==
                {"path", "action", "prior_sha256", "new_sha256", "code"},
                "AMENDMENT_FIELDS")
        path, action = row["path"], row["action"]
        require(lean_path(path) and path in allowed and path not in seen,
                "PATH_NOT_AUTHORIZED")
        seen.add(path)
        require(action in ("add", "replace", "delete"), "INVALID_ACTION")
        prior = row["prior_sha256"]
        if action == "add":
            require(prior is None and path not in result, "ADD_CONFLICT")
        else:
            require(is_hash(prior) and result.get(path) == prior,
                    "PRIOR_HASH_MISMATCH")
        if action == "delete":
            require(row["code"] is None and row["new_sha256"] is None,
                    "DELETE_PAYLOAD")
            del result[path]
        else:
            require(isinstance(row["code"], str), "CODE_REQUIRED")
            data = row["code"].encode("utf-8", "strict")
            require(len(data) <= FILE_LIMIT and b"\x00" not in data and
                    is_hash(row["new_sha256"]) and
                    sha(data) == row["new_sha256"], "CODE_HASH_OR_SIZE")
            result[path] = row["new_sha256"]
        staging.append(dict(row))
    verify_inventory(result)
    require(packet["resulting_inventory_sha256"] == digest(result)
            == work.get("source_inventory_sha256"), "RESULT_INVENTORY")
    return {"request_id": req, "packet_sha256": sha(packet_bytes),
            "resulting_inventory": result, "staging": staging,
            "wrapper_operation": operation,
            "modules": list(packet["cmd"]["modules"]),
            "requires_independent_staging_and_target_verification": True,
            "proof_evidence": False}

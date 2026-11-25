"""SPINAL_WATCHDOG_V1 decision-policy candidate. No host I/O or execution.

Inputs must be independently collected by the trusted manager. Never trust
proof stdout as authenticated observations or as proof of safe cleanup.
The caller must persist decisions and serialize them with the execution
ledger, and implement actual process-tree control and reconciliation.
"""
import re

HEX = re.compile(r"[0-9a-f]{64}\Z")
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{2,127}\Z")
PREFLIGHT = (
    "lease_and_request_verified", "source_and_plan_verified",
    "image_and_toolchain_verified", "environment_lock_verified",
    "dependency_closure_verified", "build_traces_compatible",
    "actual_cache_mounts_read_only", "no_writable_dependency_shadow",
    "network_and_provisioning_disabled", "authorized_project_build_closure",
    "resource_budget_verified", "execution_control_ready",
)
STOP = frozenset((
    "UNAUTHORIZED_DEPENDENCY_BUILD", "DEPENDENCY_UPDATE", "TOOLCHAIN_INSTALL",
    "CACHE_HYDRATION", "IMMUTABLE_CACHE_WRITE", "CACHE_SHADOW",
    "UNAUTHORIZED_BUILD_TARGET", "RESOURCE_LIMIT", "EXECUTION_CONTROL_LOST",
))
BINDING = frozenset(("request_sha256", "lease_sha256", "generation",
                     "execution_epoch", "container_id", "execution_id"))

def preflight(evidence):
    # Strict booleans: absent, unknown or non-boolean truthy is not evidence.
    missing = [k for k in PREFLIGHT if not isinstance(evidence, dict)
               or evidence.get(k) is not True]
    if missing:
        return {"decision": "BLOCKED_PRECHECK", "launch_compiler": False,
                "obstructions": missing, "retain_lease": True}
    return {"decision": "PREFLIGHT_POLICY_SATISFIED",
            "requires_independent_evidence_validation": True}

def valid_binding(obj):
    if not isinstance(obj, dict) or set(obj) != BINDING:
        return False
    for k in ("request_sha256", "lease_sha256", "container_id"):
        if not isinstance(obj[k], str) or not HEX.fullmatch(obj[k]):
            return False
    for k in ("execution_epoch", "execution_id"):
        if not isinstance(obj[k], str) or not ID.fullmatch(obj[k]):
            return False
    return type(obj["generation"]) is int and obj["generation"] > 0

def decision(binding, last_sequence, event):
    """Caller supplies trusted current binding and persisted last sequence."""
    if not valid_binding(binding) or type(last_sequence) is not int or last_sequence < 0:
        raise ValueError("INVALID_CURRENT_EXECUTION")
    if not isinstance(event, dict) or set(event) != {
        "binding", "sequence", "origin", "kind"
    }:
        return {"decision": "REJECT_EVENT"}
    if event["binding"] != binding:
        return {"decision": "IGNORE_STALE_OR_MISMATCHED"}
    seq = event["sequence"]
    if type(seq) is not int or seq <= last_sequence:
        return {"decision": "IGNORE_STALE_OR_MISMATCHED"}
    origin, kind = event["origin"], event["kind"]
    if not isinstance(kind, str):
        return {"decision": "REJECT_EVENT"}
    reason = None
    confidence = None
    if origin == "TRUSTED_HOST_MONITOR" and kind in STOP:
        reason, confidence = kind, "CONFIRMED_BY_CALLER"
    elif origin == "UNTRUSTED_OUTPUT_HINT" and kind == "DEPENDENCY_REBUILD_HINT":
        reason, confidence = "SUSPECTED_DEPENDENCY_REBUILD", "SUSPECTED_ONLY"
    elif origin == "TRUSTED_HOST_MONITOR" and kind in ("HEARTBEAT", "NORMAL_PROGRESS", "LEAN_DIAGNOSTIC"):
        return {"decision": "OBSERVE", "sequence": seq}
    else:
        return {"decision": "REJECT_EVENT"}
    return {"decision": "CANCEL_REQUESTED", "sequence": seq,
            "binding": dict(binding), "reason": reason,
            "confidence": confidence, "persist_before_stop": True,
            "require_actual_process_tree_stop": True,
            "retain_lease": True, "retain_candidate_and_last_good": True,
            "automatic_retry": False, "proof_evidence": False}

def reconciliation(binding, cancelled, evidence):
    """No successful cleanup is inferred from a signal or a CLI exit."""
    if (not valid_binding(binding) or not isinstance(cancelled, dict) or
            cancelled.get("decision") != "CANCEL_REQUESTED" or
            cancelled.get("binding") != binding):
        raise ValueError("CANCELLATION_BINDING_MISMATCH")
    keys = ("execution_tree_stopped", "no_further_writes",
            "cache_preserved", "candidate_retained", "last_good_preserved",
            "partial_outputs_quarantined")
    ok = (isinstance(evidence, dict) and evidence.get("binding") == binding
          and all(evidence.get(k) is True for k in keys))
    return {
        "decision": "WORK_CANCELLED" if ok else "INTERRUPTED",
        "reason": cancelled["reason"], "binding": dict(binding),
        "gateway_result_classification": "NETCUP_WORK_FAILED" if ok else None,
        "cleanup_confirmed_by_caller": ok, "retain_lease": True,
        "new_work_requires_explicit_authorization": True,
        "new_work_blocked_pending_reconciliation": not ok,
        "automatic_unregister": False, "proof_evidence": False,
    }

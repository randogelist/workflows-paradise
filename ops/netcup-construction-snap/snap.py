"""Host-manager integration candidate. No compiler, shell RPC, public queue or credentials.
All methods of Authority are trusted internal manager adapters, never caller RPC.
A snap is not proof evidence. Unknown or interrupted stages retain the candidate.
"""
from dataclasses import dataclass, asdict
import hashlib
import json
import re
from typing import Protocol

HEX = re.compile(r"[a-f0-9]{64}\Z")
MODES = {"BRIDGE": "UNCONDITIONAL_BRIDGE", "ROOT": "UNCONDITIONAL_THEOREM"}
STAGES = ("FINALIZE", "ARCHIVE", "PUBLISH", "INDEX", "FLAG", "COMPLETE", "RELEASE")

class Blocked(RuntimeError):
    pass

def need(test, message):
    if not test:
        raise Blocked(message)

def hex64(value):
    return isinstance(value, str) and HEX.fullmatch(value) is not None

def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                           ensure_ascii=True, allow_nan=False).encode()).hexdigest()

@dataclass(frozen=True)
class Snap:
    construction_mode: str
    contract_sha256: str
    lease_sha256: str
    generation: int
    workspace_epoch: int
    trigger_request_id: str
    trigger_request_sha256: str
    candidate_inventory_sha256: str
    work_audit_receipt_sha256: str

    def record(self):
        need(self.construction_mode in MODES, "UNKNOWN_MODE")
        need(type(self.generation) is int and self.generation > 0 and
             type(self.workspace_epoch) is int and self.workspace_epoch >= 0, "BAD_FENCE")
        need(isinstance(self.trigger_request_id, str) and
             re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{2,95}", self.trigger_request_id),
             "BAD_REQUEST_ID")
        for k, v in asdict(self).items():
            if k.endswith("_sha256"):
                need(hex64(v), "BAD_DIGEST_" + k.upper())
        obj = asdict(self)
        obj["snap_kind"] = self.construction_mode + "_SNAP"
        obj["closure_id"] = digest({"schema": "spinal-construction-snap-v1", **obj})
        return obj

class Authority(Protocol):
    def verify_exact_work(self, request_id: str) -> Snap | None:
        """Authenticate actual successful work and exact locked type/axioms/imports/fences.
        Return None only for genuine non-matching work; unknown raises Blocked."""
        ...
    def claim_closing(self, snap: dict) -> dict:
        """Atomically claim/freeze under live lease + branch reservation; persist before returning.
        Unique per contract/generation; same snap idempotent; block all mutable operations."""
        ...
    def read_closing(self, closure_id: str) -> dict:
        """Read authenticated manager-owned durable record, even after release."""
        ...
    def perform_verified_stage(self, record: dict, stage: str) -> dict:
        """Reconcile existing side effects before any retry. Execute only authorized fixed
        operation, independently verify its actual receipts/bytes and binding, return
        evidence. Unknown raises Blocked. COMPLETE persists terminal response before RELEASE."""
        ...
    def advance(self, record: dict, stage: str, evidence: dict) -> None:
        """Serializable compare-and-swap on record revision and fence, persist actual
        evidence and advance one stage. Never advance on mere return code."""
        ...
    def retain(self, closure_id: str, stage: str, reason: str) -> None:
        """Persist obstruction, keep original candidate/Last-Good and fence; release
        failure after COMPLETE is separately recorded RELEASE_PENDING."""
        ...

def on_work_pass(authority: Authority, request_id: str):
    """Called by independent manager after work, not by GPT/CI/STATUS."""
    snap = authority.verify_exact_work(request_id)
    if snap is None:
        return None
    record = snap.record()
    claimed = authority.claim_closing(record)
    need(claimed.get("snap") == record, "CLAIM_SCOPE_MISMATCH")
    return record["closure_id"]

def advance_once(authority: Authority, closure_id: str):
    """One durable stage. Existing manager owns scheduling and recovery, no second queue."""
    need(hex64(closure_id), "INVALID_CLOSURE")
    rec = authority.read_closing(closure_id)
    snap = rec["snap"]
    need(snap.get("closure_id") == closure_id and snap["construction_mode"] in MODES,
         "CLOSURE_SCOPE_MISMATCH")
    stage = rec["next_stage"]
    if stage is None:
        return rec
    need(stage in STAGES, "UNKNOWN_STAGE")
    try:
        evidence = authority.perform_verified_stage(rec, stage)
        need(isinstance(evidence, dict) and evidence.get("closure_id") == closure_id and
             evidence.get("construction_mode") == snap["construction_mode"] and
             evidence.get("stage") == stage and hex64(evidence.get("receipt_sha256")),
             "UNBOUND_STAGE_EVIDENCE")
        authority.advance(rec, stage, evidence)
    except Blocked as exc:
        authority.retain(closure_id, stage, str(exc))
        raise
    except Exception:
        authority.retain(closure_id, stage, "STAGE_INTERRUPTED_RECONCILE")
        raise
    return authority.read_closing(closure_id)

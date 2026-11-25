"""In-process native v6 manager integration. No second queue/lease authority.
The production Netcup manager supplies Backend over its own trusted in-process
interfaces, calls work_completed in its existing transaction, and starts the
independent closing scheduler. No permissive/fixture backend is provided.
"""
import fcntl
import os
import re
import socket
from contextlib import closing
from pathlib import Path
from typing import Protocol
import journal
from snap import Snap, Blocked, need, digest, hex64, MODES
from evidence import REGISTRY, verified_json, trusted, match
from github_release import HOST, PublicationBlocked
from source_export import ExportBlocked
from delivery import FENCE, expected_decl, PROFILE

class Backend(Protocol):
    def connect(self):
        """New connection to the same authoritative manager SQLite DB, FULL sync."""
        ...
    def dispatch_in_transaction(self, db, envelope):
        """Existing native API worker/lease queue; verify scope and enqueue atomically.
        STATUS is read-only; no long work inside this transaction."""
        ...
    def authorize_history(self, db, envelope, record):
        """Authenticate historical principal and lane without reassigning."""
        ...
    def bind_live_work(self, db, envelope, status):
        """Resolve live independently approved assignment; verify exact fence, actual
        work result, branch reservation and immutable manager-owned candidate."""
        ...
    def freeze_exact_work(self, db, context):
        """Atomically fence actual candidate and work queue in same transaction."""
        ...
    def retain_unverified_work(self, db, envelope, status, reason):
        """Fence unresolved work until independent reconciliation; no new feed."""
        ...
    def reauthorize_closing(self, record): ...
    def prepare_final(self, record): ...
    def seal_final(self, record, prepared_sha256, source_readback): ...
    def source_credential(self, record): ...
    def artifact_credential(self, record): ...
    def index_verified(self, record, final_receipt_sha256, publication_receipt_sha256): ...
    def release_verified(self, record): ...

def obstruction(exc):
    # Avoid copying exception messages containing source/credentials or URLs.
    reason=str(exc)
    return reason if isinstance(exc,(Blocked,PublicationBlocked,ExportBlocked)) and re.fullmatch(
        r"[A-Z][A-Z0-9_]{2,127}",reason) else "STAGE_INTERRUPTED_RECONCILE"

class NativeManager:
    def __init__(self, backend, delivery, proof_key):
        need(os.geteuid()==0 and socket.gethostname().split(".")[0]==HOST,
             "AUTHORIZED_NETCUP_MANAGER_REQUIRED")
        self.backend=backend; self.delivery=delivery; self.proof_key=proof_key
        with closing(backend.connect()) as db:
            with journal.transaction(db):
                journal.install(db)

    def work_completed(self, db, envelope, status):
        """Internal host callback for actual completed COMPILE. Call before making
        work reusable or releasing lane, inside its existing transaction.
        Unknown audit is retained; known NONMATCH is an ordinary work pass.
        """
        journal.require_transaction(db)
        feed=envelope["feed"]
        need(feed["operation"]=="COMPILE" and status["status"]=="NETCUP_WORK_PASS",
             "NOT_A_WORK_PASS")
        q={k:feed[k] for k in (*FENCE,"request_id","worker_id","operation","library_lock_sha256")}
        q["request_sha256"]=digest(feed)
        try:
            match(status,{**q,"schema":"spinal-native-status-v6"},"WORK_STATUS_SCOPE_MISMATCH")
            a=self.backend.bind_live_work(db,envelope,status)
            match(a,{"schema":"spinal-construction-assignment-v2","profile":PROFILE,
                     "construction_mode":q["construction_mode"],"worker_id":q["worker_id"],
                     "authorized_principal":envelope["principal_id"],
                     "toolchain":"leanprover/lean4:v4.33.0","mathlib_free_required":True,
                     "automatic_close":True,"gpt_commit_required":False},"WORK_ASSIGNMENT_SCOPE")
            need("execution_tag" not in a and
                 not a["github_destination"]["branch"].startswith("dummy/"),
                 "DUMMY_FORBIDDEN_IN_PRODUCTION")
            path=trusted(REGISTRY/"work-audits"/q["request_sha256"],directory=True)
            w,wh=verified_json(path/"work.json",path/"work.hmac",self.proof_key)
            match(w,{"schema":"spinal-construction-work-audit-v1",
                     **{k:q[k] for k in FENCE},"trigger_request_id":q["request_id"],
                     "trigger_request_sha256":q["request_sha256"],"principal_id":envelope["principal_id"],
                     "worker_id":q["worker_id"],"assignment_sha256":digest(a),
                     "provider_commit":a["provider_commit"],"library_lock_sha256":q["library_lock_sha256"],
                     "environment_lock_sha256":a["environment_lock_sha256"],
                     "foundation_sha256":a["foundation_sha256"],
                     "candidate_inventory_sha256":feed["packet"]["resulting_inventory_sha256"],
                     "clean_compile":True},"WORK_AUDIT_MISMATCH")
            if w["result"]=="NONMATCH":
                need(w.get("exact_type_match") is False,"AMBIGUOUS_NONMATCH")
                return {"snap":None,"obstruction":None}
            match(w,{"result":"MATCH","exact_type_match":True,"kernel_checked":True,
                     "transitive_axioms_accepted":True,"imports_verified":True,
                     "no_unresolved_premises":True,"serialized_proof_verified":True,
                     "exact_type_sha256":a["exact_elaborated_type_sha256"],
                     "axiom_policy_sha256":a["allowed_axiom_policy_sha256"],
                     "designated_declaration":expected_decl(a)["qualified_name"]},
                  "EXACT_WORK_AUDIT_INCOMPLETE")
            snap=Snap(**{k:q[k] for k in FENCE},
                      trigger_request_id=q["request_id"],trigger_request_sha256=q["request_sha256"],
                      candidate_inventory_sha256=w["candidate_inventory_sha256"],
                      work_audit_receipt_sha256=wh).record()
            context={"snap":snap,"principal_id":envelope["principal_id"],
                     "request":q,"assignment":a,"work_status":status}
        except Exception as exc:
            reason=obstruction(exc)
            self.backend.retain_unverified_work(db,envelope,status,reason)
            return {"snap":None,"obstruction":reason}
        # If either freeze or claim fails, caller must roll back the whole manager
        # transaction and retain the work; no partial snap or idle lane.
        self.backend.freeze_exact_work(db,context)
        journal.claim(db,context)
        return {"snap":snap,"obstruction":None}

    def project(self, rec):
        """Status is a view of durable journal; no proof advancement on polling."""
        status=dict(rec["context"]["work_status"])
        status["sequence"]+=rec["revision"]+1
        status["observed_at_utc"]=rec["observed_at_utc"]
        status["data"]={"snap":rec["snap"]}
        if rec["obstruction"]:
            status["data"]["obstruction"]=rec["obstruction"]
        if rec["terminal"] is None:
            status["status"]="CLOSING"; status["closure"]=None
            status["stage"]=("BLOCKED_"+rec["next_stage"]) if rec["obstruction"] else rec["next_stage"]
            status["release_state"]="HELD"
        else:
            t=rec["terminal"]
            status.update({k:t[k] for k in ("status","closure","release_state")})
            status["data"]["branch_flag"]=t["branch_flag"]
            status["stage"]="RELEASE_PENDING" if t["release_state"]!="RELEASED" else "COMPLETE"
        return status

    def dispatch(self,envelope):
        """Use with native_v6.manager_ingress, which verifies Unix peer and schema."""
        with closing(self.backend.connect()) as db:
            with journal.transaction(db):
                row=journal.historical(db,envelope["principal_id"],envelope["worker_id"],envelope["request_id"])
                if row is not None:
                    self.backend.authorize_history(db,envelope,row)
                    if envelope["method"]!="STATUS":
                        if digest(envelope["feed"])!=row["snap"]["trigger_request_sha256"]:
                            return 409,{"error":"REQUEST_ID_REUSE_CONFLICT"}
                    return 200,self.project(row)
                if envelope["method"]!="STATUS":
                    try:
                        journal.guard(db,envelope["worker_id"])
                    except Blocked:
                        return 409,{"error":"IDENTITY_SNAP_CLOSING_OR_RETAINED"}
                return self.backend.dispatch_in_transaction(db,envelope)

    def step(self):
        """Manager scheduler calls this independently of clients. Serialize stage
        side effects with a host-global advisory lock; database CAS persists progress.
        Existing state is retained across restart; an interrupted stage reconciles
        by immutable receipts and expected-head commits, never by blind overwrite.
        """
        locks=trusted(REGISTRY/"closing-locks",directory=True)
        fd=os.open(locks/"delivery.lock",os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
        try:
            try: fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError: return False
            trusted(locks/"delivery.lock",private=True)
            with closing(self.backend.connect()) as db:
                ids=journal.pending(db)
                if not ids: return False
                rec=journal.read(db,ids[0])
            try:
                row,terminal=self.delivery.perform(rec)
            except Exception as exc:
                with closing(self.backend.connect()) as db:
                    with journal.transaction(db):
                        journal.retain(db,rec,obstruction(exc))
                return True
            with closing(self.backend.connect()) as db:
                with journal.transaction(db):
                    journal.advance(db,rec,row,terminal)
            return True
        finally:
            os.close(fd)

    def run(self, stop_event):
        """Host-owned autonomous scheduler; STATUS cannot launch it."""
        while not stop_event.is_set():
            try:
                progressed=self.step()
            except Exception:
                # Host supervisor must record/alert; never synthesize closure or
                # clear a lease when persistence/locking infrastructure fails.
                raise
            if not progressed:
                stop_event.wait(1)

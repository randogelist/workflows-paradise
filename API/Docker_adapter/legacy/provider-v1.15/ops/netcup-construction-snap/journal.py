"""Durable snap journal, embedded in the authoritative Netcup manager's DB.
No new lease, queue or compiler. The host manager must use the same database
transaction for work-result freeze, guard, request status and snap claim.
"""
import json
import sqlite3
from datetime import datetime, timezone
from contextlib import contextmanager
from pathlib import Path
from snap import STAGES, Blocked, need, hex64

def dump(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False)

def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")

def install(db):
    db.execute("""CREATE TABLE IF NOT EXISTS construction_closing (
      closure_id TEXT PRIMARY KEY,
      worker_id TEXT NOT NULL,
      generation INTEGER NOT NULL,
      contract_sha256 TEXT NOT NULL,
      principal_id TEXT NOT NULL,
      request_id TEXT NOT NULL,
      context_json TEXT NOT NULL,
      stage_index INTEGER NOT NULL DEFAULT 0 CHECK(stage_index BETWEEN 0 AND 7),
      revision INTEGER NOT NULL DEFAULT 0,
      evidence_json TEXT NOT NULL DEFAULT '{}',
      obstruction TEXT,
      terminal_json TEXT,
      observed_at_utc TEXT NOT NULL,
      UNIQUE(worker_id, generation),
      UNIQUE(principal_id, worker_id, request_id)
    )""")
    db.execute("""CREATE INDEX IF NOT EXISTS construction_pending
                  ON construction_closing(stage_index, obstruction)""")

@contextmanager
def transaction(db):
    need(not db.in_transaction, "NESTED_TRANSACTION")
    db.execute("BEGIN IMMEDIATE")
    try:
        yield db
        db.commit()
    except BaseException:
        db.rollback()
        raise

def require_transaction(db):
    need(db.in_transaction, "MANAGER_TRANSACTION_REQUIRED")

def read(db, closure_id):
    row = db.execute("""SELECT context_json,stage_index,revision,evidence_json,
                        obstruction,terminal_json,observed_at_utc FROM construction_closing
                        WHERE closure_id=?""", (closure_id,)).fetchone()
    need(row is not None, "CLOSURE_NOT_FOUND")
    index = row[1]
    return {"context": json.loads(row[0]), "snap": json.loads(row[0])["snap"],
            "stage_index": index, "next_stage": STAGES[index] if index < len(STAGES) else None,
            "revision": row[2], "evidence": json.loads(row[3]), "obstruction": row[4],
            "terminal": json.loads(row[5]) if row[5] is not None else None,
            "observed_at_utc": row[6]}

def guard(db, worker_id):
    """Call within the same manager transaction before every mutable operation.
    A retained/blocked snap is still fenced until actual RELEASE is complete."""
    require_transaction(db)
    row = db.execute("""SELECT closure_id FROM construction_closing
                        WHERE worker_id=? AND stage_index < ?""",
                     (worker_id, len(STAGES))).fetchone()
    need(row is None, "IDENTITY_SNAP_CLOSING_OR_RETAINED")

def claim(db, context):
    """Only after independently authenticated exact work and live lease freeze.
    Context includes immutable assignment/contract and original request.
    The existing manager owns reservation and candidate immutability."""
    require_transaction(db)
    s, request = context["snap"], context["request"]
    cid = s["closure_id"]
    need(hex64(cid) and request["worker_id"] in tuple("Leaner_%02d" % i for i in range(1,9))
         and request["request_id"] == s["trigger_request_id"], "INVALID_CLOSING_CONTEXT")
    row = db.execute("""SELECT closure_id,context_json FROM construction_closing
                        WHERE worker_id=? AND generation=?""",
                     (request["worker_id"], s["generation"])).fetchone()
    if row:
        need(row[0] == cid and row[1] == dump(context), "CLOSURE_CONFLICT")
        return read(db, cid)
    guard(db, request["worker_id"])
    db.execute("""INSERT INTO construction_closing
                  (closure_id,worker_id,generation,contract_sha256,principal_id,request_id,context_json,observed_at_utc)
                  VALUES(?,?,?,?,?,?,?,?)""",
               (cid,request["worker_id"],s["generation"],s["contract_sha256"],
                context["principal_id"],request["request_id"],dump(context),now()))
    return read(db,cid)

def advance(db, record, evidence, terminal=None):
    require_transaction(db)
    cid, idx, rev = record["snap"]["closure_id"], record["stage_index"], record["revision"]
    need(idx < len(STAGES) and STAGES[idx] == evidence["stage"]
         and evidence["closure_id"] == cid
         and evidence["construction_mode"] == record["snap"]["construction_mode"]
         and hex64(evidence["receipt_sha256"]), "STAGE_EVIDENCE_UNBOUND")
    need((terminal is not None) == (STAGES[idx] in ("COMPLETE", "RELEASE")),
         "TERMINAL_UPDATE_REQUIRED")
    merged = dict(record["evidence"], **{STAGES[idx]: evidence})
    cur = db.execute("""UPDATE construction_closing SET stage_index=?,revision=revision+1,
              evidence_json=?,obstruction=NULL,terminal_json=COALESCE(?,terminal_json),observed_at_utc=?
              WHERE closure_id=? AND stage_index=? AND revision=?""",
              (idx+1,dump(merged),dump(terminal) if terminal is not None else None,now(),cid,idx,rev))
    need(cur.rowcount == 1, "STALE_CLOSING_REVISION")

def retain(db, record, reason):
    require_transaction(db)
    need(isinstance(reason,str) and 1<=len(reason)<=128, "BAD_OBSTRUCTION")
    cur = db.execute("""UPDATE construction_closing SET obstruction=?,revision=revision+1,observed_at_utc=?
                        WHERE closure_id=? AND stage_index=? AND revision=?""",
                     (reason,now(),record["snap"]["closure_id"],record["stage_index"],record["revision"]))
    need(cur.rowcount == 1, "STALE_CLOSING_REVISION")

def pending(db):
    return [r[0] for r in db.execute("""SELECT closure_id FROM construction_closing
                  WHERE stage_index < ? AND obstruction IS NULL ORDER BY rowid""",(len(STAGES),))]

def reconcile(db, closure_id, expected_revision):
    """Internal reviewed host operation, not a public route.
    Retry the same stage and closure; never clear the lease or source."""
    require_transaction(db)
    cur = db.execute("""UPDATE construction_closing SET obstruction=NULL,revision=revision+1,observed_at_utc=?
                        WHERE closure_id=? AND revision=? AND obstruction IS NOT NULL
                        AND stage_index < ?""",(now(),closure_id,expected_revision,len(STAGES)))
    need(cur.rowcount == 1,"RECONCILE_SCOPE_CHANGED")

def historical(db, principal, worker, request_id):
    row = db.execute("""SELECT closure_id FROM construction_closing
                        WHERE principal_id=? AND worker_id=? AND request_id=?""",
                     (principal,worker,request_id)).fetchone()
    return read(db,row[0]) if row else None

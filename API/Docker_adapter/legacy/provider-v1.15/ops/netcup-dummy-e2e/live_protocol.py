"""Read-only client-side validation for a separately approved live DUMMY API.
This does not implement a server, authorize an assignment, or certify a proof.
"""
import re
from dummy_protocol import validate_assignment
from snap import need, digest, hex64
import native_v6 as v6

HOST="v2202607376101477840"
DUMMY_PORT=19440
TAG="DUMMY"
PROFILE="spinal-dummy-live-assignment-v1"
FEED_SCHEMA="spinal-dummy-live-feed-v1"
STATUS_SCHEMA="spinal-dummy-live-status-v1"
SCOPE=("construction_mode","contract_sha256","lease_sha256","generation","workspace_epoch","library_lock_sha256")
STAGES=("ROOT_SNAP","FINALIZE","ARCHIVE","PUBLISH","INDEX","FLAG","COMPLETE","RELEASE")
ASSETS=("bundle.tar.gz","receipt.json","receipt.hmac","docker.tar")
LIMIT=2*1024**3
SHA=re.compile(r"[a-f0-9]{40}\Z")
ID=re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{2,75}\Z")

def fields(obj,keys,reason):
    need(isinstance(obj,dict) and set(obj)==set(keys),reason)

def match(obj,expected,reason):
    need(isinstance(obj,dict) and all(k in obj and obj[k]==v for k,v in expected.items()),reason)

def gitsha(x):
    return isinstance(x,str) and SHA.fullmatch(x) is not None

def positive(x):
    return type(x) is int and x>0

def repository(x):
    return isinstance(x,str) and re.fullmatch(r"randogelist/[A-Za-z0-9_.-]+",x) is not None and x.lower()!="randogelist/workflows-paradise"

def validate_plan(a):
    fields(a,("schema","execution_tag","root","principal_id","worker_id",
              "source","foundation","baseline_inventory",
              "old_scope","artifact_destination","module"),"LIVE_ASSIGNMENT_FIELDS")
    match(a,{"schema":PROFILE,"execution_tag":TAG,"worker_id":"Leaner_08"},"DUMMY_LANE_ONLY")
    validate_assignment(a["root"])
    root=a["root"]; d=root["destination"]
    need(repository(d["repository"]) and isinstance(a["principal_id"],str)
         and ID.fullmatch(a["principal_id"]),"DUMMY_PRINCIPAL_SCOPE")
    src=a["source"]
    fields(src,("repository","commit","path","git_blob_sha"),"SOURCE_SCOPE_FIELDS")
    need(src["repository"]==d["repository"] and gitsha(src["commit"]) and gitsha(src["git_blob_sha"])
         and isinstance(src["path"],str) and re.fullmatch(r"dummy/[A-Za-z0-9_./-]+\.lean",src["path"])
         and all(p not in ("",".","..") for p in src["path"].split("/"))
         and not src["path"].startswith("dummy/delivery/"),"PINNED_DUMMY_SOURCE_REQUIRED")
    fd=a["foundation"]
    fields(fd,("toolchain","mathlib_revision","foundation_sha256","environment_lock_sha256",
               "library_lock_sha256","image_id","compiler_build_sha256",
               "axiom_policy_sha256","exact_conditional_type_sha256"),"FOUNDATION_FIELDS")
    need(fd["toolchain"]=="leanprover/lean4:v4.33.0" and
         (fd["mathlib_revision"] is None or gitsha(fd["mathlib_revision"])) and
         isinstance(fd["image_id"],str) and re.fullmatch(r"sha256:[a-f0-9]{64}",fd["image_id"])
         and all(hex64(fd[k]) for k in ("foundation_sha256","environment_lock_sha256",
            "library_lock_sha256","compiler_build_sha256","axiom_policy_sha256",
            "exact_conditional_type_sha256")),"PINNED_FOUNDATION_REQUIRED")
    old=a["old_scope"]
    fields(old,SCOPE,"OLD_SCOPE_FIELDS")
    need(all(old[k] is None for k in ("construction_mode","contract_sha256","lease_sha256"))
         and all(type(old[k]) is int and old[k]>=0 for k in ("generation","workspace_epoch"))
         and hex64(old["library_lock_sha256"]),"DUMMY_IDLE_LEASE_REQUIRED")
    inv=a["baseline_inventory"]
    need(isinstance(inv,dict) and len(inv)<=256 and d["proof_path"] not in inv
         and all(v6.valid_path(k) and hex64(v) for k,v in inv.items()),"BASELINE_INVENTORY")
    need(v6.matches(v6.MODULE,a["module"]),"MODULE_LOCK_REQUIRED")
    ad=a["artifact_destination"]
    fields(ad,("repository","repository_id","release_id","visibility_scope","asset_prefix"),"ASSET_DESTINATION_FIELDS")
    need(repository(ad["repository"]) and re.fullmatch(r"[1-9][0-9]*",ad["repository_id"])
         and re.fullmatch(r"[1-9][0-9]*",ad["release_id"]) and
         ad["visibility_scope"]=="PRIVATE_DUMMY_ONLY" and isinstance(ad["asset_prefix"],str)
         and re.fullmatch(r"dummy-[A-Za-z0-9._-]{3,80}-",ad["asset_prefix"]),
         "SEPARATE_PRIVATE_DUMMY_RELEASE_REQUIRED")
    return a

def wrap(a,feed):
    v6.validate_feed(feed,a["worker_id"],feed["operation"])
    return {"schema":FEED_SCHEMA,"execution_tag":TAG,"assignment_sha256":digest(a),"request":feed}

def check_status(a,feed,body):
    match(body,{"schema":STATUS_SCHEMA,"execution_tag":TAG,"simulation":False,
                "proof_evidence":False,"production_registry_admission":False,
                "assignment_sha256":digest(a),"principal_id":a["principal_id"],
                "worker_id":a["worker_id"],"request_id":feed["request_id"],
                "request_sha256":digest(wrap(a,feed)),"operation":feed["operation"],
                **{k:feed[k] for k in SCOPE}},"LIVE_STATUS_SCOPE_MISMATCH")
    need(type(body.get("sequence")) is int and body["sequence"]>=0
         and body.get("status") in ("RECEIVED","QUEUED","RUNNING","RESETTING","RESET_COMPLETE",
          "NETCUP_WORK_PASS","CLOSING","DUMMY-ROOT-CLOSED","BLOCKED","FAILED_RETAINED",
          "INTERRUPTED","WORK_FAILED"),"INVALID_LIVE_STATUS")
    need(body["status"] not in ("BLOCKED","FAILED_RETAINED","INTERRUPTED","WORK_FAILED"),
         "LIVE_MANAGER_RETAINED_OR_BLOCKED")
    return body

def make_reset(a,event_id):
    return {"schema":v6.REQUEST_SCHEMA,"worker_id":a["worker_id"],"operation":"RESET_TARGET",
            "request_id":event_id+"-reset",**a["old_scope"],"target_construction_mode":"ROOT",
            "target_assignment_sha256":digest(a)}

def active_scope(a,body):
    x=body["data"]["active_workspace"]; old=a["old_scope"]; fd=a["foundation"];d=a["root"]["destination"]
    match(x,{"assignment_sha256":digest(a),
             "construction_mode":"ROOT","toolchain":fd["toolchain"],"library_lock_sha256":fd["library_lock_sha256"],
             "source_inventory_sha256":digest(a["baseline_inventory"]),
             "destination":d},"RESET_ASSIGNMENT_MISMATCH")
    need(hex64(x["lease_sha256"]) and all(type(x[k]) is int and x[k]>old[k] for k in
         ("generation","workspace_epoch")),"RESET_FENCE_MISMATCH")
    # The materialized contract is calculated only after the server allocates
    # the lease. Do not include its digest inside the assignment it hashes.
    contract={"schema":"spinal-dummy-live-contract-v1","execution_tag":TAG,
              "assignment_sha256":digest(a),"construction_mode":"ROOT",
              "principal_id":a["principal_id"],"worker_id":a["worker_id"],
              "lease_sha256":x["lease_sha256"],"generation":x["generation"]}
    need(x["contract_sha256"]==digest(contract),"MATERIALIZED_CONTRACT_DIGEST_MISMATCH")
    return {k:x[k] for k in SCOPE}

def make_feed(a,active,event_id,raw):
    import hashlib
    d=a["root"]["destination"]; inv=a["baseline_inventory"]; fd=a["foundation"]
    need(hashlib.sha256(raw).hexdigest()==a["root"]["source_sha256"],"SOURCE_BYTES_MISMATCH")
    rid=event_id+"-feed"; path=d["proof_path"]
    packet={"schema":"spinal-code-packet-v1","request_id":rid,"lease_sha256":active["lease_sha256"],
            "base_inventory_sha256":digest(inv),
            "resulting_inventory_sha256":digest({**inv,path:a["root"]["source_sha256"]}),
            "environment_lock_sha256":fd["environment_lock_sha256"],"toolchain":fd["toolchain"],
            "dependency_mode":"CACHE_ONLY","files":[{"path":path,"action":"add","prior_sha256":None,
              "new_sha256":a["root"]["source_sha256"],"code":raw.decode("utf-8","strict")}],
            "cmd":{"operation":"BUILD","modules":[a["module"]]}}
    f={"schema":v6.REQUEST_SCHEMA,"worker_id":a["worker_id"],"operation":"COMPILE","request_id":rid,
       **active,"packet":packet,"packet_sha256":digest(packet)}
    wrap(a,f)
    return f

def terminal(a,feed,body):
    check_status(a,feed,body)
    match(body,{"status":"DUMMY-ROOT-CLOSED","release_state":"RELEASED"},"LIVE_CLOSURE_AND_RELEASE_REQUIRED")
    c=body["closure"]; s=c["snap"]; fd=a["foundation"]; root=a["root"]
    match(s,{"snap_kind":"ROOT_SNAP","execution_tag":TAG,"construction_mode":"ROOT",
             "assignment_sha256":digest(a),"trigger_request_id":feed["request_id"],
             "trigger_request_sha256":digest(wrap(a,feed)),
             "candidate_inventory_sha256":feed["packet"]["resulting_inventory_sha256"],
             **{k:feed[k] for k in ("contract_sha256","lease_sha256","generation","workspace_epoch")}},
          "LIVE_SNAP_SCOPE_MISMATCH")
    need(hex64(s["work_audit_receipt_sha256"]) and hex64(s["closure_id"]) and
         s["closure_id"]==digest({"schema":"spinal-dummy-live-snap-v1",
                                  **{k:v for k,v in s.items() if k!="closure_id"}}),"LIVE_SNAP_DIGEST")
    match(c,{"execution_tag":TAG,"conditional_type":root["expected_type_display"],
             "proof_evidence":False,"production_registry_admission":False,
             "destination":root["destination"],"artifact_destination":a["artifact_destination"]},
          "DUMMY_CLOSURE_SCOPE")
    compiler=c["compiler"]
    match(compiler,{"host":HOST,"execution_host":"NETCUP_ONLY","actual_docker_compile":True,
          "conditional_kernel_audit_verified":True,"exact_conditional_type_sha256":fd["exact_conditional_type_sha256"],
          "designated_declaration":root["designated_declaration"],
          "toolchain":fd["toolchain"],"mathlib_revision":fd["mathlib_revision"],
          "foundation_sha256":fd["foundation_sha256"],"environment_lock_sha256":fd["environment_lock_sha256"],
          "library_lock_sha256":fd["library_lock_sha256"],"compiler_build_sha256":fd["compiler_build_sha256"],
          "axiom_policy_sha256":fd["axiom_policy_sha256"],"image_id":fd["image_id"],
          "work_audit_receipt_sha256":s["work_audit_receipt_sha256"]},"ACTUAL_CONDITIONAL_COMPILER_EVIDENCE_REQUIRED")
    need(hex64(compiler["container_id"]) and hex64(compiler["final_audit_receipt_sha256"]),
         "COMPILER_RECEIPT_INCOMPLETE")
    history=c["stage_history"]
    need(isinstance(history,list) and len(history)==len(STAGES) and
         [x["stage"] for x in history]==list(STAGES) and
         all(hex64(x["receipt_sha256"]) for x in history),"STAGE_HISTORY_INCOMPLETE")
    for key in ("source_commit","source_tree","flag_commit","flag_tree"):
        need(gitsha(c[key]),"GIT_RECEIPT_INCOMPLETE")
    for key in ("final_source_sha256","flag_sha256","final_receipt_sha256","test_ledger_receipt_sha256",
                "docker_archive_id","docker_save_sha256","publication_readback_receipt_sha256"):
        need(hex64(c[key]),"CLOSURE_DIGEST_INCOMPLETE")
    need(positive(c["docker_save_bytes"]),"ARCHIVE_SIZE_REQUIRED")
    assets=c["assets"]; fields(assets,ASSETS,"ASSETS_INCOMPLETE")
    prefix=a["artifact_destination"]["asset_prefix"]
    for kind,row in assets.items():
        fields(row,("asset_id","name","sha256","bytes","readback_verified"),"ASSET_FIELDS")
        need(positive(row["asset_id"]) and hex64(row["sha256"]) and positive(row["bytes"])
             and row["bytes"]<LIMIT and row["readback_verified"] is True
             and row["name"]==prefix+row["sha256"]+"."+kind,"ASSET_RECEIPT_MISMATCH")
    need(assets["receipt.json"]["sha256"]==c["final_receipt_sha256"]
         and assets["docker.tar"]["sha256"]==c["docker_save_sha256"]
         and assets["docker.tar"]["bytes"]==c["docker_save_bytes"]
         and len({x["asset_id"] for x in assets.values()})==len(ASSETS),"ASSET_DIGEST_MISMATCH")
    return c

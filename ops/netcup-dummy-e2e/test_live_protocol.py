"""Synthetic validator regression only: never use these hashes as host evidence."""
import copy
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/"ops/netcup-construction-snap"),
              str(ROOT/"ops/netcup-native-api/candidate-v6"),
              str(ROOT/"ops/netcup-construction-dummy"),str(Path(__file__).resolve().parent)]
from live_protocol import *
from snap import Blocked

def reject(fn):
    try:fn()
    except (Blocked,v6.Reject,KeyError,TypeError,ValueError):return
    raise AssertionError("expected rejection")

def run():
    a=json.loads((Path(__file__).parent/"run-event.example.json").read_text())["assignment"]
    raw=b"-- Synthetic fixture, never compiled\n"
    a["root"].update(source_sha256=hashlib.sha256(raw).hexdigest(),provider_commit="1"*40)
    a.update(principal_id="dummy-fixture-only",baseline_inventory={},module="QFB_DUMMY")
    fd=a["foundation"]
    for k in ("foundation_sha256","environment_lock_sha256","library_lock_sha256",
              "compiler_build_sha256","axiom_policy_sha256","exact_conditional_type_sha256"):
        fd[k]="2"*64
    fd["image_id"]="sha256:"+"3"*64
    a["old_scope"].update(generation=0,workspace_epoch=0,library_lock_sha256="4"*64)
    a["artifact_destination"]["release_id"]="123"
    validate_plan(a)
    bad=copy.deepcopy(a);bad["artifact_destination"]["visibility_scope"]="PUBLIC"
    reject(lambda:validate_plan(bad))
    reset=make_reset(a,"FIXTURE-ONLY")
    assert wrap(a,reset)["assignment_sha256"]==digest(a)
    contract={"schema":"spinal-dummy-live-contract-v1","execution_tag":TAG,
              "assignment_sha256":digest(a),"construction_mode":"ROOT",
              "principal_id":a["principal_id"],"worker_id":a["worker_id"],
              "lease_sha256":"5"*64,"generation":1}
    active={"data":{"active_workspace":{"assignment_sha256":digest(a),
      "construction_mode":"ROOT","contract_sha256":digest(contract),"lease_sha256":"5"*64,
      "generation":1,"workspace_epoch":1,"toolchain":fd["toolchain"],
      "library_lock_sha256":fd["library_lock_sha256"],"source_inventory_sha256":digest({}),
      "destination":a["root"]["destination"]}}}
    scope=active_scope(a,active)
    bad=copy.deepcopy(active);bad["data"]["active_workspace"]["contract_sha256"]="0"*64
    reject(lambda:active_scope(a,bad))
    feed=make_feed(a,scope,"FIXTURE-ONLY",raw)
    reject(lambda:make_feed(a,scope,"FIXTURE-ONLY",b"changed"))
    s={"snap_kind":"ROOT_SNAP","execution_tag":TAG,"construction_mode":"ROOT",
       "assignment_sha256":digest(a),"trigger_request_id":feed["request_id"],
       "trigger_request_sha256":digest(wrap(a,feed)),
       "candidate_inventory_sha256":feed["packet"]["resulting_inventory_sha256"],
       **{k:feed[k] for k in ("contract_sha256","lease_sha256","generation","workspace_epoch")},
       "work_audit_receipt_sha256":"6"*64}
    s["closure_id"]=digest({"schema":"spinal-dummy-live-snap-v1",**s})
    c={"execution_tag":TAG,"conditional_type":a["root"]["expected_type_display"],
       "proof_evidence":False,"production_registry_admission":False,
       "destination":a["root"]["destination"],"artifact_destination":a["artifact_destination"],
       "snap":s,"compiler":{"host":HOST,"execution_host":"NETCUP_ONLY","actual_docker_compile":True,
          "conditional_kernel_audit_verified":True,"exact_conditional_type_sha256":fd["exact_conditional_type_sha256"],
          "designated_declaration":a["root"]["designated_declaration"],"toolchain":fd["toolchain"],
          "mathlib_revision":fd["mathlib_revision"],"foundation_sha256":fd["foundation_sha256"],
          "environment_lock_sha256":fd["environment_lock_sha256"],"library_lock_sha256":fd["library_lock_sha256"],
          "compiler_build_sha256":fd["compiler_build_sha256"],"axiom_policy_sha256":fd["axiom_policy_sha256"],
          "image_id":fd["image_id"],"work_audit_receipt_sha256":"6"*64,
          "container_id":"7"*64,"final_audit_receipt_sha256":"8"*64},
       "stage_history":[{"stage":stage,"receipt_sha256":"9"*64} for stage in STAGES],
       **{k:"a"*40 for k in ("source_commit","source_tree","flag_commit","flag_tree")},
       **{k:"b"*64 for k in ("final_source_sha256","flag_sha256","final_receipt_sha256",
            "test_ledger_receipt_sha256","docker_archive_id","docker_save_sha256",
            "publication_readback_receipt_sha256")},"docker_save_bytes":123}
    c["assets"]={k:{"asset_id":i+1,"name":a["artifact_destination"]["asset_prefix"]+"b"*64+"."+k,
                    "sha256":"b"*64,"bytes":123,"readback_verified":True}
                 for i,k in enumerate(ASSETS)}
    body={"schema":STATUS_SCHEMA,"execution_tag":TAG,"simulation":False,"proof_evidence":False,
          "production_registry_admission":False,"assignment_sha256":digest(a),
          "principal_id":a["principal_id"],"worker_id":a["worker_id"],"request_id":feed["request_id"],
          "request_sha256":digest(wrap(a,feed)),"operation":"COMPILE",**scope,
          "sequence":1,"status":"DUMMY-ROOT-CLOSED","release_state":"RELEASED","closure":c}
    # Validation of a fabricated response shape, not authentication or proof.
    assert terminal(a,feed,body)==c
    reject(lambda:terminal(a,feed,{**body,"simulation":True}))
    reject(lambda:terminal(a,feed,{**body,"release_state":"RELEASE_PENDING"}))
    for key,val in (("production_registry_admission",True),("conditional_type","R"),
                    ("stage_history",[]),("docker_save_bytes",124)):
        b=copy.deepcopy(body);b["closure"][key]=val
        reject(lambda:terminal(a,feed,b))
    b=copy.deepcopy(body);b["closure"]["compiler"]["actual_docker_compile"]=False
    reject(lambda:terminal(a,feed,b))
    b=copy.deepcopy(body);b["closure"]["snap"]["closure_id"]="0"*64
    reject(lambda:terminal(a,feed,b))
    print("DUMMY_E2E_VALIDATOR_FIXTURE_PASS; synthetic shape only; no live proof or delivery")

if __name__=="__main__":
    run()

"""Isolated regression of real v6 validators, snap digest and SQLite journal.
All Git delivery and archive artifacts are disposable fixture operations.
No real proof signer, Lean/Lake, Docker, external HTTP, production registry,
production credentials, or real branch write. Only this fixture uses mock
stage evidence; all results carry DUMMY and simulation=true.
"""
import hashlib
import io
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tarfile
import tempfile

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/"ops/netcup-construction-snap"),
              str(ROOT/"ops/netcup-native-api/candidate-v6"),
              str(ROOT/"ops/netcup-construction-dummy")]
import journal
from snap import Blocked, STAGES, digest
import native_v6 as api
from dummy_protocol import *

def sha(data):
    return hashlib.sha256(data).hexdigest()

def reject(fn):
    try:
        fn()
    except (Blocked,api.Reject,KeyError,ValueError):
        return
    raise AssertionError("expected rejection")

def git(repo,*args,input=None):
    return subprocess.check_output(["git","-C",str(repo),*args],input=input,
                                   stderr=subprocess.DEVNULL).decode().strip()

def cas(repo,branch,expected,commit):
    proc=subprocess.run(["git","-C",str(repo),"update-ref","refs/heads/"+branch,commit,expected],
                        stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    return proc.returncode==0

def stage_receipt(s,stage,data):
    return {"stage":stage,"closure_id":s["closure_id"],"construction_mode":"ROOT",
            "receipt_sha256":digest({"schema":"DUMMY_SIMULATION_STAGE",**data}),
            "data":data,"execution_tag":"DUMMY","proof_evidence":False}

def run():
    results=[]
    with tempfile.TemporaryDirectory(prefix="spinal-dummy-sim-") as td:
        root=Path(td); repo=root/"fixture-git";repo.mkdir()
        git(repo,"init","--initial-branch=dummy/QFB-root-snap")
        git(repo,"config","user.email","fixture@example.invalid")
        git(repo,"config","user.name","DUMMY fixture")
        (repo/"README").write_text("DUMMY simulation only\n")
        git(repo,"add","README");git(repo,"commit","-m","fixture baseline")
        branch="dummy/QFB-root-snap"; head=git(repo,"rev-parse","HEAD")
        tree=git(repo,"rev-parse","HEAD^{tree}")
        # The real QFB candidate is retained on Mathbook. This abstract R -> R
        # string is only the transport fixture; it is never compiled.
        source=b"-- DUMMY transport fixture, never compiled\n theorem qfb_dummy (R : Prop) (h : R) : R := h\n"
        a={"schema":DUMMY_SCHEMA,"execution_tag":TAG,"construction_mode":"ROOT",
           "root_id":"QFB_DUMMY","designated_declaration":"qfb_dummy","target_proposition":"R",
           "explicit_premise":"R","expected_type_display":"R → R",
           "source_sha256":sha(source),"provider_commit":"1"*40,
           "destination":{"repository":"randogelist/Mathbook","repository_id":"1471642416",
                          "branch":branch,"expected_branch_head":head,"baseline_tree":tree,
                          "proof_path":"dummy/delivery/QFB_DUMMY.lean","flag_path":DUMMY_FLAG},
           "production_registry_admission":False,"proof_evidence":False}
        validate_assignment(a)
        reject(lambda:validate_assignment({**a,"execution_tag":"PRODUCTION"}))
        reject(lambda:validate_assignment({**a,"expected_type_display":"R"}))
        reject(lambda:validate_assignment({**a,"destination":{**a["destination"],"branch":"main"}}))
        reject(lambda:validate_assignment({**a,"production_registry_admission":True}))
        results.append("DUMMY_TAG_PREMISE_DESTINATION_ISOLATION")
        def wrap(f):
            return {"schema":"spinal-dummy-feed-v1","execution_tag":"DUMMY",
                    "assignment_sha256":digest(a),"request":f}
        base={"schema":api.REQUEST_SCHEMA,"worker_id":"Leaner_08","generation":0,
              "workspace_epoch":0,"contract_sha256":None,"lease_sha256":None,
              "library_lock_sha256":"2"*64,"construction_mode":None}
        reset={**base,"operation":"RESET_TARGET","request_id":"DUMMY-RESET-0001",
               "target_construction_mode":"ROOT","target_assignment_sha256":digest(a)}
        bind_request(a,wrap(reset),"RESET_TARGET",api.validate_feed)
        reject(lambda:api.validate_feed(wrap(reset),"Leaner_08","RESET_TARGET"))
        reject(lambda:bind_request(a,wrap({**reset,"target_assignment_sha256":"3"*64}),
                                   "RESET_TARGET",api.validate_feed))
        f={**base,"operation":"COMPILE","request_id":"DUMMY-FEED-0001",
           "construction_mode":"ROOT","generation":1,"workspace_epoch":1,
           "contract_sha256":digest({"assignment":digest(a),"tag":"DUMMY"}),
           "lease_sha256":"4"*64}
        packet={"schema":"spinal-code-packet-v1","request_id":f["request_id"],
                "lease_sha256":f["lease_sha256"],"base_inventory_sha256":"5"*64,
                "resulting_inventory_sha256":digest({"path":a["destination"]["proof_path"],"sha":sha(source)}),
                "environment_lock_sha256":"6"*64,"toolchain":"leanprover/lean4:v4.33.0",
                "dependency_mode":"CACHE_ONLY","files":[{"path":a["destination"]["proof_path"],
                    "action":"add","prior_sha256":None,"new_sha256":sha(source),"code":source.decode()}],
                "cmd":{"operation":"CHECK","modules":["QFB_DUMMY"]}}
        f.update(packet=packet,packet_sha256=digest(packet))
        bind_request(a,wrap(f),"COMPILE",api.validate_feed)
        reject(lambda:bind_request(a,{**wrap(f),"execution_tag":"REAL"},"COMPILE",api.validate_feed))
        reject(lambda:bind_request(a,wrap({**f,"packet_sha256":"0"*64}),"COMPILE",api.validate_feed))
        results.append("REAL_V6_PACKET_VALIDATION_AND_DUMMY_RESET")
        s=fixture_snap(a,f); cid=s["closure_id"]
        body={**f,"request_sha256":digest(f),"data":{"snap":s}}
        api.validate_snap(body)
        reject(lambda:api.validate_snap({**body,"data":{"snap":{**s,"closure_id":"0"*64}}}))
        dbpath=root/"fixture.sqlite"
        db=sqlite3.connect(dbpath)
        with journal.transaction(db):
            journal.install(db)
            ctx={"snap":s,"request":{"worker_id":f["worker_id"],"request_id":f["request_id"]},
                 "principal_id":"dummy-test-principal","assignment":a,"execution_tag":"DUMMY"}
            journal.claim(db,ctx);journal.claim(db,ctx)
            reject(lambda:journal.guard(db,f["worker_id"]))
            reject(lambda:journal.claim(db,{**ctx,"assignment":{**a,"root_id":"OTHER"}}))
        assert journal.historical(db,"wrong-principal",f["worker_id"],f["request_id"]) is None
        assert journal.pending(db)==[cid]
        results.append("REAL_SNAP_DIGEST_ATOMIC_CLAIM_MUTATION_FENCE")
        # Create real Git objects in disposable local repo. CAS expected head is
        # exercised with a deliberately stale base, then the correct base.
        path=repo/a["destination"]["proof_path"];path.parent.mkdir(parents=True)
        path.write_bytes(source)
        git(repo,"add",a["destination"]["proof_path"])
        newtree=git(repo,"write-tree")
        commit=git(repo,"commit-tree",newtree,"-p",head,input=b"[DUMMY][ROOT-FINALIZE]\n")
        assert not cas(repo,branch,"0"*40,commit)
        assert cas(repo,branch,head,commit)
        assert git(repo,"rev-parse","HEAD")==commit
        assert subprocess.check_output(["git","-C",str(repo),"show",commit+":"+a["destination"]["proof_path"]])==source
        results.append("FIXTURE_EXPECTED_HEAD_CAS_AND_ACTUAL_GIT_BYTE_READBACK")
        def advance(stage,data,term=None):
            record=journal.read(db,cid); assert record["next_stage"]==stage
            with journal.transaction(db):journal.advance(db,record,stage_receipt(s,stage,data),term)
        advance("FINALIZE",{"source_commit":commit,"source_sha256":sha(source)})
        archive=root/"fixture.tar"
        # This is a synthetic archive, not a Docker image or Lean binary.
        with tarfile.open(archive,"w") as t:
            m=tarfile.TarInfo("dummy-source.lean");m.size=len(source)
            t.addfile(m,io.BytesIO(source))
        with tarfile.open(archive,"r") as t:assert t.extractfile("dummy-source.lean").read()==source
        archived=archive.read_bytes(); ah=sha(archived)
        advance("ARCHIVE",{"fixture_archive_sha256":ah,"docker_executed":False})
        # Simulate lost/invalid readback, retain candidate and original lease,
        # then reopen database and reconcile same closure and stage.
        record=journal.read(db,cid)
        with journal.transaction(db):journal.retain(db,record,"DUMMY_FIXTURE_READBACK_FAILURE")
        assert journal.pending(db)==[]
        with journal.transaction(db):reject(lambda:journal.guard(db,f["worker_id"]))
        db.close();db=sqlite3.connect(dbpath)
        record=journal.read(db,cid);assert record["next_stage"]=="PUBLISH" and record["obstruction"]
        with journal.transaction(db):journal.reconcile(db,cid,record["revision"])
        published=root/"fixture-upload.tar";published.write_bytes(archived)
        assert sha(published.read_bytes())==ah
        advance("PUBLISH",{"fixture_upload_sha256":ah,"github_upload_executed":False})
        results.append("FIXTURE_ARCHIVE_HASH_AND_REAL_JOURNAL_RESTART_RECOVERY")
        # Distinct test ledger, never the production registry.
        test_index=root/"dummy-index.json"
        test_index.write_text(json.dumps({"execution_tag":"DUMMY","closure_id":cid,
                        "production_registry_admission":False,"proof_evidence":False}))
        advance("INDEX",{"test_index_sha256":sha(test_index.read_bytes()),
                         "production_registry_admission":False})
        flag={"schema":"spinal-dummy-closure-flag-v1","execution_tag":"DUMMY",
              "closure_id":cid,"conditional_type":a["expected_type_display"],
              "simulation":True,"proof_evidence":False,"production_registry_admission":False}
        fp=repo/DUMMY_FLAG;fp.parent.mkdir();fp.write_text(json.dumps(flag,sort_keys=True))
        git(repo,"add",DUMMY_FLAG);ft=git(repo,"write-tree")
        fc=git(repo,"commit-tree",ft,"-p",commit,input=b"[DUMMY][CONDITIONAL-CLOSURE]\n")
        assert cas(repo,branch,commit,fc)
        assert git(repo,"diff-tree","--no-commit-id","--name-only","-r",commit,fc)==DUMMY_FLAG
        assert not (repo/".spinal/UNCONDITIONAL.json").exists()
        advance("FLAG",{"flag_commit":fc,"flag_path":DUMMY_FLAG})
        term=terminal(a,s,flag,True)
        advance("COMPLETE",term,term)
        assert journal.read(db,cid)["terminal"]["status"]=="DUMMY_SIMULATION_COMPLETE"
        with journal.transaction(db):reject(lambda:journal.guard(db,f["worker_id"]))
        advance("RELEASE",{"fixture_release":True},{**term,"fixture_release":True})
        with journal.transaction(db):journal.guard(db,f["worker_id"])
        assert journal.read(db,cid)["next_stage"] is None
        assert journal.historical(db,"dummy-test-principal",f["worker_id"],f["request_id"])["terminal"]["proof_evidence"] is False
        db.close()
        results.append("TEST_INDEX_SEPARATE_FLAG_TERMINAL_BEFORE_RELEASE_HISTORICAL_STATUS")
    return {"schema":"spinal-dummy-architecture-test-v1","execution_tag":"DUMMY",
            "simulation":True,"checks":results,"status":"DUMMY_SIMULATION_COMPLETE",
            "lean_executed":False,"docker_executed":False,"github_push_executed":False,
            "production_registry_admission":False,"proof_evidence":False}

if __name__=="__main__":
    print(json.dumps(run(),sort_keys=True))

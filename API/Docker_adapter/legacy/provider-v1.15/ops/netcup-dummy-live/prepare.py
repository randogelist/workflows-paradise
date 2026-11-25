"""Operator-only provisioning of one exact QFB DUMMY E2E assignment.
No Lean/Lake/compiler launch, no production registry, no automatic activation.
"""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from common import *
from compile_qfb import exact_input
from delivery_qfb import DummyExporter,DummyRelease
from live_protocol import validate_plan
from run_e2e import source_bytes
from github_release import API,_request,_json_response
import argparse,getpass,secrets

def prepare(args):
    root_host();os.umask(0o077)
    need(args.approve_fixed_qfb_dummy and args.maintenance_only,"EXPLICIT_DUMMY_MAINTENANCE_APPROVAL_REQUIRED")
    revision=read(ROOT/"REVISION",limit=128).decode().strip()
    need(re.fullmatch(r"[a-f0-9]{40}",revision),"EXACT_INSTALLED_REVISION_REQUIRED")
    fd=foundation_fields();idle_gate()
    need(not CONF.exists() or not any(CONF.iterdir()),"EXISTING_APPROVAL_RECONCILE")
    # Do not print or pass this token on the command line. Restrict it to
    # Mathbook contents read/write; never reuse a production or root token.
    if args.git_write_token_file:
        token=read(args.git_write_token_file,limit=1024,private=True).decode().strip()
    else:
        token=getpass.getpass("Dedicated Mathbook GitHub write token (not echoed): ").strip()
    need(token and len(token)<=512 and "\n" not in token and "\r" not in token,"GITHUB_WRITE_TOKEN_REQUIRED")
    event="QFB-DUMMY-E2E-LIVE-0001"
    dest={"repository":SOURCE_REPO,"repository_id":"1471642416","branch":DEST_BRANCH,
          "expected_branch_head":SOURCE_COMMIT,"baseline_tree":DEST_TREE,
          "proof_path":"dummy/delivery/QFB_DUMMY.lean","flag_path":".spinal/DUMMY-CLOSURE.json"}
    root={"schema":"spinal-dummy-root-assignment-v1","execution_tag":"DUMMY",
          "construction_mode":"ROOT","root_id":"QFB_DUMMY","designated_declaration":QFB_NAME,
          "target_proposition":QFB_PROP,"explicit_premise":QFB_PROP,
          "expected_type_display":QFB_PROP+" → "+QFB_PROP,"source_sha256":None,
          "provider_commit":revision,"destination":dest,"production_registry_admission":False,
          "proof_evidence":False}
    a={"schema":"spinal-dummy-live-assignment-v1","execution_tag":"DUMMY","root":root,
       "principal_id":"qfb-dummy-e2e","worker_id":"Leaner_08",
       "source":{"repository":SOURCE_REPO,"commit":SOURCE_COMMIT,"path":SOURCE_PATH,"git_blob_sha":SOURCE_BLOB},
       "foundation":fd,"baseline_inventory":{},"old_scope":{"construction_mode":None,
          "contract_sha256":None,"lease_sha256":None,"generation":0,"workspace_epoch":0,
          "library_lock_sha256":fd["library_lock_sha256"]},
       "artifact_destination":{"repository":SOURCE_REPO,"repository_id":"1471642416",
          "release_id":None,"visibility_scope":"PRIVATE_DUMMY_ONLY","asset_prefix":"dummy-"+event+"-"},
       "module":"QFB_DUMMY"}
    exporter=DummyExporter(a,token);exporter.baseline_check()
    # Obtain the pinned source bytes using the exporter before setting the hash.
    leaf=exporter.tree(DEST_TREE)[SOURCE_PATH]
    need(leaf==("100644","blob",SOURCE_BLOB),"PINNED_QFB_SOURCE_MISMATCH")
    raw=exporter.read_blob(SOURCE_BLOB);root["source_sha256"]=sha(raw)
    exact_input(a,raw)
    if args.create_private_dummy_release:
        tag="dummy-QFB-root-snap-e2e-0001"
        # Create only this dedicated release in the already-verified private repo.
        payload={"tag_name":tag,"target_commitish":SOURCE_COMMIT,"name":"DUMMY QFB root-snap E2E",
                 "body":"Conditional QFB implies QFB infrastructure test only; no production proof evidence.",
                 "draft":False,"prerelease":True}
        headers=dict(exporter.headers,**{"Content-Type":"application/json"})
        row=_json_response(*_request(API,"POST",exporter.base+"/releases",headers,canonical(payload)),201)
        need(row["tag_name"]==tag and row["draft"] is False and type(row["id"]) is int,
             "DUMMY_RELEASE_CREATION_UNVERIFIED")
        release_id=str(row["id"])
    else:
        release_id=args.release_id
    a["artifact_destination"]["release_id"]=release_id
    validate_plan(a)
    mkdir(STATE)
    # Check the actual release is still private and scope-matched.
    DummyRelease(a,token,STATE).verify()
    mkdir(CONF)
    api_token=secrets.token_urlsafe(48)
    approval={"schema":"spinal-dummy-host-approval-v1","event_id":event,"maintenance_only":True,
              "production_admission":False,"assignment":a,"assignment_sha256":digest(a),
              "api_token_sha256":sha(api_token.encode())}
    save_once(CONF/"github-write.token",token.encode())
    save_once(CONF/"api.token",api_token.encode())
    save_once(CONF/"dummy-signing.key",secrets.token_bytes(32))
    save_once(CONF/"QFB_DUMMY.lean",raw)
    save_once(CONF/"run-event.json",canonical({"schema":"spinal-dummy-e2e-event-v1","event_id":event,
                "mode":"RUN","assignment":a,"observation_window_seconds":720})+b"\n")
    # Approval is written last: partial provisioning cannot start a service.
    save_once(CONF/"approval.json",canonical(approval))
    print(json.dumps({"status":"DUMMY_ASSIGNMENT_APPROVED_ON_HOST","assignment_sha256":digest(a),
          "run_event":str(CONF/"run-event.json"),"release_id":release_id,
          "event_id":event,"compiler_executed":False,"service_activated":False,
          "production_admission":False,"proof_evidence":False},sort_keys=True))
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--approve-fixed-qfb-dummy",action="store_true")
    p.add_argument("--maintenance-only",action="store_true")
    p.add_argument("--git-write-token-file",type=Path)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--release-id")
    g.add_argument("--create-private-dummy-release",action="store_true")
    args=p.parse_args()
    if args.release_id is not None:need(re.fullmatch(r"[1-9][0-9]*",args.release_id),"RELEASE_ID_REQUIRED")
    prepare(args)
if __name__=="__main__":
    try:main()
    except Exception as e:
        print("DUMMY_APPROVAL_BLOCKED_RECONCILE",file=sys.stderr)
        raise SystemExit(1) from None

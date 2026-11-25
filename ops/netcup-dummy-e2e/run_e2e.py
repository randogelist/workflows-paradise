"""API-only E2E observer. Runs on the restricted Netcup relay.
Never launches Lean, Lake, Docker, Git push, or a receipt signer.
"""
import base64
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import socket
import sys
import time
from urllib.parse import quote, urlsplit
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/"ops/netcup-construction-snap"),
              str(ROOT/"ops/netcup-native-api/candidate-v6"),
              str(ROOT/"ops/netcup-construction-dummy"),str(Path(__file__).resolve().parent)]
from live_protocol import *
from snap import Blocked

def canonical(v):
    return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode()

def sha(b):
    return hashlib.sha256(b).hexdigest()

def safe_json(raw):
    def pairs(rows):
        result={}
        for k,v in rows:
            need(k not in result,"DUPLICATE_JSON_FIELD")
            result[k]=v
        return result
    return json.loads(raw.decode("utf-8","strict"),object_pairs_hook=pairs)

def http_json(host,port,method,path,token=None,body=None,tls=False):
    cls=http.client.HTTPSConnection if tls else http.client.HTTPConnection
    conn=cls(host,port,timeout=20)
    headers={"User-Agent":"spinal-dummy-e2e","Accept":"application/json"}
    if token:headers["Authorization"]="Bearer "+token
    if body is not None:headers["Content-Type"]="application/json"
    try:
        conn.request(method,path,body=canonical(body) if body is not None else None,headers=headers)
        res=conn.getresponse(); code=res.status
        raw=res.read(8*1024**2+1)
        need(len(raw)<=8*1024**2,"HTTP_RESPONSE_TOO_LARGE")
        return code,safe_json(raw) if raw else {}
    finally:conn.close()

def api(method,path,token=None,body=None):
    return http_json("127.0.0.1",DUMMY_PORT,method,path,token,body)

def git_get(repo,path,token):
    code,row=http_json("api.github.com",443,"GET","/repos/"+repo+path,token,tls=True)
    need(code==200,"GITHUB_READBACK_HTTP_"+str(code))
    return row

def head(d,token):
    r=git_get(d["repository"],"/git/ref/heads/"+quote(d["branch"],safe="/"),token)
    need(r["ref"]=="refs/heads/"+d["branch"] and r["object"]["type"]=="commit"
         and gitsha(r["object"]["sha"]),"GIT_REF_MISMATCH")
    return r["object"]["sha"]

def commit(repo,oid,token):
    r=git_get(repo,"/git/commits/"+oid,token)
    need(r["sha"]==oid and gitsha(r["tree"]["sha"]),"GIT_COMMIT_MISMATCH")
    return r

def tree(repo,oid,token):
    r=git_get(repo,"/git/trees/"+oid+"?recursive=1",token)
    need(r["sha"]==oid and r["truncated"] is False,"TREE_INCOMPLETE")
    rows=r["tree"]; leaves={x["path"]:(x["mode"],x["type"],x["sha"]) for x in rows if x["type"]!="tree"}
    need(len(leaves)==sum(x["type"]!="tree" for x in rows),"DUPLICATE_TREE_ENTRY")
    return leaves

def blob(repo,oid,token):
    r=git_get(repo,"/git/blobs/"+oid,token)
    need(r["sha"]==oid and r["encoding"]=="base64","GIT_BLOB_MISMATCH")
    data=base64.b64decode("".join(r["content"].split()),validate=True)
    need(hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()==oid,"GIT_BLOB_BYTES_MISMATCH")
    return data

def source_bytes(a,token):
    src=a["source"]; repo=src["repository"]; c=commit(repo,src["commit"],token)
    leaf=tree(repo,c["tree"]["sha"],token)[src["path"]]
    need(leaf==("100644","blob",src["git_blob_sha"]),"PINNED_SOURCE_MISMATCH")
    raw=blob(repo,leaf[2],token)
    need(sha(raw)==a["root"]["source_sha256"],"PINNED_SOURCE_HASH_MISMATCH")
    return raw

def verify_destinations(a,token):
    d=a["root"]["destination"]; ad=a["artifact_destination"]
    for item in (d,ad):
        row=git_get(item["repository"],"",token)
        need(str(row["id"])==item["repository_id"] and row["private"] is True
             and row["full_name"].lower()==item["repository"].lower(),"PRIVATE_DUMMY_REPOSITORY_REQUIRED")
    release=git_get(ad["repository"],"/releases/"+ad["release_id"],token)
    need(str(release["id"])==ad["release_id"] and release["draft"] is False
         and release["tag_name"].startswith("dummy-"),"DEDICATED_DUMMY_RELEASE_REQUIRED")
    need(head(d,token)==d["expected_branch_head"],"BASE_HEAD_CHANGED")
    c=commit(d["repository"],d["expected_branch_head"],token)
    need(c["tree"]["sha"]==d["baseline_tree"],"BASE_TREE_CHANGED")
    base=tree(d["repository"],d["baseline_tree"],token)
    need(not any(k in base for k in (d["proof_path"],d["flag_path"],".spinal/UNCONDITIONAL.json")),
         "DUMMY_DELIVERY_PATH_ALREADY_PRESENT")
    return base

def submit(a,route,feed,token):
    # Exactly one POST. Ambiguous failure must be reconciled with same request ID.
    code,body=api("POST",route,token,wrap(a,feed))
    need(code in (200,202),"LIVE_SUBMIT_HTTP_"+str(code))
    return check_status(a,feed,body)

def poll(a,feed,body,target,token,deadline):
    sequence=body["sequence"]
    while body["status"]!=target:
        need(time.monotonic()<deadline,"OBSERVATION_WINDOW_EXPIRED")
        time.sleep(5)
        code,body=api("GET","/api/v1/status/"+feed["request_id"],token)
        need(code==200,"LIVE_STATUS_HTTP_"+str(code))
        check_status(a,feed,body)
        need(body["sequence"]>=sequence,"STATUS_SEQUENCE_REGRESSION")
        sequence=body["sequence"]
    return body

def observe_branch_without_api(a,token,deadline):
    """No API STATUS or mutation after FEED until flag exists on assigned branch."""
    d=a["root"]["destination"]; repo=d["repository"]
    while time.monotonic()<deadline:
        current=head(d,token)
        if current!=d["expected_branch_head"]:
            c=commit(repo,current,token)
            leaves=tree(repo,c["tree"]["sha"],token)
            need(".spinal/UNCONDITIONAL.json" not in leaves,"PRODUCTION_FLAG_ON_DUMMY_BRANCH")
            if d["flag_path"] in leaves:return current
        time.sleep(10)
    raise Blocked("AUTONOMOUS_BRANCH_DELIVERY_NOT_OBSERVED")

def verify_branch(a,feed,c,base,token,observed):
    d=a["root"]["destination"]; repo=d["repository"]; s=c["snap"]
    need(observed==c["flag_commit"]==head(d,token),"FINAL_BRANCH_HEAD_MISMATCH")
    sc=commit(repo,c["source_commit"],token);fc=commit(repo,c["flag_commit"],token)
    need([x["sha"] for x in sc["parents"]]==[d["expected_branch_head"]]
         and sc["tree"]["sha"]==c["source_tree"]
         and [x["sha"] for x in fc["parents"]]==[c["source_commit"]]
         and fc["tree"]["sha"]==c["flag_tree"],"SOURCE_FLAG_PARENT_MISMATCH")
    st=tree(repo,c["source_tree"],token);ft=tree(repo,c["flag_tree"],token)
    path=d["proof_path"];flag=d["flag_path"]
    need(st[path][:2]==("100644","blob") and ft[flag][:2]==("100644","blob")
         and {k:v for k,v in st.items() if k!=path}==base
         and {k:v for k,v in ft.items() if k!=flag}==st
         and ".spinal/UNCONDITIONAL.json" not in ft,"UNAUTHORIZED_BRANCH_CHANGE")
    need(sha(blob(repo,st[path][2],token))==c["final_source_sha256"],"FINAL_SOURCE_BYTES_MISMATCH")
    raw=blob(repo,ft[flag][2],token)
    need(sha(raw)==c["flag_sha256"],"FLAG_BYTES_MISMATCH")
    flagobj=safe_json(raw)
    match(flagobj,{"schema":"spinal-dummy-live-closure-flag-v1","execution_tag":TAG,
      "simulation":False,"proof_evidence":False,"production_registry_admission":False,
      "assignment_sha256":digest(a),"closure_id":s["closure_id"],
      "trigger_request_id":feed["request_id"],"trigger_request_sha256":s["trigger_request_sha256"],
      "conditional_type":a["root"]["expected_type_display"],
      "repository":repo,"branch":d["branch"],"source_commit":c["source_commit"],
      "source_tree":c["source_tree"],"final_source_sha256":c["final_source_sha256"],
      "final_receipt_sha256":c["final_receipt_sha256"],"docker_save_sha256":c["docker_save_sha256"],
      "test_ledger_receipt_sha256":c["test_ledger_receipt_sha256"]},"FLAG_SCOPE_MISMATCH")
    need(head(d,token)==c["flag_commit"],"BRANCH_ADVANCED_DURING_READBACK")

def read_asset(ad,row,token,retain=False):
    repo=ad["repository"]; aid=str(row["asset_id"])
    # Independently verify asset belongs to the approved release via its actual
    # release list, not just a caller-provided reference.
    found=[]
    for page in range(1,101):
        rows=git_get(repo,"/releases/"+ad["release_id"]+"/assets?per_page=100&page="+str(page),token)
        need(isinstance(rows,list),"INVALID_RELEASE_ASSETS")
        found.extend(x for x in rows if str(x.get("id"))==aid)
        if len(rows)<100:break
    else:raise Blocked("RELEASE_ASSET_LIST_LIMIT")
    need(len(found)==1 and found[0]["name"]==row["name"] and found[0]["size"]==row["bytes"]
         and found[0]["state"]=="uploaded","RELEASE_ASSET_SCOPE_MISMATCH")
    conn=http.client.HTTPSConnection("api.github.com",443,timeout=30)
    try:
        conn.request("GET","/repos/"+repo+"/releases/assets/"+aid,
                     headers={"User-Agent":"spinal-dummy-e2e","Authorization":"Bearer "+token,
                              "Accept":"application/octet-stream"})
        res=conn.getresponse()
        if res.status in (301,302,303,307,308):
            url=urlsplit(res.getheader("Location") or "")
            need(url.scheme=="https" and (url.hostname or "").endswith(".githubusercontent.com")
                 and url.port in (None,443) and not url.username and not url.password,
                 "ASSET_REDIRECT_FORBIDDEN")
            conn.close();conn=http.client.HTTPSConnection(url.hostname,443,timeout=30)
            conn.request("GET",url.path+("?" + url.query if url.query else ""),
                         headers={"User-Agent":"spinal-dummy-e2e"})
            res=conn.getresponse()
        need(res.status==200,"ASSET_READBACK_HTTP_"+str(res.status))
        n=0; hasher=hashlib.sha256(); chunks=[]
        while True:
            data=res.read(1024*1024)
            if not data:break
            n+=len(data);need(n<=row["bytes"],"ASSET_READBACK_TOO_LARGE")
            hasher.update(data)
            if retain:
                need(n<=4*1024**2,"RECEIPT_TOO_LARGE")
                chunks.append(data)
        need((hasher.hexdigest(),n)==(row["sha256"],row["bytes"]),"ASSET_BYTE_READBACK_MISMATCH")
        return b"".join(chunks) if retain else None
    finally:conn.close()

def verify_assets(a,feed,c,token):
    ad=a["artifact_destination"]; assets=c["assets"]
    for k in ("bundle.tar.gz","docker.tar"):read_asset(ad,assets[k],token)
    receipt=safe_json(read_asset(ad,assets["receipt.json"],token,True))
    auth=read_asset(ad,assets["receipt.hmac"],token,True)
    need(re.fullmatch(rb"[a-f0-9]{64}\n?",auth),"RECEIPT_AUTH_FORMAT")
    # HMAC authenticity is the host authority's responsibility; observer has
    # no signing key. Independent readback confirms exact published bytes.
    match(receipt,{"schema":"spinal-dummy-live-final-receipt-v1","execution_tag":TAG,
        "proof_evidence":False,"production_registry_admission":False,
        "assignment_sha256":digest(a),"closure_id":c["snap"]["closure_id"],
        "trigger_request_sha256":c["snap"]["trigger_request_sha256"],
        "conditional_type":a["root"]["expected_type_display"],
        "source_commit":c["source_commit"],"source_tree":c["source_tree"],
        "final_source_sha256":c["final_source_sha256"],
        "bundle_sha256":assets["bundle.tar.gz"]["sha256"],
        "bundle_bytes":assets["bundle.tar.gz"]["bytes"],
        "compiler":c["compiler"]},"PUBLISHED_RECEIPT_SCOPE_MISMATCH")

def probe():
    result={}
    for label,port in (("dummy",DUMMY_PORT),("production_v6",19439)):
        try:
            code,_=http_json("127.0.0.1",port,"GET","/api/v1/status/DUMMY-E2E-PROBE")
            result[label]={"http_status":code,"auth_gate_observed":code==401}
        except (OSError,http.client.HTTPException,ValueError,Blocked) as exc:
            result[label]={"status":"UNAVAILABLE","error_class":type(exc).__name__}
    return {"status":"PROBE_ONLY" if result["dummy"].get("auth_gate_observed") else "BLOCKED",
            "probe":result,"authenticated":False,"e2e_verified":False}

def run(event,api_token,git_token):
    a=validate_plan(event["assignment"]); eid=event["event_id"]
    need(re.fullmatch(r"[A-Za-z0-9_-]{43,128}",api_token) and bool(git_token),
         "DEDICATED_DUMMY_CREDENTIALS_REQUIRED")
    # Both credentials must be separately provisioned; the server independently
    # verifies the immutable approved full assignment digest.
    need(api_token!=git_token,"SEPARATE_CREDENTIALS_REQUIRED")
    base=verify_destinations(a,git_token);raw=source_bytes(a,git_token)
    deadline=time.monotonic()+event["observation_window_seconds"]
    reset=make_reset(a,eid)
    active=active_scope(a,poll(a,reset,submit(a,"/api/v1/reset_target",reset,api_token),
                               "RESET_COMPLETE",api_token,deadline))
    feed=make_feed(a,active,eid,raw)
    initial=submit(a,"/api/v1/feed",feed,api_token)
    # No further POST, RESET, FINALIZE, GitHub write or API STATUS here.
    observed=observe_branch_without_api(a,git_token,deadline)
    code,body=api("GET","/api/v1/status/"+feed["request_id"],api_token)
    need(code==200,"POST_DELIVERY_STATUS_UNAVAILABLE");check_status(a,feed,body)
    need(body["sequence"]>=initial["sequence"],"STATUS_SEQUENCE_REGRESSION")
    body=poll(a,feed,body,"DUMMY-ROOT-CLOSED",api_token,deadline)
    while body.get("release_state")!="RELEASED":
        need(time.monotonic()<deadline,"RELEASE_NOT_OBSERVED")
        time.sleep(5)
        code,next_body=api("GET","/api/v1/status/"+feed["request_id"],api_token)
        need(code==200,"RELEASE_STATUS_UNAVAILABLE");check_status(a,feed,next_body)
        need(next_body["sequence"]>=body["sequence"] and
             next_body["status"]=="DUMMY-ROOT-CLOSED","TERMINAL_STATUS_REGRESSION")
        body=next_body
    c=terminal(a,feed,body)
    verify_branch(a,feed,c,base,git_token,observed)
    verify_assets(a,feed,c,git_token)
    need(head(a["root"]["destination"],git_token)==c["flag_commit"],"BRANCH_ADVANCED_AFTER_ASSET_READBACK")
    return {"status":"DUMMY_E2E_PASS","e2e_verified":True,"simulation":False,
      "assignment_sha256":digest(a),"request_id":feed["request_id"],
      "closure_id":c["snap"]["closure_id"],"source_commit":c["source_commit"],
      "flag_commit":c["flag_commit"],"docker_save_sha256":c["docker_save_sha256"],
      "final_receipt_sha256":c["final_receipt_sha256"],"release_state":"RELEASED",
      "autonomous_delivery_before_status_poll":True,"github_write_by_harness":False,
      "classification":"AUTHENTICATED_HOST_OBSERVATION_AND_INDEPENDENT_BYTE_READBACK_NOT_INDEPENDENT_KERNEL_AUDIT"}

def main():
    output=Path(sys.argv[2]); event_id="UNKNOWN"
    result={"schema":"spinal-dummy-e2e-observation-v1","execution_tag":TAG,
            "simulation":False,"proof_evidence":False,"production_registry_admission":False,
            "ci_compiler_execution":False,"ci_docker_execution":False,"e2e_verified":False}
    try:
        need(socket.gethostname().split(".")[0]==HOST and os.getuid()!=0,"AUTHORIZED_RELAY_REQUIRED")
        path=Path(sys.argv[1]);need(path.stat().st_size<=128*1024,"EVENT_TOO_LARGE")
        e=safe_json(path.read_bytes());event_id=e["event_id"]
        need(e["schema"]=="spinal-dummy-e2e-event-v1" and event_id==path.stem and ID.fullmatch(event_id),
             "EVENT_ID_MISMATCH")
        if e["mode"]=="PROBE":
            fields(e,("schema","event_id","mode"),"PROBE_FIELDS")
            result.update(probe())
        else:
            fields(e,("schema","event_id","mode","assignment","observation_window_seconds"),"EVENT_FIELDS")
            need(e["mode"]=="RUN" and type(e["observation_window_seconds"]) is int
                 and 30<=e["observation_window_seconds"]<=720,"RUN_EVENT_INVALID")
            result.update(run(e,os.environ.get("SPINAL_DUMMY_E2E_TOKEN",""),
                              os.environ.get("SPINAL_DUMMY_E2E_GIT_READ_TOKEN","")))
    except Exception as exc:
        msg=str(exc)
        result.update(status="BLOCKED",reason=msg if isinstance(exc,Blocked) and
                      re.fullmatch(r"[A-Z0-9_]{3,128}",msg) else type(exc).__name__,
                      e2e_verified=False)
    result["event_id"]=event_id
    output.write_bytes(canonical(result)+b"\n")
    print(json.dumps(result,sort_keys=True),flush=True)
    return 0 if result["status"] in ("PROBE_ONLY","DUMMY_E2E_PASS") else 1

if __name__=="__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Netcup-only eight-lane transport checks; no Lean or Docker."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import secrets
import urllib.request
import urllib.error

if os.geteuid()!=0 or os.uname().nodename.split(".")[0]!="v2202607376101477840":
    raise SystemExit("AUTHORIZED_NETCUP_ADMIN_REQUIRED")
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        return None
base="http://127.0.0.1:19435"
keys=json.loads(Path("/etc/spinal-native-api/lane-keys.json").read_text())
lanes=tuple(f"Leaner_{i:02d}" for i in range(1,9))
assert set(keys)==set(lanes) and len(set(keys.values()))==8
nonce=secrets.token_hex(16)
code="theorem transport_example (p : Prop) : p -> p := fun h => h"
def packet(lane,rid):
    return {"schema":"spinal-native-feed-v2","operation":"SMOKE","worker_id":lane,
            "request_id":rid,"challenge":nonce,"code":code,
            "code_sha256":hashlib.sha256(code.encode()).hexdigest()}
def call(path,lane=None,obj=None):
    headers={"Accept":"application/json"}
    if lane is not None:
        headers["Authorization"]="Bearer "+keys[lane]
    data=None
    if obj is not None:
        headers["Content-Type"]="application/json"
        data=json.dumps(obj).encode()
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    try:
        with opener.open(urllib.request.Request(base+path,data=data,headers=headers),timeout=15) as r:
            return r.status,json.loads(r.read(65536))
    except urllib.error.HTTPError as e:
        return e.code,json.loads(e.read(65536))
def check(ok,reason):
    if not ok:
        raise RuntimeError("SMOKE_FAILED="+reason)
def test_lane(lane):
    rid="SMOKE-"+nonce+"-"+lane[-2:]
    obj=packet(lane,rid)
    status,a=call("/api/v1/feed",lane,obj)
    check(status==200 and a["worker_id"]==lane and a["status"]=="SMOKE_COMPLETE","FEED_"+lane)
    status,b=call("/api/v1/status/"+rid,lane)
    check(status==200 and a==b and b["challenge"]==nonce,"STATUS_"+lane)
    check(b["code_sha256"]==obj["code_sha256"] and b["compiler_launched"] is False
          and b["proof_evidence"] is False and b["admission_enabled"] is False,"SCOPE_"+lane)
    check(len(b["last_output_lines"])==15 and b["earlier_lines_omitted"]==5
          and b["last_output_lines"][0].startswith("SMOKE 06/20"),"TAIL_"+lane)
    check(call("/api/v1/feed",lane,obj)[1]==a,"IDEMPOTENT_"+lane)
    other=lanes[(lanes.index(lane)+1)%8]
    check(call("/api/v1/status/"+rid,other)[0]==404,"CROSS_LANE_READ_"+lane)
    check(call("/api/v1/feed",other,obj)[0]==403,"CROSS_LANE_FEED_"+lane)
    check(call("/api/v1/feed",lane,dict(obj,code_sha256="0"*64))[0]==400,"HASH_"+lane)
    check(call("/api/v1/feed",lane,dict(obj,operation="COMPILE"))[0]==503,"NO_COMPILER_"+lane)
    return {"worker_id":lane,"request_id":rid,"transport_smoke":"PASS","tail_lines":15}
check(call("/api/v1/status")[0]==401,"AUTH_REQUIRED")
with ThreadPoolExecutor(max_workers=8) as pool:
    results=list(pool.map(test_lane,lanes))
# Same client request ID in different lanes is separately scoped.
shared="SHARED-"+nonce
for lane in (lanes[0],lanes[1]):
    status,r=call("/api/v1/feed",lane,packet(lane,shared))
    check(status==200 and r["worker_id"]==lane,"NAMESPACE")
for lane in (lanes[0],lanes[1]):
    status,r=call("/api/v1/status/"+shared,lane)
    check(status==200 and r["worker_id"]==lane,"NAMESPACE_READ")
print(json.dumps({"eight_lane_smoke":"PASS","lanes":results,
                  "cross_lane_access":"REJECTED","compiler_launched":False,
                  "scope":"LOOPBACK_ONLY","proof_evidence":False},indent=2))

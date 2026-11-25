#!/usr/bin/env python3
"""CI observes root-owned non-secret receipts only; no Docker or Lean calls."""
import hashlib,json,os,pathlib,re,stat,sys
p=pathlib.Path(sys.argv[1])
event=json.loads(p.read_bytes())
assert set(event)=={"schema","request_id","revision","mode"} and event["schema"]=="spinal-mathlib-perf-observe-v1" and event["mode"] in ("STATIC_CHECK","STATUS")
assert event["request_id"]==p.stem and re.fullmatch(r"[0-9a-f]{40}",event["revision"])
rev=event["revision"]
assert os.getuid()!=0 and os.uname().nodename.split(".")[0]=="v2202607376101477840"
if event["mode"]=="STATIC_CHECK":
    print(json.dumps({"status":"MATHLIB_PERF_SOURCE_STATIC_PASS","revision":rev,"proof_evidence":False,"compiler_admission":False}))
    sys.exit(0)
root=pathlib.Path("/var/lib/spinal/mathlib-perf/observations")/rev
def read(n):
    for d in (root,root.parent,root.parent.parent):
        s=d.lstat(); assert stat.S_ISDIR(s.st_mode) and s.st_uid==0 and not s.st_mode&0o022
    q=root/n;s=q.lstat();assert stat.S_ISREG(s.st_mode) and s.st_uid==0 and not s.st_mode&0o022 and s.st_size<=2*1024*1024
    return q.read_bytes()
try:
    s=json.loads(read("status.json"))
    assert s["revision"]==rev and s["proof_evidence"] is False and s["compiler_admission"] is False
    print(json.dumps(s,sort_keys=True))
    if s["stage"] in ("STARTUP_BENCHMARK_PASS","STARTUP_BENCHMARK_PARTIAL"):
        raw=read("results.json");assert hashlib.sha256(raw).hexdigest()==s["results_sha256"]
        r=json.loads(raw);assert r["revision"]==rev and r["proof_evidence"] is False and r["compiler_admission"] is False
        print(json.dumps(r,sort_keys=True))
    if s["stage"]=="BLOCKED":sys.exit(1)
except (OSError,ValueError,AssertionError,KeyError):
    print("MATHLIB_PERF_OBSERVATION_UNAVAILABLE_OR_UNVERIFIED")
    sys.exit(1)

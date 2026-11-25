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
root=pathlib.Path("/var/lib/spinal-mathlib-observations")/rev
# Historical installed v1 is never rewritten or inferred to have v2 receipts.
if rev=="0f32b64bd226b0d86aa99b72c4bf867c606960d5":
    root=pathlib.Path("/var/lib/spinal/mathlib-perf/observations")/rev
def read(n):
    for d in (root,root.parent):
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
except OSError as e:
    # Report only the fixed public observation path, never private logs.
    print(json.dumps({"status":"MATHLIB_PERF_OBSERVATION_BLOCKED",
                      "revision":rev,"errno":e.errno,
                      "reason":"PERMISSION_DENIED" if isinstance(e,PermissionError) else
                               "RECEIPT_OR_DIRECTORY_MISSING" if isinstance(e,FileNotFoundError) else
                               "OBSERVATION_IO_ERROR",
                      "proof_evidence":False,"compiler_admission":False},sort_keys=True))
    # Identify the first inaccessible path without opening any private file.
    for q in (root.parent.parent,root.parent,root,root/"status.json"):
        try:
            st=q.lstat()
            print(json.dumps({"path":str(q),"uid":st.st_uid,
                              "mode":oct(stat.S_IMODE(st.st_mode)),
                              "traversable_or_readable":os.access(q,os.X_OK if stat.S_ISDIR(st.st_mode) else os.R_OK)},sort_keys=True))
        except OSError as x:
            print(json.dumps({"path":str(q),"errno":x.errno},sort_keys=True))
            break
    sys.exit(1)
except (ValueError,AssertionError,KeyError):
    print("MATHLIB_PERF_OBSERVATION_EVIDENCE_MISMATCH")
    sys.exit(1)

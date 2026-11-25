"""Fixed approved QFB input: actual offline Docker compilation and exact type audit.
Only the independent Netcup service invokes this module, never a CI job.
"""
from common import *
import time

AUDIT=r'''import QFB_DUMMY
import Lean

open Lean Elab Command

run_cmd
  let env ← getEnv
  match env.find? `QuasiFeffermanB.QUASI_FEFFERMAN_B_DUMMY with
  | some (.thmInfo info) =>
    unless info.levelParams.isEmpty do
      throwError "DUMMY_UNEXPECTED_LEVEL_PARAMETERS"
    match info.type with
    | .forallE _ (.const dom []) (.const cod []) .default =>
      unless dom == `QuasiFeffermanB.QuasiFeffermanBStatement &&
             cod == `QuasiFeffermanB.QuasiFeffermanBStatement do
        throwError "DUMMY_TYPE_CONSTANT_MISMATCH"
      logInfo "SPINAL_DUMMY_EXACT_TYPE_MATCH"
    | _ => throwError "DUMMY_TYPE_SHAPE_MISMATCH"
  | _ => throwError "DUMMY_THEOREM_NOT_FOUND"

#print axioms QuasiFeffermanB.QUASI_FEFFERMAN_B_DUMMY
'''
RUNNER=r'''#!/bin/sh
set -eu
IFS= read -r LEAN_PATH < /opt/spinal-mathlib-env/LEAN_PATH
IFS= read -r LEAN_SRC_PATH < /opt/spinal-mathlib-env/LEAN_SRC_PATH
IFS= read -r LD_LIBRARY_PATH < /opt/spinal-mathlib-env/LD_LIBRARY_PATH
IFS= read -r LEAN_SYSROOT < /opt/spinal-mathlib-env/LEAN_SYSROOT
IFS= read -r PATH < /opt/spinal-mathlib-env/PATH
LEAN_PATH="/out:$LEAN_PATH"
export LEAN_PATH LEAN_SRC_PATH LD_LIBRARY_PATH PATH
if [ -n "$LEAN_SYSROOT" ]; then export LEAN_SYSROOT; else unset LEAN_SYSROOT; fi
exec /opt/lean/bin/lean "$@"
'''
def exact_input(a,raw):
    root=a["root"];d=root["destination"]
    need(root["designated_declaration"]==QFB_NAME and root["target_proposition"]==QFB_PROP and
         root["explicit_premise"]==QFB_PROP and root["expected_type_display"]==QFB_PROP+" → "+QFB_PROP
         and a["source"]=={"repository":SOURCE_REPO,"commit":SOURCE_COMMIT,"path":SOURCE_PATH,
                            "git_blob_sha":SOURCE_BLOB}
         and d["repository"]==SOURCE_REPO and d["repository_id"]=="1471642416"
         and d["branch"]==DEST_BRANCH and d["expected_branch_head"]==SOURCE_COMMIT
         and d["baseline_tree"]==DEST_TREE and d["proof_path"]=="dummy/delivery/QFB_DUMMY.lean"
         and a["module"]=="QFB_DUMMY" and not a["baseline_inventory"]
         and sha(raw)==root["source_sha256"],"FIXED_QFB_ASSIGNMENT_REQUIRED")
    need(hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()==SOURCE_BLOB,
         "QFB_SOURCE_BLOB_MISMATCH")
def inspect_lane(cid,folder):
    rows=json.loads(dk("container","inspect",cid).stdout);need(len(rows)==1,"CONTAINER_INSPECT")
    x=rows[0];hc=x["HostConfig"];cfg=x["Config"];mounts=x["Mounts"]
    binds=[m for m in mounts if m["Type"]=="bind"]
    need(x["Id"]==cid and x["Image"]==IMAGE and cfg["User"]=="10000:10000"
         and cfg["Labels"]["org.spinal.dummy-run"]==folder.name and
         x["State"]["Running"] is True and hc["ReadonlyRootfs"] is True and hc["NetworkMode"]=="none"
         and hc["Privileged"] is False and "ALL" in (hc["CapDrop"] or [])
         and any(s.startswith("no-new-privileges") for s in (hc["SecurityOpt"] or []))
         and hc["Memory"]>0 and hc["PidsLimit"]>0 and hc["NanoCpus"]>0
         and len(binds)==1 and binds[0]["Source"]==str(folder/"input")
         and binds[0]["Destination"]=="/input" and binds[0]["RW"] is False
         and all(m["Type"] in ("bind","tmpfs") for m in mounts),"DUMMY_CONTAINER_ISOLATION_MISMATCH")
def exec_log(cid,args,folder,filename,timeout=240):
    start=time.monotonic()
    p=dk("exec",cid,*args,timeout=timeout,check=False)
    save_once(folder/filename,p.stdout+b"\n"+p.stderr)
    need(p.returncode==0,"DUMMY_COMPILER_OR_AUDIT_FAILED")
    return p.stdout+b"\n"+p.stderr,int((time.monotonic()-start)*1000)
def parse_axioms(raw):
    s=raw.decode("utf-8","strict")
    need(s.count("SPINAL_DUMMY_EXACT_TYPE_MATCH")==1,"EXACT_TYPE_AUDIT_MARKER_MISSING")
    pattern=re.escape("'"+QFB_NAME+"'")
    empty=re.findall(pattern+r" does not depend on any axioms",s)
    used=re.findall(pattern+r" depends on axioms:\s*\[([^\]]*)\]",s)
    need(len(empty)+len(used)==1,"AXIOM_AUDIT_AMBIGUOUS")
    axioms=[] if empty else [x.strip() for x in used[0].split(",") if x.strip()]
    need(len(set(axioms))==len(axioms) and set(axioms)<=set(AXIOMS),"DUMMY_UNAPPROVED_AXIOM")
    return sorted(axioms)
def compile_once(a,raw,folder,save_container):
    root_host();exact_input(a,raw);need(a["foundation"]==foundation_fields(),"APPROVED_FOUNDATION_CHANGED")
    idle_gate()
    inputdir=mkdir(folder/"input",0o755);os.chmod(inputdir,0o755)
    for name,data in (("QFB_DUMMY.lean",raw),("Audit.lean",AUDIT.encode()),("run.sh",RUNNER.encode())):
        path=inputdir/name;save_once(path,data);os.chmod(path,0o444)
    mem={}
    for line in Path("/proc/meminfo").read_text().splitlines():
        k,_,v=line.partition(":")
        if k in ("MemTotal","MemAvailable"):mem[k]=int(v.split()[0])*1024
    memory=min(8*1024**3,mem["MemAvailable"]-2*1024**3,mem["MemTotal"]//2)
    cpus=min(4,len(os.sched_getaffinity(0)))
    need(memory>=3*1024**3 and cpus>=1,"DUMMY_RESOURCE_BUDGET_BLOCKED")
    name="spinal-dummy-qfb-"+folder.name[:20]
    p=dk("create","--name",name,"--pull","never","--network","none","--read-only",
       "--user","10000:10000","--cap-drop","ALL","--security-opt","no-new-privileges",
       "--memory",str(memory),"--memory-swap",str(memory),"--cpus",str(cpus),"--pids-limit","256",
       "--tmpfs","/tmp:rw,nosuid,nodev,size=256m",
       "--tmpfs","/out:rw,nosuid,nodev,size=512m,uid=10000,gid=10000,mode=0700",
       "--mount","type=bind,src="+str(inputdir)+",dst=/input,readonly","--workdir","/input",
       "--label","org.spinal.dummy-run="+folder.name,"--entrypoint","/usr/bin/sleep",IMAGE,"infinity")
    cid=p.stdout.decode().strip();need(hex64(cid),"CONTAINER_ID_INVALID")
    save_container(cid)
    dk("start",cid);inspect_lane(cid,folder)
    compiler,_=exec_log(cid,["/usr/bin/sha256sum","/opt/lean/bin/lean"],folder,"compiler-sha.log")
    need(compiler.decode().split()[0]==COMPILER_SHA,"COMPILER_BYTES_CHANGED")
    version,_=exec_log(cid,["/opt/lean/bin/lean","--version"],folder,"compiler-version.log")
    need(b"version 4.33.0" in version,"COMPILER_VERSION_MISMATCH")
    cache,_=exec_log(cid,["/usr/bin/sha256sum","/opt/spinal-mathlib-env/cache-inventory.json"],folder,"cache-sha.log")
    need(cache.decode().split()[0]==cache_record()["cache_inventory_sha256"],"CACHE_INVENTORY_BYTES_CHANGED")
    _,build_ms=exec_log(cid,["/bin/sh","/input/run.sh","-o","/out/QFB_DUMMY.olean",
            "-i","/out/QFB_DUMMY.ilean","QFB_DUMMY.lean"],folder,"build.log")
    for f in ("QFB_DUMMY.olean","QFB_DUMMY.ilean"):
        data=container_file(cid,"/out/"+f);need(bool(data),"EMPTY_COMPILER_OUTPUT");save_once(folder/f,data)
    audit,audit_ms=exec_log(cid,["/bin/sh","/input/run.sh","Audit.lean"],folder,"audit.log")
    axioms=parse_axioms(audit)
    for f in ("QFB_DUMMY.olean","QFB_DUMMY.ilean"):
        need(sha(container_file(cid,"/out/"+f))==hash_file(folder/f)[0],"BINARY_CHANGED_AFTER_AUDIT")
    need(sha(container_file(cid,"/input/QFB_DUMMY.lean"))==sha(raw),"SOURCE_CHANGED_AFTER_AUDIT")
    inspect_lane(cid,folder)
    return {"container_id":cid,"host":HOST,"execution_host":"NETCUP_ONLY","actual_docker_compile":True,
            "conditional_kernel_audit_verified":True,"exact_conditional_type_sha256":digest(TYPE_RECORD),
            "designated_declaration":QFB_NAME,**{k:a["foundation"][k] for k in
               ("toolchain","mathlib_revision","foundation_sha256","environment_lock_sha256",
                "library_lock_sha256","compiler_build_sha256","axiom_policy_sha256","image_id")},
            "axioms":axioms,"build_ms":build_ms,"audit_ms":audit_ms,
            "build_log_sha256":hash_file(folder/"build.log")[0],"audit_log_sha256":hash_file(folder/"audit.log")[0],
            "source_sha256":sha(raw),"olean_sha256":hash_file(folder/"QFB_DUMMY.olean")[0],
            "ilean_sha256":hash_file(folder/"QFB_DUMMY.ilean")[0]}
def stop_lane(cid,folder,remove=False):
    if cid is None:return
    rows=json.loads(dk("container","inspect",cid).stdout)
    need(len(rows)==1 and rows[0]["Id"]==cid and
         rows[0]["Config"]["Labels"].get("org.spinal.dummy-run")==folder.name,"RELEASE_SCOPE_MISMATCH")
    if rows[0]["State"]["Running"]:dk("stop","--time","5",cid,timeout=30)
    rows=json.loads(dk("container","inspect",cid).stdout)
    need(not rows[0]["State"]["Running"],"DUMMY_STOP_UNVERIFIED")
    if remove:
        dk("rm",cid)
        # Successful daemon response is required; a failed inspect alone
        # cannot distinguish a removed container from an unavailable engine.
        rows=dk("ps","-aq","--no-trunc","--filter","id="+cid).stdout.decode().splitlines()
        need(not rows,"DUMMY_RELEASE_UNVERIFIED")

#!/usr/bin/env python3
"""Operator-approved Netcup host build and startup benchmark; never a CI compiler."""
import fcntl,hashlib,json,math,os,pathlib,re,shutil,socket,stat,statistics,subprocess,sys,time,uuid
from datetime import datetime,timezone

Path=pathlib.Path
HOST="v2202607376101477840"
ROOT=Path("/var/lib/spinal/mathlib-perf")
RELEASES=Path("/opt/spinal/mathlib-perf/releases")
MANAGER=Path("/run/spinal/native-manager-v5.sock")
HASH=re.compile(r"[0-9a-f]{64}\Z")
IMAGE=re.compile(r"sha256:[0-9a-f]{64}\Z")
DOCKER=["/usr/bin/docker","--host","unix:///run/docker.sock"]
ENV={"PATH":"/usr/sbin:/usr/bin:/sbin:/bin","LC_ALL":"C",
     "HOME":str(ROOT/"private"),"DOCKER_CONFIG":"/var/lib/spinal/docker-adapter/docker-config"}
REV=None
OBS=None
PRIVATE=None
LOG=None
STAGE="INITIALIZING"

def need(ok,msg):
    if not ok: raise RuntimeError(msg)

def now():
    return datetime.now(timezone.utc).isoformat()

def canon(x):
    return (json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def secure_dir(p):
    s=p.lstat()
    need(stat.S_ISDIR(s.st_mode) and s.st_uid==0 and not s.st_mode&0o022,"UNSAFE_DIRECTORY")

def read(p,limit=4*1024*1024):
    s=p.lstat()
    need(stat.S_ISREG(s.st_mode) and s.st_uid==0 and not s.st_mode&0o022 and s.st_size<=limit,"UNSAFE_FILE")
    return p.read_bytes()

def atomic(p,obj,mode=0o644):
    tmp=p.parent/("."+p.name+"-"+uuid.uuid4().hex)
    with os.fdopen(os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),"wb") as f:
        os.fchmod(f.fileno(),mode)
        f.write(canon(obj)); f.flush(); os.fsync(f.fileno())
    os.replace(tmp,p)
    fd=os.open(p.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try: os.fsync(fd)
    finally: os.close(fd)

def status(stage,**data):
    global STAGE
    STAGE=stage
    atomic(OBS/"status.json",{"schema":"spinal-mathlib-perf-status-v1","revision":REV,
           "stage":stage,"observed_at_utc":now(),"proof_evidence":False,
           "compiler_admission":False,**data})

def dk(*args,timeout=90,check=True):
    p=subprocess.run(DOCKER+list(args),env=ENV,stdin=subprocess.DEVNULL,
                     stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=timeout)
    if LOG is not None:
        with LOG.open("ab") as f:
            f.write(p.stdout); f.write(b"\n")
    if check: need(p.returncode==0,"FIXED_DOCKER_OPERATION_FAILED")
    return p

def inspect(id):
    x=json.loads(dk("image","inspect",id).stdout)
    need(isinstance(x,list) and len(x)==1,"IMAGE_INSPECT_MISMATCH")
    return x[0]

def cleanup(name,marker):
    p=dk("container","inspect",name,check=False)
    if p.returncode!=0: return
    x=json.loads(p.stdout)
    need(len(x)==1 and x[0]["Name"]=="/"+name and
         x[0]["Config"]["Labels"].get("org.spinal.mathlib-perf-run")==marker and
         re.fullmatch(r"[0-9a-f]{64}",x[0]["Id"]),"CONTAINER_CLEANUP_SCOPE")
    dk("rm","-f",x[0]["Id"],timeout=45)

def limits():
    cpus=min(4,len(os.sched_getaffinity(0)))
    values={}
    for line in Path("/proc/meminfo").read_text().splitlines():
        name,_,rest=line.partition(":")
        if name in ("MemTotal","MemAvailable"): values[name]=int(rest.split()[0])*1024
    avail=values["MemAvailable"]
    memory=min(8*1024**3, max(0,avail-2*1024**3), values["MemTotal"]//2)
    need(cpus>=1 and memory>=3*1024**3,"INSUFFICIENT_BENCHMARK_RESOURCE_BUDGET")
    return cpus,memory,values

def run_bench(image,lock):
    cpus,memory,meminfo=limits()
    marker=REV[:12]+"-"+uuid.uuid4().hex[:12]
    common=["--pull","never","--network","none","--read-only","--user","10000:10000",
            "--cap-drop","ALL","--security-opt","no-new-privileges",
            "--pids-limit","256","--cpus",str(cpus),"--memory",str(memory),
            "--memory-swap",str(memory),"--tmpfs","/tmp:rw,nosuid,nodev,size=256m",
            "--label","org.spinal.mathlib-perf-run="+marker]
    direct=["/bin/sh","/opt/spinal-mathlib-bench/direct-lean.sh"]
    lake=["/opt/lean/bin/lake","env","/opt/lean/bin/lean"]
    cases={"narrow":"/opt/spinal-mathlib-bench/ProbeNarrow.lean","full":"/opt/spinal-mathlib-bench/ProbeFull.lean"}
    resident="spinal-mathlib-perf-resident-"+marker
    seq=0
    def fresh(cmd):
        nonlocal seq
        seq+=1
        name="spinal-mathlib-perf-fresh-"+marker+"-"+str(seq)
        try:
            start=time.perf_counter_ns()
            p=dk("run","--rm","--name",name,*common,"--entrypoint",cmd[0],image,*cmd[1:],
                 timeout=180,check=False)
            return p,(time.perf_counter_ns()-start)/1e6
        finally: cleanup(name,marker)
    def sample(g,case):
        start=time.perf_counter_ns()
        try:
            if g=="G1": p,elapsed=fresh(lake+[case])
            elif g=="G2": p,elapsed=fresh(direct+[case])
            else:
                p=dk("exec",resident,*direct,case,timeout=180,check=False)
                elapsed=(time.perf_counter_ns()-start)/1e6
            ok=p.returncode==0 and b"Nat.add_zero" in p.stdout
            return {"ok":ok,"elapsed_ms":round(elapsed,3),"exit_code":p.returncode,
                    "output_sha256":sha(p.stdout)}
        except subprocess.TimeoutExpired:
            if g=="G3": raise RuntimeError("RESIDENT_EXEC_TIMEOUT_RECONCILE") from None
            return {"ok":False,"elapsed_ms":round((time.perf_counter_ns()-start)/1e6,3),
                    "obstruction":"IMPORT_TIMEOUT"}
    # First verify the complete Mathlib import in a fresh offline read-only container.
    status("VERIFYING_OFFLINE_IMPORTS",image_id=image)
    cache_checks={k:sample("G2",p) for k,p in cases.items()}
    need(all(r["ok"] for r in cache_checks.values()),"OFFLINE_MATHLIB_IMPORT_FAILED")
    results={}
    status("BENCHMARKING_STARTUP",image_id=image,cache_import_pass=True)
    start=time.perf_counter_ns()
    try:
        cid=dk("run","-d","--name",resident,*common,"--entrypoint","/usr/bin/sleep",image,"infinity").stdout.decode().strip()
        need(re.fullmatch(r"[0-9a-f]{64}",cid),"RESIDENT_ID_MISMATCH")
        setup_ms=round((time.perf_counter_ns()-start)/1e6,3)
        for label,case in cases.items():
            # Each generation has a warmup and five interleaved timed samples.
            generations=["G1","G2","G3"]
            warm={g:sample(g,case) for g in generations}
            measurements={g:[] for g in generations}
            for i in range(lock["benchmark_samples"]):
                for g in generations[i%3:]+generations[:i%3]:
                    if warm[g]["ok"]: measurements[g].append(sample(g,case))
            case_result={}
            for g in generations:
                rows=measurements[g]
                good=warm[g]["ok"] and len(rows)==lock["benchmark_samples"] and all(x["ok"] for x in rows)
                r={"status":"PASS" if good else "BLOCKED","warmup":warm[g],"samples":rows}
                if good:
                    vals=sorted(x["elapsed_ms"] for x in rows)
                    r.update({"median_ms":round(statistics.median(vals),3),
                              "min_ms":vals[0],"max_ms":vals[-1],
                              "p95_ms":vals[math.ceil(.95*len(vals))-1]})
                case_result[g]=r
            g1=case_result["G1"]
            for g in ("G2","G3"):
                r=case_result[g]
                if g1["status"]==r["status"]=="PASS" and r["median_ms"]>0:
                    r["speedup_vs_G1"]=round(g1["median_ms"]/r["median_ms"],3)
            results[label]=case_result
            atomic(OBS/"progress.json",{"revision":REV,"image_id":image,
                   "cases":results,"proof_evidence":False})
    finally:
        cleanup(resident,marker)
    complete=all(x["status"]=="PASS" for case in results.values() for x in case.values())
    return {"status":"STARTUP_BENCHMARK_PASS" if complete else "STARTUP_BENCHMARK_PARTIAL",
            "measurement":"elapsed_wall_ms_including_requested_Docker_or_exec_overhead",
            "page_cache":"naturally_warmed_not_cold_disk_benchmark",
            "resident_setup_ms":setup_ms,"cpus":cpus,"memory_limit_bytes":memory,
            "host_meminfo_before":meminfo,"cache_import_checks":cache_checks,"cases":results,
            "generation_labels":{"G1":"fresh_container_lake_env","G2":"fresh_container_precomputed_paths","G3":"resident_container_precomputed_paths"}}

def main():
    global REV,OBS,PRIVATE,LOG
    need(os.getuid()==0 and socket.gethostname().split(".")[0]==HOST,"AUTHORIZED_NETCUP_ROOT_REQUIRED")
    need(len(sys.argv)==2 and re.fullmatch(r"[0-9a-f]{40}",sys.argv[1]),"EXACT_REVISION_REQUIRED")
    REV=sys.argv[1]
    release=RELEASES/REV
    OBS=Path("/var/lib/spinal-mathlib-observations")/REV
    PRIVATE=ROOT/"private"/REV
    for p in (release,OBS.parent,OBS,PRIVATE,ROOT/"private"): secure_dir(p)
    # Retained until process exit, serializes all profile revisions.
    experiment_fd=os.open(ROOT/"private"/"experiment.lock",os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    st=os.fstat(experiment_fd)
    need(stat.S_ISREG(st.st_mode) and st.st_uid==0 and not st.st_mode&0o077,"UNSAFE_EXPERIMENT_LOCK")
    fcntl.flock(experiment_fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
    LOG=PRIVATE/"build-and-benchmark.log"
    need(not (OBS/"results.json").exists(),"EXISTING_RESULTS_RECONCILE")
    need(not MANAGER.exists() and not MANAGER.is_symlink(),"ACTIVE_MANAGER_REVIEW_REQUIRED")
    lock=json.loads(read(release/"profile-lock.json"))
    status("CHECKING_PINNED_BASE")
    need(lock["toolchain"]=="leanprover/lean4:v4.33.0" and
         lock["mathlib_commit"]=="db584cd6d46c92f209a44c0f1c829460d327499d" and
         lock["production_admission"] is False and lock["source_rebuild_fallback"] is False,
         "PROFILE_LOCK_MISMATCH")
    receipt=read(Path("/var/lib/spinal/manual-bootstrap")/("image-"+lock["base_revision"]+".json"))
    need(sha(receipt)==lock["base_receipt_sha256"],"BASE_RECEIPT_HASH_MISMATCH")
    r=json.loads(receipt)
    need(r["image_id"]==lock["base_image_id"] and r["compiler_sha256"]==lock["compiler_sha256"] and
         r["status"]=="LEANER_IMAGE_VERSION_SMOKE_PASS","BASE_RECEIPT_MISMATCH")
    base=inspect(lock["base_image_tag"])
    need(base["Id"]==lock["base_image_id"] and base["Architecture"]=="amd64","BASE_IMAGE_ID_MISMATCH")
    tag="spinal/leaner-mathlib:4.33.0-"+REV
    docker_root=dk("info","--format","{{.DockerRootDir}}").stdout.decode().strip()
    need(docker_root.startswith("/") and Path(docker_root).is_dir(),"DOCKER_STORAGE_PATH_UNAVAILABLE")
    free=shutil.disk_usage(docker_root).free
    need(free>=32*1024**3,"INSUFFICIENT_DOCKER_STORAGE_32_GIB")
    status("HYDRATING_PRECOMPILED_MATHLIB",mathlib_commit=lock["mathlib_commit"],docker_storage_free_bytes=free)
    start=time.perf_counter_ns()
    # Build context is the installed, reviewed, fixed file set only.
    with LOG.open("ab") as f:
        p=subprocess.run(DOCKER+["build","--progress=plain","--platform","linux/amd64","--pull=false","--network","default",
              "--build-arg","BASE_IMAGE="+lock["base_image_tag"],"--label","org.spinal.perf-revision="+REV,
              "--label","org.spinal.mathlib-commit="+lock["mathlib_commit"],
              "--label","org.spinal.base-image-id="+lock["base_image_id"],
              "--tag",tag,str(release)],env=ENV,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,timeout=5400)
    if p.returncode!=0:
        # Public diagnostics contain only fixed categories, never raw private logs.
        with LOG.open("rb") as f:
            f.seek(max(0,LOG.stat().st_size-131072))
            tail=f.read().lower()
        hint="REVIEW_PRIVATE_BUILD_LOG"
        for marker,category in (
            (b"provision.sh: permission denied","PROVISION_SCRIPT_PERMISSION_DENIED"),
            (b"mathlib_root_cache_missing","MATHLIB_ROOT_CACHE_MISSING"),
            (b"dependency_revision_mismatch","DEPENDENCY_REVISION_MISMATCH"),
            (b"no space left on device","DOCKER_STORAGE_EXHAUSTED"),
            (b"could not resolve host","UPSTREAM_DNS_FAILURE"),
            (b"connection timed out","UPSTREAM_CONNECTION_TIMEOUT"),
            (b"unexpected_lean_path","UNEXPECTED_LEAN_PATH"),
        ):
            if marker in tail:
                hint=category
                break
        status("BLOCKED",obstruction="MATHLIB_CACHE_IMAGE_BUILD_FAILED",
               failed_stage="HYDRATING_PRECOMPILED_MATHLIB",
               docker_build_exit_code=p.returncode,build_failure_hint=hint)
        raise RuntimeError("MATHLIB_CACHE_IMAGE_BUILD_FAILED")
    build_ms=round((time.perf_counter_ns()-start)/1e6,3)
    x=inspect(tag); image=x["Id"]
    labels=x["Config"].get("Labels") or {}
    need(IMAGE.fullmatch(image) and x["Architecture"]=="amd64" and
         x["Config"]["User"]=="10000:10000" and
         labels.get("org.spinal.perf-revision")==REV and
         labels.get("org.spinal.mathlib-commit")==lock["mathlib_commit"] and
         labels.get("org.spinal.base-image-id")==lock["base_image_id"] and
         x["RootFS"]["Layers"][:len(base["RootFS"]["Layers"])]==base["RootFS"]["Layers"] and
         inspect(lock["base_image_tag"])["Id"]==lock["base_image_id"],"CUSTOM_IMAGE_IDENTITY_MISMATCH")
    status("CHECKING_CACHE_INVENTORY",image_id=image)
    opts=["run","--rm","--pull","never","--network","none","--read-only","--cap-drop","ALL",
          "--security-opt","no-new-privileges","--user","10000:10000"]
    compiler=dk(*opts,"--entrypoint","/usr/bin/sha256sum",image,"/opt/lean/bin/lean").stdout.decode().split()[0]
    need(compiler==lock["compiler_sha256"],"COMPILER_BYTES_CHANGED")
    summary=json.loads(dk(*opts,"--entrypoint","/bin/cat",image,"/opt/spinal-mathlib-env/cache-summary.json").stdout)
    inventory=dk(*opts,"--entrypoint","/usr/bin/sha256sum",image,"/opt/spinal-mathlib-env/cache-inventory.json").stdout.decode().split()[0]
    need(summary["mathlib_commit"]==lock["mathlib_commit"] and summary["dependencies"]==lock["dependencies"] and
         summary["inventory_sha256"]==inventory and summary["manifest_git_blob"]==lock["manifest_git_blob"] and
         summary["olean_count"]>0,"CACHE_INVENTORY_MISMATCH")
    git_version=dk(*opts,"--entrypoint","/usr/bin/git",image,"--version").stdout.decode().strip()
    need(git_version.startswith("git version "),"GIT_UNAVAILABLE")
    need(not MANAGER.exists() and not MANAGER.is_symlink(),"ACTIVE_MANAGER_REVIEW_REQUIRED")
    bench=run_bench(image,lock)
    result={"schema":"spinal-mathlib-perf-result-v1","revision":REV,"profile":lock["profile"],
            "toolchain":lock["toolchain"],"mathlib_commit":lock["mathlib_commit"],
            "base_image_id":lock["base_image_id"],"image_id":image,"image_tag":tag,"image_size_bytes":x["Size"],
            "compiler_sha256":compiler,"git_version":git_version,"cache":summary,
            "image_build_ms":build_ms,"benchmark":bench,"completed_at_utc":now(),
            "foundation_audit":"NOT_VERIFIED","proof_evidence":False,"compiler_admission":False}
    atomic(OBS/"results.json",result)
    status(bench["status"],image_id=image,results_sha256=sha(read(OBS/"results.json")),
           cache_import_pass=True)

if __name__=="__main__":
    os.umask(0o077)
    try: main()
    except Exception as e:
        reason=str(e) if isinstance(e,RuntimeError) else "HOST_BUILD_OR_BENCHMARK_FAILED_RECONCILE"
        if not re.fullmatch(r"[A-Z0-9_]{3,100}",reason): reason="HOST_BUILD_OR_BENCHMARK_FAILED_RECONCILE"
        if OBS is not None and OBS.is_dir() and STAGE!="BLOCKED":
            previous=STAGE
            status("BLOCKED",obstruction=reason,failed_stage=previous)
        print(reason,flush=True)
        sys.exit(1)

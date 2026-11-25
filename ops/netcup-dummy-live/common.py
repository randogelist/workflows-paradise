"""Root-only DUMMY service primitives. No production registry access."""
import hashlib,hmac,json,os,re,socket,stat,subprocess,tempfile,io,tarfile
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path[:0]=[str(ROOT/"ops/netcup-construction-snap"),
              str(ROOT/"ops/netcup-native-api/candidate-v6"),
              str(ROOT/"ops/netcup-construction-dummy"),
              str(ROOT/"ops/netcup-dummy-e2e")]
from snap import need,Blocked,digest,hex64
from live_protocol import HOST
from evidence import trusted,read,hash_file,canonical,sha,save_once,verified_json,sign_record
STATE=Path("/var/lib/spinal/dummy-live")
CONF=Path("/etc/spinal-dummy-live")
MATHLIB_REV="5130009ff3addbba66eadf4efea323f5f098e3dd"
MATHLIB_COMMIT="db584cd6d46c92f209a44c0f1c829460d327499d"
MATHLIB_RESULT_SHA="f49d40b5053b0400bbc9aa570d0481760c7f2e870f1f546e1fca3bd6df2a2ca3"
COMPILER_SHA="e8baaa71855a616dc351028f3ad2200051b0671f423a1696a100e809302d5550"
IMAGE="sha256:e26ea40a60ac33aa560df302b1d2c23f2eefdd275bca49354ee61244a0d4eb38"
QFB_NAME="QuasiFeffermanB.QUASI_FEFFERMAN_B_DUMMY"
QFB_PROP="QuasiFeffermanB.QuasiFeffermanBStatement"
SOURCE_REPO="randogelist/Mathbook"
SOURCE_COMMIT="6957482bd7c043d993017e57e7dcd0d56e1ad314"
SOURCE_BLOB="62b4f25a35613fd260164c8a2c96955b88807201"
SOURCE_PATH="dummy/QFB_DUMMY_INPUT.lean"
DEST_BRANCH="dummy/QFB-root-snap"
DEST_TREE="d86411d2c7c5ff6eaeed6af88d8a30f9b2cc979b"
AXIOMS=("Classical.choice","Quot.sound","propext")
TYPE_RECORD={"schema":"spinal-dummy-forall-constant-type-v1","binder_info":"default",
             "domain":QFB_PROP,"codomain":QFB_PROP,"universe_levels":[]}
AXIOM_RECORD={"schema":"spinal-dummy-axiom-policy-v1","allowed":list(AXIOMS)}
DOCKER=["/usr/bin/docker","--host","unix:///run/docker.sock"]
ENV={"PATH":"/usr/sbin:/usr/bin:/sbin:/bin","LANG":"C.UTF-8","HOME":"/root",
     "DOCKER_CONFIG":"/var/lib/spinal/docker-adapter/docker-config"}
def root_host():
    need(os.geteuid()==0 and socket.gethostname().split(".")[0]==HOST,"AUTHORIZED_NETCUP_ROOT_REQUIRED")
def dk(*args,timeout=60,check=True):
    root_host()
    p=subprocess.run(DOCKER+list(args),env=ENV,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                     stderr=subprocess.PIPE,timeout=timeout)
    if check:need(p.returncode==0,"FIXED_DOCKER_OPERATION_FAILED")
    return p
def mkdir(p,mode=0o700):
    p=Path(p)
    if not p.exists():p.mkdir(mode=mode)
    trusted(p,directory=True)
    return p
def jsonfile(p,private=False):
    return json.loads(read(p,private=private))
def atomic(path,obj):
    """Mutable state only; private root-owned parent, durable replace."""
    p=Path(path);trusted(p.parent,directory=True)
    if p.exists() or p.is_symlink():trusted(p,private=True)
    fd,tmp=tempfile.mkstemp(dir=p.parent,prefix=".state.")
    try:
        with os.fdopen(fd,"wb") as f:
            os.fchmod(f.fileno(),0o600);f.write(canonical(obj));f.flush();os.fsync(f.fileno())
        os.replace(tmp,p)
        fd=os.open(p.parent,os.O_RDONLY|os.O_DIRECTORY)
        try:os.fsync(fd)
        finally:os.close(fd)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
def inspect_image(image):
    rows=json.loads(dk("image","inspect",image).stdout)
    need(len(rows)==1 and rows[0]["Id"]==image and rows[0]["Architecture"]=="amd64"
         and rows[0]["Os"]=="linux" and not rows[0]["Config"].get("Volumes"),"IMAGE_ID_OR_MOUNTS_MISMATCH")
    return rows[0]
def cache_record():
    root_host()
    obs=Path("/var/lib/spinal-mathlib-observations")/MATHLIB_REV
    s=jsonfile(obs/"status.json");raw=read(obs/"results.json")
    need(sha(raw)==MATHLIB_RESULT_SHA==s["results_sha256"] and
         s["stage"]=="STARTUP_BENCHMARK_PASS" and s["cache_import_pass"] is True,
         "PINNED_MATHLIB_CACHE_RECEIPT_REQUIRED")
    r=json.loads(raw)
    need(r["image_id"]==IMAGE and r["compiler_sha256"]==COMPILER_SHA and
         r["mathlib_commit"]==MATHLIB_COMMIT and r["toolchain"]=="leanprover/lean4:v4.33.0"
         and r["compiler_admission"] is False and r["proof_evidence"] is False and
         all(r["benchmark"]["cache_import_checks"][k]["ok"] is True for k in ("full","narrow")),
         "CACHE_RECEIPT_SCOPE_MISMATCH")
    image=inspect_image(IMAGE);labels=image["Config"].get("Labels") or {}
    need(labels.get("org.spinal.perf-revision")==MATHLIB_REV and
         labels.get("org.spinal.mathlib-commit")==MATHLIB_COMMIT and
         image["Config"]["User"]=="10000:10000","CACHE_IMAGE_LABEL_MISMATCH")
    return {"schema":"spinal-dummy-qfb-image-lock-v1","image_id":IMAGE,
            "result_sha256":MATHLIB_RESULT_SHA,"compiler_sha256":COMPILER_SHA,
            "mathlib_revision":MATHLIB_COMMIT,"cache_inventory_sha256":r["cache"]["inventory_sha256"],
            "manifest_git_blob":r["cache"]["manifest_git_blob"],
            "dependencies":r["cache"]["dependencies"],"toolchain":r["toolchain"]}
def foundation_fields():
    c=cache_record()
    return {"toolchain":c["toolchain"],"mathlib_revision":MATHLIB_COMMIT,
            "image_id":IMAGE,"compiler_build_sha256":COMPILER_SHA,
            "foundation_sha256":digest(c),
            "environment_lock_sha256":digest({"schema":"spinal-dummy-offline-env-v1","image":c,
                 "network":"none","readonly":True,"user":"10000:10000","outputs":"private-tmpfs",
                 "module":"QFB_DUMMY"}),
            "library_lock_sha256":digest({"schema":"spinal-dummy-image-library-lock-v1","cache":c}),
            "axiom_policy_sha256":digest(AXIOM_RECORD),
            "exact_conditional_type_sha256":digest(TYPE_RECORD)}
def idle_gate():
    """Conservative maintenance-only reservation; no takeover of live managers."""
    root_host()
    for p in ("/run/spinal/native-manager-v5.sock","/run/spinal/native-manager-v6.sock",
              "/run/spinal-container-manager/backend.sock","/run/spinal-netcup-control/control.sock"):
        need(not os.path.lexists(p),"EXISTING_MANAGER_REVIEW_REQUIRED")
    need(not dk("ps","-q").stdout.strip(),"EXISTING_RUNNING_CONTAINER_REVIEW_REQUIRED")
def container_file(cid,path,limit=64*1024**2):
    need(re.fullmatch(r"[a-f0-9]{64}",cid) and re.fullmatch(r"/[A-Za-z0-9_./-]+",path),"CONTAINER_READBACK_SCOPE")
    raw=dk("cp",cid+":"+path,"-",timeout=120).stdout
    need(len(raw)<=limit+1024**2,"CONTAINER_READBACK_TOO_LARGE")
    with tarfile.open(fileobj=io.BytesIO(raw),mode="r:") as t:
        rows=t.getmembers()
        need(len(rows)==1 and rows[0].isreg() and Path(rows[0].name).name==Path(path).name
             and rows[0].size<=limit,"CONTAINER_NONREGULAR_OUTPUT")
        data=t.extractfile(rows[0]).read(limit+1)
        need(len(data)==rows[0].size,"CONTAINER_OUTPUT_SIZE_MISMATCH")
        return data

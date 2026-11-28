"""Relay the fixed historical reverse-route audit through Netcup's native queue."""
import base64
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import socket
import sys
import zlib

HERE = Path(__file__).resolve().parent
HOST = "v2202607376101477840"
IMAGE = "docker.io/library/python@sha256:5f6832e5000620ac0f6262ae9f99c58315ed38f0c10d6898d6a69f3da72e2f02"
JOB = "NETCUP-BITCOIN-REVERSE-HISTORICAL-64-PERM4095-01"
SOURCE_SHA = "7805ae9b2a2fbd8a5a8f62829430a1b7e292c186dcaa05264d1575e3f8b7b511"
TSV_SHA = "c8e50a6ac9d222610a01f2a28e8d1c8d4a15778183969d85bd82e7569e024e57"
DATA_SHA = "06b07838b9f58651ea203da7d1f29e595dfded71991527df1dd2442d2d994ed2"
FIRST = 799937
COUNT = 64
PERMUTATIONS = 4095
CHECK = "PASS: SHA256d, compact targets, gate ties, reversed routes and marked shuffles."
COMPILE = ["cc","-std=c11","-O3","-Wall","-Wextra","-Wpedantic","audit.c","-o","audit","-lcrypto","-lm"]
HEADER_PARENT = "0000000000000000000330dab31c98d327c06629ca35e6a060e3016dd1af9034"
HEADER_LAST = "00000000000000000002a7c4c1e48d76c5a37902165a270156b7a8d72728a054"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(ok, code):
    if not ok:
        raise ValueError(code)


def inputs(tsv):
    require(sha(tsv) == TSV_SHA, "REVERSE_TSV_PIN")
    rows = tsv.decode("ascii").splitlines()
    require(len(rows) == COUNT+1 and rows[0] == "height\tblock_hash\theader_hex", "REVERSE_TSV_SCHEMA")
    headers, ids, previous = [], [], HEADER_PARENT
    for idx, line in enumerate(rows[1:]):
        height, block_id, header_hex = line.split("\t")
        require(int(height) == FIRST+idx and re.fullmatch(r"[0-9a-f]{160}",header_hex), "REVERSE_HEIGHT")
        raw = bytes.fromhex(header_hex)
        digest = hashlib.sha256(hashlib.sha256(raw).digest()).digest()[::-1].hex()
        require(digest == block_id and raw[4:36][::-1].hex() == previous, "REVERSE_CHAIN")
        require(int.from_bytes(raw[72:76],"little") == 0x17053894 and
                int(digest,16) <= 0x053894 << (8*(0x17-3)), "REVERSE_TARGET")
        headers.append(raw)
        ids.append(block_id)
        previous = block_id
    raw = b"".join(headers)
    require(sha(raw) == DATA_SHA and ids[-1] == HEADER_LAST, "REVERSE_DATA_PIN")
    return raw, ids


# Fixed isolated native worker; compressed payloads are checked before use.
WORKER = r"""
import base64, concurrent.futures, collections, hashlib, json, os, pathlib, platform, resource, socket, subprocess, sys, tempfile, time, zlib
def need(ok, code):
    if not ok: raise SystemExit(code)
def sha(data): return hashlib.sha256(data).hexdigest()
def call(args,seconds,stage):
    try:
        r=subprocess.run(args,capture_output=True,timeout=seconds)
    except subprocess.TimeoutExpired:
        raise SystemExit("REVERSE_TIMEOUT_"+stage)
    need(r.returncode==0,"REVERSE_"+stage)
    return r.stdout
need(socket.gethostname().split(".")[0]=="v2202607376101477840","REVERSE_HOST")
need(os.geteuid()==65534 and os.getegid()==65534 and set(os.getgroups()) <= {65534},"REVERSE_UID")
need(platform.system()=="Linux" and platform.machine()=="x86_64","REVERSE_PLATFORM")
os.umask(0o077)
resource.setrlimit(resource.RLIMIT_CORE,(0,0))
source,data=(zlib.decompress(base64.b64decode(sys.argv[i],validate=True)) for i in (1,3))
need(0<len(source)<=120000 and sha(source)==sys.argv[2] and len(data)==5120 and sha(data)==sys.argv[4],"REVERSE_INPUTS")
with tempfile.TemporaryDirectory(dir="/tmp") as directory:
    os.chdir(directory)
    pathlib.Path("audit.c").write_bytes(source)
    compiler=call(["cc","--version"],5,"COMPILER").decode("ascii").splitlines()[0]
    build=["cc","-std=c11","-O3","-Wall","-Wextra","-Wpedantic","audit.c","-o","audit","-lcrypto","-lm"]
    call(build,45,"BUILD")
    check=call(["./audit","check"],20,"CHECK")
    binary=pathlib.Path("audit").read_bytes()
    need(binary.startswith(b"\x7fELF") and 0<len(check)<=4096,"REVERSE_EXECUTABLE")
    def run(i):
        path="headers"+str(i)+".bin"
        pathlib.Path(path).write_bytes(data[i*2560:(i+1)*2560])
        out=call(["./audit","audit",path,str(799937+32*i)],480,"AUDIT_"+str(i))
        need(0<len(out)<150000,"REVERSE_AUDIT_SIZE")
        return json.loads(out),sha(out)
    begin=time.monotonic()
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(run,range(2)))
    elapsed=time.monotonic()-begin
    shards=[obj for obj,_ in results]
    vectors=[s.pop('permutation_z') for s in shards]
    need(all(isinstance(v,list) and len(v)==4095 and all(type(x) is int and -896<=x<=24192 for x in v) for v in vectors),"REVERSE_PERMS")
    counts=collections.Counter(x+y for x,y in zip(*vectors))
    obs=sum(s['totals']['marked_two_bit_x'] for s in shards)
    ge=sum(n for v,n in counts.items() if v>=obs)
    report={'protocol':'netcup-historical-reverse-v1','first_height':799937,'last_height':800000,
            'dataset_sha256':sha(data),'shards':shards,'native_shard_sha256':[digest for _,digest in results],
            'observed_z':obs,'permutations':4095,'null_histogram':sorted(counts.items()),
            'null_at_least_observed':ge,'one_sided_p':(1+ge)/4096}
    raw=json.dumps(report,sort_keys=True,separators=(',',':')).encode('ascii')
    need(len(raw)<80000,'REVERSE_REPORT_SIZE')
    compressed=zlib.compress(raw,9)
    print(json.dumps({'schema':'netcup-bitcoin-reverse-routes-v1','host':socket.gethostname().split('.')[0],
        'uid':os.geteuid(),'source_sha256':sha(source),'dataset_sha256':sha(data),'binary_sha256':sha(binary),
        'compiler':compiler,'compile_argv':build,'self_check':check.decode('ascii').strip(),'self_check_sha256':sha(check),
        'elapsed_seconds':elapsed,'report_sha256':sha(raw),'report_encoding':'zlib+base64',
        'report_b64':base64.b64encode(compressed).decode('ascii')},separators=(',',':')))
"""


def native_body(source,data):
    require(len(source)<=120000 and sha(source)==SOURCE_SHA and len(data)==COUNT*80 and sha(data)==DATA_SHA,"REVERSE_PINS")
    payloads = []
    for value in (source,data):
        payloads.extend([base64.b64encode(zlib.compress(value,9)).decode("ascii"),sha(value)])
    argv=["/usr/bin/docker","--host","unix:///var/run/docker.sock","run","--rm","--pull=never",
          "--platform=linux/amd64","--network=none","--uts=host","--user=65534:65534","--security-opt=no-new-privileges",
          "--cap-drop=ALL","--read-only","--cpus=2","--memory=512m","--pids-limit=64",
          "--tmpfs=/tmp:rw,exec,nosuid,nodev,mode=1777,size=256m","--workdir=/tmp","--entrypoint=/usr/bin/env",
          IMAGE,"-i","PATH=/usr/local/bin:/usr/bin:/bin","LANG=C","TZ=UTC","HOME=/tmp","/usr/local/bin/python3",
          "-I","-c",WORKER,*payloads]
    body={"request_id":JOB,"argv":argv,"cwd":"/tmp","timeout_seconds":560}
    require(len(json.dumps(body,ensure_ascii=False,separators=(",",":")).encode())<=32768,"REVERSE_REQUEST_SIZE")
    return body


FIELDS=("blocks","gated_anchors","pass_sites","passing_routes","gates_times_pass_sites",
        "marked_routes","marked_eligible_predecessors","marked_two_bit_x","marked_two_bit_x_sq",
        "sham1_routes","sham2_routes","shuffle_x","shuffle_x_sq","multiple_pass_cubes")


def check_counts(c,n):
    require(all(type(c[k]) is int for k in FIELDS) and c["blocks"]==n, "REVERSE_COUNTS")
    g,p,win,r,e=(c[k] for k in ("gated_anchors","pass_sites","passing_routes","marked_routes","marked_eligible_predecessors"))
    require(0<=g<=256*n and n<=p<=256*n and 0<=r<=win<=g and 0<=r<=e<=28*n and e<=g,
            "REVERSE_EXPOSURE")
    require(0<=c["multiple_pass_cubes"]<=min(n,p-n) and g<=c["gates_times_pass_sites"]<=247*g,
            "REVERSE_LOCAL_CONTROL")
    hist=c["marked_histogram"]
    require(len(hist)==29 and all(type(v) is int and v>=0 for v in hist) and sum(hist)==n and
            sum(i*v for i,v in enumerate(hist))==r,"REVERSE_HISTOGRAM")
    z=c["marked_two_bit_x"]
    require(z==28*r-e and z*z<=n*c["marked_two_bit_x_sq"]<=n*n*756**2,"REVERSE_MARGIN")
    a,b=c["sham1_routes"],c["sham2_routes"]
    require(0<=a<=28*n and 0<=b<=28*n and c["shuffle_x"]==2*r-a-b and
            c["shuffle_x"]**2 <= n*c["shuffle_x_sq"] <= n*n*56**2,"REVERSE_SHAM")


def verify_native(env,data,ids):
    require(env["schema"]=="netcup-bitcoin-reverse-routes-v1" and env["host"]==HOST and env["uid"]==65534 and
            env["source_sha256"]==SOURCE_SHA and env["dataset_sha256"]==DATA_SHA and
            re.fullmatch("[a-f0-9]{64}",env["binary_sha256"]) and env["self_check"]==CHECK and
            env["self_check_sha256"]==sha((CHECK+"\n").encode()) and env["compile_argv"]==COMPILE and
            re.fullmatch(r"[ -~]{1,256}",env["compiler"]) and 0<env["elapsed_seconds"]<520,
            "REVERSE_NATIVE_ID")
    require(env["report_encoding"]=="zlib+base64","REVERSE_ENCODING")
    raw=zlib.decompress(base64.b64decode(env["report_b64"],validate=True))
    require(len(raw)<80000 and sha(raw)==env["report_sha256"],"REVERSE_REPORT_HASH")
    r=json.loads(raw)
    require((r["protocol"],r["first_height"],r["last_height"],r["dataset_sha256"])==
            ("netcup-historical-reverse-v1",FIRST,FIRST+COUNT-1,DATA_SHA) and len(r["shards"])==2 and
            len(r["native_shard_sha256"])==2 and all(re.fullmatch("[a-f0-9]{64}",h) for h in r["native_shard_sha256"]),
            "REVERSE_COHORT")
    for i,s in enumerate(r["shards"]):
        start=32*i
        require(s["protocol"]=="bitcoin-reverse-routes-v1" and s["first_height"]==FIRST+start and
                s["last_height"]==FIRST+start+31 and s["blocks"]==32 and s["first_hash"]==ids[start] and
                s["last_hash"]==ids[start+31] and s["first_prev_hash"]==(ids[start-1] if start else HEADER_PARENT) and
                s["dataset_sha256"]==sha(data[start*80:(start+32)*80]),"REVERSE_SHARD")
        check_counts(s["totals"],32)
        require(len(s["halves"])==2,"REVERSE_HALVES")
        for h in s["halves"]:
            check_counts(h,16)
        require(all(s["totals"][k]==sum(h[k] for h in s["halves"]) for k in FIELDS) and
                s["totals"]["marked_histogram"]==[sum(parts) for parts in zip(*(h["marked_histogram"] for h in s["halves"]))],
                "REVERSE_SHARD_SUM")
    obs=sum(s["totals"]["marked_two_bit_x"] for s in r["shards"])
    h=r["null_histogram"]
    require(r["observed_z"]==obs and r["permutations"]==PERMUTATIONS and
            1<=len(h)<=PERMUTATIONS and all(type(z) is int and type(n) is int and -28*COUNT<=z<=756*COUNT
                                                and n>0 for z,n in h) and
            all(h[j][0]>h[j-1][0] for j in range(1,len(h))) and sum(n for _,n in h)==PERMUTATIONS,
            "REVERSE_NULL")
    tail=sum(n for z,n in h if z>=obs)
    require(r["null_at_least_observed"]==tail and r["one_sided_p"]==(tail+1)/(PERMUTATIONS+1),"REVERSE_TAIL")
    return r


def main():
    sys.path.insert(0,str(HERE.parent))
    import relay
    require(socket.gethostname().split(".")[0]==HOST and os.geteuid()!=0 and
            pwd.getpwuid(os.geteuid()).pw_name=="spinal-runner" and os.environ["GITHUB_REF"]=="refs/heads/main"
            and os.environ["GITHUB_REPOSITORY"]=="randogelist/workflows-paradise" and os.environ["GITHUB_EVENT_NAME"]=="push",
            "REVERSE_RUNNER")
    commit=os.environ["GITHUB_SHA"]
    require(re.fullmatch("[a-f0-9]{40}",commit),"REVERSE_COMMIT")
    request=json.loads((HERE/"request.json").read_bytes())
    require(set(request)=={"enabled","source_sha256"} and type(request["enabled"]) is bool and
            request["source_sha256"]==SOURCE_SHA,"REVERSE_REQUEST")
    if not request["enabled"]:
        print("REVERSE_ROUTES_STATE=DISABLED")
        return
    data,ids=inputs((HERE.parent/"historical1081"/"headers.tsv").read_bytes())
    body=native_body((HERE/"BitcoinReverseRoutes.c").read_bytes(),data)
    client=relay.Client(relay.read_token(),relay.read_port())
    accepted=client.submit(body)
    result=client.observe(accepted,610)
    if result["state"]!="SUCCEEDED" or result["exit_code"]!=0 or result["timed_out"] or result["output_truncated"]:
        code=result["stderr"].strip()
        require(False,code if re.fullmatch("REVERSE_[A-Z0-9_]{1,64}",code) else "REVERSE_NATIVE_FAILURE")
    require(not result["stderr"].strip() and len(result["stdout"])<140000,"REVERSE_OUTPUT")
    env=json.loads(result["stdout"])
    report=verify_native(env,data,ids)
    receipt={k:v for k,v in env.items() if k!="report_b64"}
    receipt.update(request_id=JOB,request_sha256=accepted["request_sha256"],source_commit=commit,
                   native_service_revision=result["source_revision"],image=IMAGE,tsv_sha256=TSV_SHA,
                   ci_run_id=os.environ["GITHUB_RUN_ID"],ci_run_attempt=os.environ["GITHUB_RUN_ATTEMPT"],
                   blocks=COUNT,observed_z=report["observed_z"],one_sided_p=report["one_sided_p"])
    print("REVERSE_ROUTES_RECEIPT="+json.dumps(receipt,sort_keys=True,separators=(",",":")))
    print("REVERSE_ROUTES_REPORT_B64="+env["report_b64"])


if __name__=="__main__":
    try:
        main()
    except Exception as exc:
        code=str(exc)
        print("REVERSE_ROUTES_ERROR="+(code if re.fullmatch(r"[A-Z0-9_]{1,100}",code) else type(exc).__name__),file=sys.stderr)
        sys.exit(1)

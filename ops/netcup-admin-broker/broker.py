#!/usr/bin/env python3
"""Local, fixed-operation, root-owned admin broker. No general shell."""
import argparse
import ast
import fcntl
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import secrets
import socket
import stat
import struct
import subprocess
import sys
import time
import urllib.error
import urllib.request

HOST = "v2202607376101477840"
RUNNER = "spinal-runner"
ROOT = Path("/opt/spinal/admin-broker")
STATE = Path("/var/lib/spinal-admin-broker")
RELEASES = ROOT / "releases"
APPROVALS = STATE / "approvals"
RECEIPTS = STATE / "receipts"
CURRENT = ROOT / "current"
PENDING = STATE / "pending.json"
CONF = Path("/etc/spinal-native-v5")
UNIT = "spinal-native-v5.service"
UNITPATH = Path("/etc/systemd/system") / UNIT
MANAGER = Path("/run/spinal/native-manager-v5.sock")
SHA = re.compile(r"[0-9a-f]{40}\Z")
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{2,95}\Z")
FILES = ("native_v5.py", "openapi.json")
SOURCE = "ops/netcup-native-api/candidate-v5/"
ROUTES = {"/api/v1/feed":"post","/api/v1/status/{request_id}":"get",
          "/api/v1/reset_target":"post","/api/v1/reset_local":"post",
          "/api/v1/supply_identity":"post"}
ENV = {"PATH":"/usr/sbin:/usr/bin:/sbin:/bin","LC_ALL":"C"}
UNIT_BYTES = b"""[Unit]
Description=SPINAL broker-managed v5 loopback frontend
After=network.target

[Service]
User=spinal-native-v5
Group=spinal-native-v5
EnvironmentFile=/etc/spinal-native-v5/manager.env
LoadCredential=principals:/etc/spinal-native-v5/principals.json
ExecStart=/usr/bin/python3 -I /opt/spinal/admin-broker/current/native_v5.py --principals %d/principals --manager-uid ${MANAGER_UID}
Restart=on-failure
RestartSec=5
UMask=0077
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
PrivateDevices=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
RestrictSUIDSGID=yes
RestrictAddressFamilies=AF_INET AF_UNIX
IPAddressDeny=any
IPAddressAllow=localhost
MemoryMax=256M
TasksMax=32
LimitNOFILE=256

[Install]
WantedBy=multi-user.target
"""

def need(ok, why):
    if not ok:
        raise RuntimeError(why)

def canon(o):
    return json.dumps(o,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode()

def sha(b):
    return hashlib.sha256(b).hexdigest()

def exists(p):
    return p.exists() or p.is_symlink()

def root_host():
    need(os.getuid()==0 and socket.gethostname().split(".")[0]==HOST,
         "AUTHORIZED_NETCUP_ROOT_REQUIRED")

def directory(p):
    s=p.lstat()
    need(stat.S_ISDIR(s.st_mode) and s.st_uid==0 and not s.st_mode&0o022,
         "UNSAFE_DIRECTORY")

def read(p,private=False):
    s=p.lstat()
    need(stat.S_ISREG(s.st_mode) and s.st_uid==0 and not s.st_mode&0o022 and
         (not private or not s.st_mode&0o077) and s.st_size<=2*1024*1024,
         "UNSAFE_FILE")
    return p.read_bytes()

def syncdir(p):
    fd=os.open(p,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)

def write(p,b,mode=0o600):
    fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"wb") as f:
        os.fchmod(f.fileno(),mode)
        f.write(b)
        f.flush()
        os.fsync(f.fileno())
    syncdir(p.parent)

def account(name):
    p=pwd.getpwnam(name)
    groups=subprocess.check_output(["/usr/bin/id","-nG",name],env=ENV,timeout=5).decode().split()
    need(p.pw_uid>0 and not set(groups)&{"root","sudo","wheel","docker","lxd","libvirt"},
         "PRIVILEGED_ACCOUNT_REJECTED")
    return p

def sysctl(*args,check=True):
    r=subprocess.run(["/usr/bin/systemctl",*args],env=ENV,stdout=subprocess.PIPE,
                     stderr=subprocess.DEVNULL,timeout=35)
    if check:
        need(r.returncode==0,"FIXED_SERVICE_OPERATION_FAILED")
    return r

def valid_payload(payload):
    need(set(payload)==set(FILES),"PAYLOAD_SET")
    ast.parse(payload["native_v5.py"].decode("utf-8","strict"))
    api=json.loads(payload["openapi.json"])
    need(api["info"]["version"]=="5.0.0" and set(api["paths"])==set(ROUTES)
         and all(set(api["paths"][p])=={m} for p,m in ROUTES.items()),"API_ROUTE_MISMATCH")

def approved(rev):
    need(isinstance(rev,str) and SHA.fullmatch(rev),"INVALID_REVISION")
    p=RELEASES/rev
    directory(p)
    payload={f:read(p/f) for f in FILES}
    a=json.loads(read(APPROVALS/(rev+".json"),True))
    need(a=={"revision":rev,"members":{f:sha(b) for f,b in payload.items()}},
         "APPROVAL_HASH_MISMATCH")
    valid_payload(payload)
    return a

def approve(rev,stage):
    # Root operator command only; not exposed through the socket.
    root_host()
    need(SHA.fullmatch(rev) and stage.parent==Path("/root/spinal-manual")
         and re.fullmatch("spinal-"+rev+"-[0-9a-f]{32}",stage.name),
         "EXACT_OPERATOR_STAGE_REQUIRED")
    directory(stage.parent)
    directory(stage)
    expected={}
    for line in read(Path("/root")/(stage.name+".git-tree.txt")).decode("ascii","strict").splitlines():
        m=re.fullmatch(r"100(?:644|755) blob ([0-9a-f]{40})\t([A-Za-z0-9_./+@-]+)",line)
        need(m is not None and m.group(2) not in expected,"INVALID_GIT_TREE")
        expected[m.group(2)]=m.group(1)
    payload={}
    for f in FILES:
        rel=SOURCE+f
        p=stage/rel
        for parent in p.parents:
            if parent==stage:
                break
            directory(parent)
        b=read(p)
        oid=hashlib.sha1(b"blob "+str(len(b)).encode()+b"\x00"+b).hexdigest()
        need(expected.get(rel)==oid,"STAGED_GIT_BLOB_MISMATCH")
        payload[f]=b
    valid_payload(payload)
    dest=RELEASES/rev
    need(not exists(dest) and not exists(APPROVALS/(rev+".json")),
         "APPROVAL_EXISTS_RECONCILE")
    dest.mkdir(mode=0o755)
    dest.chmod(0o755)
    for f,b in payload.items():
        write(dest/f,b,0o644)
    record={"revision":rev,"members":{f:sha(b) for f,b in payload.items()}}
    write(APPROVALS/(rev+".json"),canon(record))
    print(json.dumps({"status":"API_RELEASE_APPROVED","revision":rev,
                      "approval_sha256":sha(canon(approved(rev)))}),flush=True)

def credentials():
    t=json.loads(read(CONF/"tokens.json",True))
    p=json.loads(read(CONF/"principals.json",True))
    need(set(t)=={f"Leaner_{i:02d}" for i in range(1,9)} and
         all(isinstance(v,str) and re.fullmatch(r"[A-Za-z0-9_-]{43}",v) for v in t.values())
         and len(set(t.values()))==8 and p=={
             "schema":"spinal-native-principals-v1",
             "principals":[{"principal_id":"GPT-"+k,"worker_id":k,"token_sha256":sha(v.encode("ascii"))}
                           for k,v in t.items()]}
         and read(CONF/"manager.env",True)==("MANAGER_UID="+str(account("spinal-native-manager").pw_uid)+"\n").encode(),
         "CREDENTIAL_CONFIGURATION_MISMATCH")
    return t

def provision():
    root_host()
    CONF.mkdir(mode=0o700,exist_ok=True)
    directory(CONF)
    need(not CONF.lstat().st_mode&0o077,"UNSAFE_CREDENTIAL_DIRECTORY")
    account("spinal-native-v5")
    manager=account("spinal-native-manager")
    if not any(exists(CONF/x) for x in ("tokens.json","principals.json","manager.env")):
        t={f"Leaner_{i:02d}":secrets.token_urlsafe(32) for i in range(1,9)}
        p={"schema":"spinal-native-principals-v1",
           "principals":[{"principal_id":"GPT-"+k,"worker_id":k,"token_sha256":sha(v.encode("ascii"))}
                         for k,v in t.items()]}
        write(CONF/"tokens.json",canon(t))
        write(CONF/"principals.json",canon(p))
        write(CONF/"manager.env",("MANAGER_UID="+str(manager.pw_uid)+"\n").encode())
    credentials()
    print("PRIVATE_API_CREDENTIALS_READY",flush=True)

def current():
    if not exists(CURRENT):
        return None
    s=CURRENT.lstat()
    need(stat.S_ISLNK(s.st_mode) and s.st_uid==0,"UNSAFE_ACTIVE_LINK")
    m=re.fullmatch(r"releases/([0-9a-f]{40})",os.readlink(CURRENT))
    need(m is not None,"UNEXPECTED_ACTIVE_LINK")
    approved(m.group(1))
    return m.group(1)

def set_current(rev):
    if rev is None:
        CURRENT.unlink(missing_ok=True)
    else:
        temp=ROOT/(".current-"+secrets.token_hex(8))
        os.symlink("releases/"+rev,temp)
        os.replace(temp,CURRENT)
    syncdir(ROOT)

def managed_unit():
    if not exists(UNITPATH):
        need(sysctl("show","-p","LoadState","--value",UNIT,check=False).stdout.strip()==b"not-found",
             "EXISTING_UNIT_REVIEW_REQUIRED")
        return False
    need(read(UNITPATH)==UNIT_BYTES,"EXISTING_UNIT_REVIEW_REQUIRED")
    p=sysctl("show","-p","FragmentPath","-p","DropInPaths","-p","User","-p","Group",UNIT)
    kv=dict(line.split("=",1) for line in p.stdout.decode().splitlines() if "=" in line)
    need(kv.get("FragmentPath")==str(UNITPATH) and not kv.get("DropInPaths")
         and kv.get("User")==kv.get("Group")=="spinal-native-v5","UNIT_OVERRIDE_REVIEW_REQUIRED")
    return True

def manager_absent():
    need(not exists(MANAGER),"ACTIVE_MANAGER_REVIEW_REQUIRED")

def expected_listener():
    p=sysctl("show","-p","MainPID","-p","ActiveState",UNIT)
    kv=dict(line.split("=",1) for line in p.stdout.decode().splitlines() if "=" in line)
    need(kv.get("ActiveState")=="active" and
         re.fullmatch(r"[1-9][0-9]*",kv.get("MainPID","")) is not None,
         "API_PROCESS_NOT_ACTIVE")
    pid=kv["MainPID"]
    rows=subprocess.check_output(["/usr/bin/ss","-H","-ltnp","sport = :19438"],
                                 env=ENV,timeout=5).decode().splitlines()
    need(len(rows)==1 and len(rows[0].split())>=5 and
         rows[0].split()[3]=="127.0.0.1:19438" and
         set(re.findall(r"pid=([0-9]+)",rows[0]))=={pid},
         "LOOPBACK_LISTENER_IDENTITY_MISMATCH")


def smoke():
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs):
            return None
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    token=credentials()["Leaner_01"]
    def get(key):
        expected_listener()
        headers={"Authorization":"Bearer "+key} if key else {}
        req=urllib.request.Request("http://127.0.0.1:19438/api/v1/status/ADMIN-PROBE",headers=headers)
        try:
            with opener.open(req,timeout=2) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code
    for _ in range(12):
        try:
            if (get(None),get(token))==(401,503):
                expected_listener()
                return
        except (OSError,RuntimeError):
            pass
        time.sleep(0.5)
    raise RuntimeError("LOOPBACK_SMOKE_FAILED")

def apply(rev,previous):
    manager_absent()
    need(not exists(PENDING),"INTERRUPTED_PATCH_RECONCILE")
    a=approved(rev)
    old=current()
    need(old==previous,"ACTIVE_REVISION_CAS_MISMATCH")
    installed=managed_unit()
    need(installed==(old is not None),"PARTIAL_API_INSTALL_RECONCILE")
    if installed:
        smoke()
    else:
        with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1",19438))
    credentials()
    write(PENDING,canon({"revision":rev,"previous":old,"approval_sha256":sha(canon(a))}))
    try:
        set_current(rev)
        if not installed:
            write(UNITPATH,UNIT_BYTES,0o644)
        sysctl("daemon-reload")
        need(managed_unit(),"MANAGED_UNIT_MISSING")
        sysctl("restart" if installed else "start",UNIT)
        manager_absent()
        smoke()
        sysctl("enable",UNIT)
        # Retain the journal until dispatch has durably recorded the receipt.
    except Exception:
        # Restore only the previous approved pointer; retain the pending journal.
        sysctl("stop",UNIT,check=False)
        set_current(old)
        if installed:
            sysctl("start",UNIT,check=False)
        raise RuntimeError("PATCH_FAILED_RECONCILE") from None
    return {"status":"API_RELEASE_ACTIVATED_LOOPBACK","revision":rev,
            "approval_sha256":sha(canon(a)),"auth_probe":[401,503],
            "compiler_admission":False,"proof_evidence":False}

def dispatch(req):
    need(isinstance(req,dict) and req.get("schema")=="spinal-admin-request-v1"
         and isinstance(req.get("request_id"),str) and ID.fullmatch(req["request_id"]),
         "INVALID_REQUEST")
    common={"schema","request_id","operation"}
    if req.get("operation")=="STATUS":
        need(set(req)==common,"INVALID_STATUS_FIELDS")
        return {"status":"ADMIN_BROKER_REACHED","active_revision":current(),
                "manager_socket_present":exists(MANAGER),
                "pending_reconciliation":exists(PENDING),
                "api_active":sysctl("is-active",UNIT,check=False).returncode==0,
                "compiler_admission_by_broker":False,"proof_evidence":False}
    need(req.get("operation")=="APPLY_APPROVED_API" and
         set(req)==common|{"revision","expected_active_revision"},"OPERATION_NOT_ALLOWED")
    old=req["expected_active_revision"]
    need(old is None or isinstance(old,str) and SHA.fullmatch(old),"INVALID_EXPECTED_REVISION")
    receipt=RECEIPTS/(req["request_id"]+".json")
    if exists(receipt):
        r=json.loads(read(receipt,True))
        need(r["request_sha256"]==sha(canon(req)),"REQUEST_ID_CONFLICT")
        return r["result"]
    try:
        result=apply(req["revision"],old)
    except (RuntimeError,OSError,ValueError,subprocess.SubprocessError) as e:
        reason=str(e) if isinstance(e,RuntimeError) else "ADMIN_PATCH_RECONCILE"
        result={"status":"BLOCKED","reason":reason if re.fullmatch(r"[A-Z0-9_]{3,96}",reason) else "ADMIN_OPERATION_BLOCKED",
                "compiler_admission":False,"proof_evidence":False}
    write(receipt,canon({"request_sha256":sha(canon(req)),"result":result}))
    if result["status"]=="API_RELEASE_ACTIVATED_LOOPBACK":
        PENDING.unlink()
        syncdir(STATE)
    return result

def serve_one():
    root_host()
    with socket.socket(fileno=os.dup(0)) as conn:
        _,uid,_=struct.unpack("3i",conn.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
        need(uid==account(RUNNER).pw_uid,"CALLER_UID_REJECTED")
        conn.settimeout(5)
        with conn.makefile("rb") as f:
            raw=f.readline(4097)
        need(0<len(raw)<=4096 and raw.endswith(b"\n"),"REQUEST_SIZE")
        req=json.loads(raw)
        fd=os.open(STATE/"operation.lock",os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
        try:
            s=os.fstat(fd)
            need(stat.S_ISREG(s.st_mode) and s.st_uid==0 and not s.st_mode&0o077,"UNSAFE_LOCK")
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            result=dispatch(req)
        finally:
            os.close(fd)
        conn.sendall(canon(result)+b"\n")

def main():
    root_host()
    for p in (ROOT,RELEASES,STATE,APPROVALS,RECEIPTS):
        directory(p)
    p=argparse.ArgumentParser()
    sub=p.add_subparsers(dest="cmd",required=True)
    sub.add_parser("serve-one")
    sub.add_parser("provision")
    a=sub.add_parser("approve")
    a.add_argument("revision")
    a.add_argument("stage",type=Path)
    x=p.parse_args()
    if x.cmd=="serve-one":
        try:
            serve_one()
        except Exception:
            # No exception text, source, key or secret may enter caller response.
            try:
                os.write(1,canon({"status":"BLOCKED","reason":"ADMIN_REQUEST_FAILED_RECONCILE",
                                  "compiler_admission":False,"proof_evidence":False})+b"\n")
            except OSError:
                pass
    elif x.cmd=="provision":
        provision()
    else:
        approve(x.revision,x.stage)

if __name__=="__main__":
    os.umask(0o077)
    main()

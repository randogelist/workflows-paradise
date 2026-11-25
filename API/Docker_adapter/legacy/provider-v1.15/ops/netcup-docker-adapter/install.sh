#!/usr/bin/env bash
# Explicit administrator bootstrap; no proof compilation or API replacement.
set -euo pipefail
umask 077
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
[[ "$(id -u)" == 0 && "$(hostname -s)" == v2202607376101477840 ]] || exit 1
[[ $# == 1 && "$1" =~ ^[0-9a-f]{40}$ ]] || exit 1
rev="$1"
base="$(cd "$(dirname "$0")" && pwd)"
stage="$(cd "$base/../.." && pwd)"
[[ "$stage" == /root/spinal-manual/spinal-"$rev"-* ]] || { echo EXACT_OPERATOR_STAGE_REQUIRED; exit 1; }
for c in python3 systemctl systemd-analyze runuser docker curl zstd tar; do
    command -v "$c" >/dev/null || { echo "MISSING_TOOL=$c"; exit 1; }
done
systemctl is-active --quiet spinal-admin-broker.socket || { echo ADMIN_BROKER_NOT_ACTIVE; exit 1; }
[[ -S /run/docker.sock && "$(stat -c %u /run/docker.sock)" == 0 ]] || { echo ROOT_DOCKER_SOCKET_UNAVAILABLE; exit 1; }
systemctl is-active --quiet docker.service || { echo DOCKER_SERVICE_NOT_ACTIVE; exit 1; }
python3 -I - <<'PY'
import socket,struct
with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as s:
    s.settimeout(5)
    s.connect("/run/docker.sock")
    _,uid,_=struct.unpack("3i",s.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
    assert uid==0,"DOCKER_DAEMON_UID_MISMATCH"
    s.sendall(b"GET /_ping HTTP/1.0\r\nHost: localhost\r\n\r\n")
    data=b""
    while len(data)<8192:
        x=s.recv(4096)
        if not x: break
        data+=x
    head,sep,body=data.partition(b"\r\n\r\n")
    assert sep and head.split(b"\r\n",1)[0].split()[1]==b"200" and body.strip()==b"OK","DOCKER_PING_FAILED"
print("LOCAL_DOCKER_ENGINE_PREFLIGHT_PASS")
PY
[[ ! -e /run/spinal/native-manager-v5.sock && ! -L /run/spinal/native-manager-v5.sock ]] || { echo ACTIVE_MANAGER_REVIEW_REQUIRED; exit 1; }
for g in root sudo wheel docker lxd libvirt; do
    if id -nG spinal-runner | tr ' ' '\n' | grep -Fxq "$g"; then echo PRIVILEGED_RUNNER_REJECTED; exit 1; fi
done
[[ "$(id -u spinal-runner)" != 0 ]] || exit 1
group="$(id -gn spinal-runner)"
[[ "$group" =~ ^[a-z_][a-z0-9_-]*$ ]] || exit 1
if runuser -u spinal-runner -- test -w /run/docker.sock; then echo RUNNER_DOCKER_SOCKET_ACCESS_REJECTED; exit 1; fi
for unit in spinal-docker-adapter.socket spinal-docker-adapter@.service spinal-docker-build-leaner.service; do
    [[ ! -e "/etc/systemd/system/$unit" && ! -L "/etc/systemd/system/$unit" ]] || { echo EXISTING_DOCKER_ADAPTER_REVIEW_REQUIRED; exit 1; }
done
[[ ! -e /run/spinal-docker-adapter && ! -L /run/spinal-docker-adapter ]] || exit 1
python3 -I - "$stage" "$rev" <<'PY'
import ast,hashlib,json,os,pathlib,re,stat,sys
s=pathlib.Path(sys.argv[1]); rev=sys.argv[2]
root=pathlib.Path("/opt/spinal/docker-adapter")
state=pathlib.Path("/var/lib/spinal/docker-adapter")
def need(ok,reason):
    if not ok: raise SystemExit(reason)
def directory(p,mode):
    p.mkdir(mode=mode,exist_ok=True)
    a=p.lstat()
    need(stat.S_ISDIR(a.st_mode) and a.st_uid==0 and not a.st_mode&0o022,"UNSAFE_INSTALL_DIRECTORY")
def read(p):
    a=p.lstat()
    need(stat.S_ISREG(a.st_mode) and a.st_uid==0 and not a.st_mode&0o022 and a.st_size<=2*1024*1024,"UNSAFE_INSTALL_FILE")
    return p.read_bytes()
def write(p,b,mode=0o600):
    with os.fdopen(os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),"wb") as f:
        os.fchmod(f.fileno(),mode); f.write(b); f.flush(); os.fsync(f.fileno())
need(not root.exists() and not root.is_symlink() and not state.exists() and not state.is_symlink(),"EXISTING_ADAPTER_STATE_RECONCILE")
manifest={}
for line in read(pathlib.Path("/root")/(s.name+".git-tree.txt")).decode("ascii").splitlines():
    m=re.fullmatch(r"100(?:644|755) blob ([0-9a-f]{40})\t([A-Za-z0-9_./+@-]+)",line)
    need(m is not None and m.group(2) not in manifest,"INVALID_GIT_TREE")
    manifest[m.group(2)]=m.group(1)
d="ops/netcup-docker-adapter/"
files=(d+"adapter.py",d+"caller.py",d+"install.sh",d+"spinal-docker-adapter.socket",
       d+"spinal-docker-adapter@.service",d+"spinal-docker-build-leaner.service",
       d+"Dockerfile.archive-smoke","ops/netcup-manual/build-leaner.sh",
       "ops/netcup-manual/Dockerfile.leaner","ops/netcup-manual/toolchain-lock.json")
payload={}
for n in files:
    f=s/n
    for p in f.parents:
        if p==s: break
        a=p.lstat(); need(stat.S_ISDIR(a.st_mode) and a.st_uid==0 and not a.st_mode&0o022,"UNSAFE_STAGE_PATH")
    b=read(f)
    need(manifest.get(n)==hashlib.sha1(b"blob "+str(len(b)).encode()+b"\x00"+b).hexdigest(),"INSTALL_GIT_BLOB_MISMATCH")
    if n.endswith(".py"): ast.parse(b.decode("utf-8"))
    payload[n]=b
lock=json.loads(payload["ops/netcup-manual/toolchain-lock.json"])
need(lock["toolchain"]=="leanprover/lean4:v4.33.0" and lock["mathlib"] is False and lock["admission_enabled"] is False,"TOOLCHAIN_POLICY")
directory(pathlib.Path("/opt/spinal"),0o755)
directory(root,0o700)
directory(root/"releases",0o700)
release=root/"releases"/rev
directory(release,0o700)
directory(pathlib.Path("/var/lib/spinal"),0o700)
directory(state,0o700)
for p in (state/"requests",state/"archives",state/"docker-config",pathlib.Path("/var/lib/spinal/manual-bootstrap")):
    directory(p,0o700)
    need(not p.lstat().st_mode&0o077,"PRIVATE_STATE_REQUIRED")
write(root/"adapter.py",payload[d+"adapter.py"])
write(root/"revision",(rev+"\n").encode())
members={}
for n in (d+"Dockerfile.archive-smoke","ops/netcup-manual/build-leaner.sh","ops/netcup-manual/Dockerfile.leaner","ops/netcup-manual/toolchain-lock.json"):
    p=release/n
    p.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    write(p,payload[n])
    members[n]=hashlib.sha256(payload[n]).hexdigest()
write(root/"approved.json",json.dumps({"revision":rev,"members":members},sort_keys=True,separators=(",",":")).encode())
print("DOCKER_RELEASE_INPUTS_APPROVED="+rev)
PY
bash -n "$base/../netcup-manual/build-leaner.sh"
tmp="$(mktemp -d)"
trap 'rm -rf -- "$tmp"' EXIT
sed "s/@RUNNER_GROUP@/$group/" "$base/spinal-docker-adapter.socket" > "$tmp/spinal-docker-adapter.socket"
sed "s/@REVISION@/$rev/g" "$base/spinal-docker-build-leaner.service" > "$tmp/spinal-docker-build-leaner.service"
install -m 0644 -o root -g root "$tmp/spinal-docker-adapter.socket" /etc/systemd/system/spinal-docker-adapter.socket
install -m 0644 -o root -g root "$base/spinal-docker-adapter@.service" /etc/systemd/system/spinal-docker-adapter@.service
install -m 0644 -o root -g root "$tmp/spinal-docker-build-leaner.service" /etc/systemd/system/spinal-docker-build-leaner.service
systemd-analyze verify /etc/systemd/system/spinal-docker-adapter.socket /etc/systemd/system/spinal-docker-adapter@.service /etc/systemd/system/spinal-docker-build-leaner.service
systemctl daemon-reload
systemctl start spinal-docker-adapter.socket
runuser -u spinal-runner -- python3 -I - <<'PY'
import json,socket
req={"schema":"spinal-docker-request-v1","request_id":"DOCKER-INSTALL-PROBE","operation":"DOCKER_STATUS"}
with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as s:
    s.settimeout(20)
    s.connect("/run/spinal-docker-adapter/control.sock")
    s.sendall(json.dumps(req).encode()+b"\n")
    with s.makefile("rb") as f: r=json.loads(f.readline(65537))
assert r.get("status")=="DOCKER_ENGINE_REACHED" and r.get("proof_evidence") is False,r
print(json.dumps(r,sort_keys=True))
PY
systemctl enable spinal-docker-adapter.socket
echo DOCKER_ADAPTER_INSTALL_PASS
echo COMPILER_ADMISSION=DISABLED

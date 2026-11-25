#!/usr/bin/env bash
# Operator authorizes one pinned performance build, never CI compilation.
set -euo pipefail
umask 077
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
[[ "$(id -u)" == 0 && "$(hostname -s)" == v2202607376101477840 ]] || exit 1
[[ $# == 1 && "$1" =~ ^[a-f0-9]{40}$ ]] || exit 1
rev="$1"
base="$(cd "$(dirname "$0")" && pwd)"
stage="$(cd "$base/../.." && pwd)"
[[ "$stage" == /root/spinal-manual/spinal-"$rev"-* ]] || exit 1
[[ -S /run/docker.sock && ! -e /run/spinal/native-manager-v5.sock && ! -L /run/spinal/native-manager-v5.sock ]] || { echo DOCKER_OR_MANAGER_GATE_BLOCKED; exit 1; }
systemctl is-active --quiet spinal-docker-adapter.socket
[[ "$(systemctl show -p ActiveState --value spinal-docker-build-leaner.service)" == active && "$(systemctl show -p SubState --value spinal-docker-build-leaner.service)" == exited ]] || { echo BASE_IMAGE_BUILD_NOT_COMPLETE; exit 1; }
python3 -I - "$stage" "$rev" <<'PY'
import ast,hashlib,json,os,pathlib,re,stat,sys
stage=pathlib.Path(sys.argv[1]); rev=sys.argv[2]; prefix="ops/netcup-mathlib-perf/"
def need(ok,msg):
    if not ok: raise SystemExit(msg)
def directory(p,mode):
    p.mkdir(mode=mode,exist_ok=True)
    s=p.lstat(); need(stat.S_ISDIR(s.st_mode) and s.st_uid==0 and not s.st_mode&0o022,"UNSAFE_DIRECTORY")
    if mode==0o700: need(not s.st_mode&0o077,"PRIVATE_DIRECTORY_REQUIRED")
def read(p):
    s=p.lstat(); need(stat.S_ISREG(s.st_mode) and s.st_uid==0 and not s.st_mode&0o022 and s.st_size<=2*1024*1024,"UNSAFE_FILE")
    return p.read_bytes()
def write(p,b,mode=0o600):
    with os.fdopen(os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),"wb") as f:
        os.fchmod(f.fileno(),mode); f.write(b); f.flush(); os.fsync(f.fileno())
manifest={}
for row in read(pathlib.Path("/root")/(stage.name+".git-tree.txt")).decode("ascii").splitlines():
    m=re.fullmatch(r"100(?:644|755) blob ([0-9a-f]{40})\t([A-Za-z0-9_./+@-]+)",row)
    need(m is not None and m.group(2) not in manifest,"INVALID_GIT_TREE")
    manifest[m.group(2)]=m.group(1)
files=("Dockerfile","profile-lock.json","provision.sh","direct-lean.sh","ProbeNarrow.lean","ProbeFull.lean","run.py","spinal-mathlib-perf-v2@.service")
payload={}
for n in files:
    b=read(stage/prefix/n)
    need(manifest.get(prefix+n)==hashlib.sha1(b"blob "+str(len(b)).encode()+b"\x00"+b).hexdigest(),"GIT_BLOB_MISMATCH")
    if n.endswith(".py"): ast.parse(b.decode("utf-8"))
    payload[n]=b
root=pathlib.Path("/opt/spinal/mathlib-perf")
directory(root,0o700); directory(root/"releases",0o700)
release=root/"releases"/rev
need(not release.exists() and not release.is_symlink(),"EXISTING_PROFILE_RELEASE_RECONCILE")
release.mkdir(mode=0o700)
for n,b in payload.items(): write(release/n,b)
state=pathlib.Path("/var/lib/spinal/mathlib-perf")
# Keep private logs behind the existing SPINAL root. Publish only non-secret receipts.
directory(state,0o755)
directory(state/"private",0o700); directory(state/"private"/rev,0o700)
observations=pathlib.Path("/var/lib/spinal-mathlib-observations")
directory(observations,0o755)
os.chmod(observations,0o755)
directory(observations/rev,0o755)
os.chmod(observations/rev,0o755)
unit=pathlib.Path("/etc/systemd/system/spinal-mathlib-perf-v2@.service")
if unit.exists() or unit.is_symlink(): need(read(unit)==payload["spinal-mathlib-perf-v2@.service"],"EXISTING_PROFILE_UNIT_CONFLICT")
else: write(unit,payload["spinal-mathlib-perf-v2@.service"],0o644)
print("MATHLIB_PROFILE_RELEASE_APPROVED="+rev)
PY
bash -n "$base/provision.sh"
sh -n "$base/direct-lean.sh"
systemd-analyze verify /etc/systemd/system/spinal-mathlib-perf-v2@.service
systemctl daemon-reload
runuser -u spinal-runner -- test -x "/var/lib/spinal-mathlib-observations/$rev"
echo MATHLIB_OBSERVATION_TRAVERSAL_PASS
systemctl start --no-block "spinal-mathlib-perf-v2@$rev.service"
echo MATHLIB_PROFILE_BUILD_REQUEST_ACCEPTED
echo COMPILER_ADMISSION=DISABLED
echo PROOF_EVIDENCE=NONE

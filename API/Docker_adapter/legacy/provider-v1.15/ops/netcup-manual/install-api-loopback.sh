#!/usr/bin/env bash
# Explicit root operator installation of isolated loopback ingress only.
set -euo pipefail
umask 077
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
[[ "$(id -u)" == 0 && "$(hostname -s)" == v2202607376101477840 ]] || { echo NETCUP_ADMIN_REQUIRED; exit 1; }
[[ $# == 1 && "$1" =~ ^[0-9a-f]{40}$ ]] || { echo EXACT_REVISION_REQUIRED; exit 1; }
rev="$1"
base="$(cd "$(dirname "$0")" && pwd)"
[[ "$base" == /root/spinal-manual/spinal-"$rev"-*/ops/netcup-manual ]] || { echo REVIEWED_STAGE_REQUIRED; exit 1; }
src="$base/../netcup-native-api/candidate-v5"
[[ ! -e /run/spinal/native-manager-v5.sock && ! -L /run/spinal/native-manager-v5.sock ]] || { echo ACTIVE_MANAGER_REVIEW_REQUIRED; exit 1; }
python3 -I - "$src" <<'PY'
import ast,json,sys,pathlib
p=pathlib.Path(sys.argv[1])
ast.parse((p/"native_v5.py").read_text())
o=json.loads((p/"openapi.json").read_text())
assert set(o["paths"])=={"/api/v1/feed","/api/v1/status/{request_id}","/api/v1/reset_target","/api/v1/reset_local","/api/v1/supply_identity"}
PY
unit=spinal-native-v5.service
dest="/opt/spinal/manual-api/$rev"
conf=/etc/spinal-native-v5
unitpath="/etc/systemd/system/$unit"
# Refuse replacing an installed service or using an occupied port.
[[ ! -e "$unitpath" && ! -L "$unitpath" && "$(systemctl show -p LoadState --value "$unit")" == not-found ]] || { echo EXISTING_SERVICE_REVIEW_REQUIRED; exit 1; }
if ss -H -ltn 'sport = :19438' | grep -q .; then echo PORT_19438_OCCUPIED; exit 1; fi
for account in spinal-native-v5 spinal-native-manager; do
    getent passwd "$account" >/dev/null || useradd --system --user-group --no-create-home --shell /usr/sbin/nologin "$account"
    [[ "$(id -u "$account")" != 0 ]] || exit 1
    for g in root sudo wheel docker lxd libvirt; do
        if id -nG "$account" | tr ' ' '\n' | grep -Fxq "$g"; then echo PRIVILEGED_ACCOUNT_REJECTED; exit 1; fi
    done
done
install -d -m 0755 -o root -g root /opt/spinal/manual-api
[[ ! -L /opt/spinal/manual-api && "$(stat -c %u /opt/spinal/manual-api)" == 0 ]] || exit 1
mkdir -m 0755 "$dest"
install -m 0644 -o root -g root "$src/native_v5.py" "$dest/native_v5.py"
install -m 0644 -o root -g root "$src/openapi.json" "$dest/openapi.json"
install -d -m 0700 -o root -g root "$conf"
[[ ! -L "$conf" && "$(stat -c %u "$conf")" == 0 ]] || exit 1
# No secret is printed or committed. Existing credentials are not overwritten.
python3 -I - "$conf" "$(id -u spinal-native-manager)" <<'PY'
import hashlib,json,os,pathlib,secrets,stat,sys
p=pathlib.Path(sys.argv[1])
t=p/"tokens.json"; h=p/"principals.json"; e=p/"manager.env"
def write(path,data):
    with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),"wb") as f:
        f.write(data); f.flush(); os.fsync(f.fileno())
def safe(path):
    s=path.lstat()
    return stat.S_ISREG(s.st_mode) and s.st_uid==0 and not s.st_mode & 0o077
if not any(x.exists() or x.is_symlink() for x in (t,h,e)):
    tokens={f"Leaner_{i:02d}":secrets.token_urlsafe(32) for i in range(1,9)}
    principals=[{"principal_id":f"GPT-{k}","worker_id":k,
                 "token_sha256":hashlib.sha256(v.encode("ascii")).hexdigest()}
                for k,v in tokens.items()]
    write(t,json.dumps(tokens).encode())
    write(h,json.dumps({"schema":"spinal-native-principals-v1","principals":principals}).encode())
    write(e,("MANAGER_UID="+sys.argv[2]+"\n").encode())
else:
    assert all(safe(x) for x in (t,h,e)), "PARTIAL_OR_UNSAFE_CREDENTIALS"
    tokens=json.loads(t.read_text()); principals=json.loads(h.read_text())
    assert set(tokens)=={f"Leaner_{i:02d}" for i in range(1,9)}
    assert len(set(tokens.values()))==8
    assert principals=={"schema":"spinal-native-principals-v1","principals":[
        {"principal_id":f"GPT-{k}","worker_id":k,"token_sha256":hashlib.sha256(v.encode("ascii")).hexdigest()} for k,v in tokens.items()]}
    assert e.read_text()=="MANAGER_UID="+sys.argv[2]+"\n"
print("EIGHT_PRIVATE_API_CREDENTIALS_READY; VALUES_NOT_PRINTED")
PY
tmp="$(mktemp "$dest/service.XXXXXX")"
sed "s|/opt/spinal/native-v5/native_v5.py|$dest/native_v5.py|" "$src/spinal-native-v5.service.example" > "$tmp"
grep -Fq "$dest/native_v5.py" "$tmp"
install -m 0644 -o root -g root "$tmp" "$unitpath"
rm -f -- "$tmp"
systemctl daemon-reload
passed=0
trap 'if [[ "$passed" != 1 ]]; then systemctl stop "$unit" || true; echo LOOPBACK_SMOKE_FAILED_RETAINED; fi' EXIT
systemctl start "$unit"
python3 -I - "$conf/tokens.json" <<'PY'
import json,sys,urllib.request,urllib.error,time
p="http://127.0.0.1:19438/api/v1/status/BOOTSTRAP-PROBE"
key=json.load(open(sys.argv[1]))["Leaner_01"]
def status(token):
    req=urllib.request.Request(p,headers=({"Authorization":"Bearer "+token} if token else {}))
    try:
        with urllib.request.urlopen(req,timeout=3) as r: return r.status
    except urllib.error.HTTPError as e:
        return e.code
for _ in range(15):
    try:
        a,b=status(None),status(key)
        assert (a,b)==(401,503),(a,b)
        print("LOOPBACK_AUTH_GATE=PASS; AUTHENTICATED_MANAGER_UNAVAILABLE=503")
        break
    except (urllib.error.URLError,ConnectionError):
        time.sleep(1)
else:
    raise SystemExit("LOOPBACK_UNREACHABLE")
PY
systemctl is-active --quiet "$unit"
systemctl enable "$unit"
passed=1
echo "API_LOOPBACK_INSTALLED=$rev"
echo "PUBLIC_HTTPS=NOT_CONFIGURED; MANAGER=NOT_IMPLEMENTED; COMPILER_ADMISSION=DISABLED"

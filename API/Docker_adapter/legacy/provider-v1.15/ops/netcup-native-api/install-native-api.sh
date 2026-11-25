#!/usr/bin/env bash
# Administrator-only. No proxy, compiler, Docker or CI modifications.
set -euo pipefail
[[ "$(id -u)" == 0 && "$(hostname -s)" == v2202607376101477840 ]] ||
  { echo AUTHORIZED_NETCUP_ADMIN_REQUIRED; exit 1; }
base="$(cd "$(dirname "$0")" && pwd)"
python3 -I - "$base/native_api.py" "$base/smoke-test.py" <<'PY'
import ast, sys
from pathlib import Path
for p in sys.argv[1:]:
    ast.parse(Path(p).read_text(encoding="utf-8"))
print("STATIC_SYNTAX=PASS; LEAN_EXECUTION=NONE")
PY
if ! systemctl is-active --quiet spinal-native-api.service; then
  if ss -H -ltn 'sport = :19435' | grep -q .; then
    echo PORT_19435_ALREADY_IN_USE; exit 1
  fi
fi
getent passwd spinal-native >/dev/null ||
  useradd --system --user-group --no-create-home --shell /usr/sbin/nologin spinal-native
[[ "$(id -u spinal-native)" != 0 ]] || exit 1
for group in root sudo wheel docker lxd libvirt spinal-relay spinal-control; do
  if id -nG spinal-native | tr ' ' '\n' | grep -Fxq "$group"; then
    echo PRIVILEGED_API_ACCOUNT_REJECTED; exit 1
  fi
done
install -d -m 0755 -o root -g root /opt/spinal/native-api
install -d -m 0700 -o root -g root /etc/spinal-native-api
install -m 0644 -o root -g root "$base/native_api.py" /opt/spinal/native-api/native_api.py
# Separate credentials; retain the v1 smoke key and ledger unchanged.
python3 -I - <<'PY'
import json, os, secrets, stat
from pathlib import Path
p=Path("/etc/spinal-native-api/lane-keys.json")
keys={f"Leaner_{i:02d}":secrets.token_urlsafe(32) for i in range(1,9)}
try:
    fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
except FileExistsError:
    st=p.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_uid!=0 or st.st_mode & 0o077:
        raise SystemExit("UNSAFE_LANE_KEY_FILE")
    old=json.loads(p.read_text())
    if set(old)!=set(keys) or len(set(old.values()))!=8 or not all(isinstance(v,str) and len(v)==43 for v in old.values()):
        raise SystemExit("INVALID_EXISTING_LANE_KEYS")
else:
    with os.fdopen(fd,"w") as f:
        json.dump(keys,f)
        f.flush()
        os.fsync(f.fileno())
print("LANE_SMOKE_KEYS=8; SECRETS_NOT_PRINTED")
PY
install -m 0644 -o root -g root "$base/spinal-native-api.service" /etc/systemd/system/spinal-native-api.service
systemctl daemon-reload
systemctl enable spinal-native-api.service
systemctl restart spinal-native-api.service
systemctl is-active --quiet spinal-native-api.service
for i in 1 2 3 4 5; do
  if ss -H -ltn 'sport = :19435' | grep -Fq '127.0.0.1:19435'; then break; fi
  sleep 1
done
python3 -I "$base/smoke-test.py"
echo "Existing HTTPS service (inspect only):"
ss -ltnp 'sport = :443' || true
echo "NATIVE_API_LOOPBACK_TEST_COMPLETE; COMPILER_ADMISSION=DISABLED"
echo "No reverse proxy configuration was changed."
echo "Never paste /etc/spinal-native-api/lane-keys.json into chat or Git."

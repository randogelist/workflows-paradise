#!/usr/bin/env bash
# Independent administrator bootstrap only. No compiler, Docker create or CI.
set -euo pipefail
[[ "$(id -u)" == 0 && "$(hostname -s)" == v2202607376101477840 ]]
[[ $# == 0 ]]
id spinal-control >/dev/null
test -x /usr/bin/docker
test -x /usr/bin/python3
BASE="$(cd "$(dirname "$0")" && pwd)"
python3 -I - "$BASE" <<'PY'
import ast, hashlib, json, sys
from pathlib import Path
base = Path(sys.argv[1])
for name in ("manager.py", "backend-client.py"):
    ast.parse((base / name).read_text(), filename=name)
cfg = json.loads((base / "manager.example.json").read_text())
assert cfg["live_admission"] is False and cfg["smoke_enabled"] is False
assert hashlib.sha256((base.parent / "worker.sh").read_bytes()).hexdigest() == cfg["wrapper_sha256"]
current = json.loads(Path("/etc/spinal-netcup/control.json").read_text())
assert current["admission_enabled"] is False, "Existing admission must stay disabled"
PY
install -d -o root -g root -m 0755 /opt/spinal/container-manager /opt/spinal/bin
install -d -o root -g root -m 0700 /etc/spinal-container-manager /etc/spinal-container-manager/docker-cli /var/lib/spinal-container-manager
install -o root -g root -m 0644 "$BASE/manager.py" /opt/spinal/container-manager/manager.py
install -o root -g root -m 0555 "$BASE/../worker.sh" /opt/spinal/container-manager/worker.sh
install -o root -g root -m 0555 "$BASE/backend-client.py" /opt/spinal/bin/container-backend-candidate
if [[ ! -e /etc/spinal-container-manager/manager.json ]]; then
  install -o root -g root -m 0600 "$BASE/manager.example.json" /etc/spinal-container-manager/manager.json
fi
install -o root -g root -m 0644 "$BASE/spinal-container-manager.service" /etc/systemd/system/spinal-container-manager.service
systemctl daemon-reload
# Do not start the service or modify the existing gateway config automatically.
echo MANAGER_CANDIDATE_INSTALLED_NOT_STARTED
echo ADMISSION_DISABLED

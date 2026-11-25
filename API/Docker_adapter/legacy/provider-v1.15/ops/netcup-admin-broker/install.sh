#!/usr/bin/env bash
# Explicit root operator bootstrap. No Lean or Docker execution.
set -euo pipefail
umask 077
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
[[ "$(id -u)" == 0 && "$(hostname -s)" == v2202607376101477840 ]] || exit 1
[[ $# == 1 && "$1" =~ ^[0-9a-f]{40}$ ]] || exit 1
rev="$1"
base="$(cd "$(dirname "$0")" && pwd)"
stage="$(cd "$base/../.." && pwd)"
[[ "$stage" == /root/spinal-manual/spinal-"$rev"-* ]] || exit 1
for cmd in python3 ss systemctl systemd-analyze runuser; do command -v "$cmd" >/dev/null || exit 1; done
python3 -I - "$base/broker.py" "$base/caller.py" <<'PY'
import ast,pathlib,sys
for p in sys.argv[1:]:
    ast.parse(pathlib.Path(p).read_text())
PY
for unit in spinal-admin-broker.socket spinal-admin-broker@.service; do
    [[ ! -e "/etc/systemd/system/$unit" && ! -L "/etc/systemd/system/$unit" ]] || { echo EXISTING_BROKER_REVIEW_REQUIRED; exit 1; }
done
[[ ! -e /run/spinal-admin-broker && ! -L /run/spinal-admin-broker ]] || exit 1
for account in spinal-native-v5 spinal-native-manager; do
    getent passwd "$account" >/dev/null || useradd --system --user-group --no-create-home --shell /usr/sbin/nologin "$account"
done
for account in spinal-runner spinal-native-v5 spinal-native-manager; do
    [[ "$(id -u "$account")" != 0 ]] || exit 1
    for g in root sudo wheel docker lxd libvirt; do
        if id -nG "$account" | tr ' ' '\n' | grep -Fxq "$g"; then exit 1; fi
    done
done
group="$(id -gn spinal-runner)"
[[ "$group" =~ ^[a-z_][a-z0-9_-]*$ ]] || exit 1
for p in /opt/spinal /opt/spinal/admin-broker /opt/spinal/admin-broker/releases /var/lib/spinal-admin-broker /var/lib/spinal-admin-broker/approvals /var/lib/spinal-admin-broker/receipts; do
    [[ ! -L "$p" ]] || exit 1
    if [[ ! -e "$p" ]]; then
        case "$p" in /opt/*) mkdir -m 0755 "$p";; *) mkdir -m 0700 "$p";; esac
    fi
    [[ -d "$p" && "$(stat -c %u "$p")" == 0 ]] || exit 1
    mode="$(stat -c %a "$p")"
    (( (8#$mode & 0022) == 0 )) || exit 1
done
[[ ! -e /opt/spinal/admin-broker/broker.py && ! -L /opt/spinal/admin-broker/broker.py ]] || exit 1
install -m 0600 -o root -g root "$base/broker.py" /opt/spinal/admin-broker/broker.py
python3 -I /opt/spinal/admin-broker/broker.py provision
python3 -I /opt/spinal/admin-broker/broker.py approve "$rev" "$stage"
tmp="$(mktemp)"
trap 'rm -f -- "$tmp"' EXIT
sed "s/@RUNNER_GROUP@/$group/" "$base/spinal-admin-broker.socket" > "$tmp"
install -m 0644 -o root -g root "$tmp" /etc/systemd/system/spinal-admin-broker.socket
install -m 0644 -o root -g root "$base/spinal-admin-broker@.service" /etc/systemd/system/spinal-admin-broker@.service
systemd-analyze verify /etc/systemd/system/spinal-admin-broker.socket /etc/systemd/system/spinal-admin-broker@.service
systemctl daemon-reload
systemctl start spinal-admin-broker.socket
runuser -u spinal-runner -- python3 -I - <<'PY'
import json,socket
req={"schema":"spinal-admin-request-v1","request_id":"INSTALL-PROBE","operation":"STATUS"}
with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as s:
    s.settimeout(10)
    s.connect("/run/spinal-admin-broker/control.sock")
    s.sendall(json.dumps(req).encode()+b"\n")
    with s.makefile("rb") as f: r=json.loads(f.readline(8193))
assert r["status"]=="ADMIN_BROKER_REACHED",r
print(json.dumps(r))
PY
systemctl enable spinal-admin-broker.socket
echo ADMIN_BROKER_INSTALL_PASS
echo API_RELEASE_NOT_ACTIVATED
echo COMPILER_ADMISSION=DISABLED

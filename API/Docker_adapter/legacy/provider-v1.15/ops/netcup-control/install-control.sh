#!/usr/bin/env bash
# Administrator-only on the authorized Netcup host. Never run from a CI job.
set -euo pipefail
[[ "$(id -u)" == 0 ]] || { echo "ADMIN_REQUIRED"; exit 1; }
[[ "$(hostname -s)" == "v2202607376101477840" ]] || { echo "WRONG_HOST"; exit 1; }
[[ $# == 1 || $# == 2 ]] || { echo "Usage: install-control.sh RELAY_RUNNER_USER [GITHUB_READ_TOKEN_FILE]"; exit 1; }
runner="$1"
[[ "$runner" =~ ^[a-z_][a-z0-9_-]*$ && "$runner" != root && "$runner" != spinal-control ]] || exit 1
id "$runner" >/dev/null
for privileged in root sudo wheel docker lxd libvirt; do
  if id -nG "$runner" | tr ' ' '\n' | grep -Fxq "$privileged"; then
    echo "PRIVILEGED_RELAY_ACCOUNT_REJECTED"; exit 1
  fi
done
# The runner must be separately provisioned and restricted to the reviewed provider.
# This installer never downloads or registers a GitHub runner and never installs Lean.
base="$(cd "$(dirname "$0")" && pwd)"
getent group spinal-relay >/dev/null || groupadd --system spinal-relay
getent passwd spinal-control >/dev/null || useradd --system --user-group --no-create-home --shell /usr/sbin/nologin spinal-control
usermod -a -G spinal-relay "$runner"
install -d -m 0755 -o root -g root /opt/spinal/netcup-control /opt/spinal/bin
install -d -m 0750 -o root -g spinal-relay /etc/spinal-netcup
install -m 0644 -o root -g root "$base/gateway.py" /opt/spinal/netcup-control/gateway.py
install -m 0755 -o root -g root "$base/relay-client.py" /opt/spinal/bin/control-relay
if [[ ! -e /etc/spinal-netcup/control.json ]]; then
  install -m 0600 -o root -g root "$base/control.example.json" /etc/spinal-netcup/control.json
fi
# The unprivileged service must be able to read its administrator-owned configuration.
chgrp spinal-control /etc/spinal-netcup/control.json
chmod 0640 /etc/spinal-netcup/control.json
# Allow traversal of /etc/spinal-netcup without exposing the read credential.
chmod 0751 /etc/spinal-netcup
if [[ ! -e /etc/spinal-netcup/relay.token ]]; then
  umask 077
  python3 -c 'import secrets; print(secrets.token_hex(32))' > /etc/spinal-netcup/relay.token
fi
chown root:spinal-relay /etc/spinal-netcup/relay.token
chmod 0640 /etc/spinal-netcup/relay.token
if [[ $# == 2 ]]; then
  [[ -f "$2" && ! -L "$2" ]] || exit 1
  install -m 0600 -o root -g root "$2" /etc/spinal-netcup/github-read.token
elif [[ ! -e /etc/spinal-netcup/github-read.token ]]; then
  install -m 0600 -o root -g root /dev/null /etc/spinal-netcup/github-read.token
fi
install -m 0644 -o root -g root "$base/spinal-netcup-control.service" /etc/systemd/system/spinal-netcup-control.service
systemctl daemon-reload
systemctl enable --now spinal-netcup-control.service
systemctl is-active spinal-netcup-control.service
echo "CONTROL_INSTALLED; admission remains disabled until reviewed backend activation."
echo "Restart the dedicated runner service to refresh its group membership."

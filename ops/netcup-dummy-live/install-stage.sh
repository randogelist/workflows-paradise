#!/usr/bin/env bash
# Exact preverified stage -> separate root-owned release. No activation/Lean.
set -euo pipefail
umask 077
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
[[ "$(id -u)" == 0 && "$(hostname -s)" == v2202607376101477840 ]] || exit 1
[[ $# == 1 && "$1" =~ ^[a-f0-9]{40}$ ]] || exit 1
rev="$1"
stage="$(pwd -P)"
[[ "$stage" == /root/spinal-manual/spinal-"$rev"-* && ! -L "$stage" ]] || { echo EXACT_VERIFIED_STAGE_REQUIRED; exit 1; }
base=/opt/spinal/dummy-live/releases
install -d -m 0700 -o root -g root /opt/spinal/dummy-live "$base"
[[ ! -e "$base/$rev" && ! -L "$base/$rev" ]] || { echo RELEASE_ALREADY_STAGED_RECONCILE; exit 1; }
tmp="$(mktemp -d "$base/.stage.XXXXXX")"
trap 'rm -rf -- "$tmp"' EXIT
files=(
  ops/netcup-dummy-live/common.py
  ops/netcup-dummy-live/compile_qfb.py
  ops/netcup-dummy-live/delivery_qfb.py
  ops/netcup-dummy-live/service.py
  ops/netcup-dummy-live/prepare.py
  ops/netcup-dummy-live/README.md
  ops/netcup-construction-snap/snap.py
  ops/netcup-construction-snap/evidence.py
  ops/netcup-construction-snap/source_export.py
  ops/netcup-construction-snap/github_release.py
  ops/netcup-construction-dummy/dummy_protocol.py
  ops/netcup-native-api/candidate-v6/native_v6.py
  ops/netcup-dummy-e2e/live_protocol.py
  ops/netcup-dummy-e2e/run_e2e.py
)
for file in "${files[@]}"; do
    [[ -f "$file" && ! -L "$file" && "$(stat -c %u "$file")" == 0 ]] || exit 1
    install -d -m 0700 "$tmp/$(dirname "$file")"
    install -m 0600 "$file" "$tmp/$file"
    cmp -s "$file" "$tmp/$file"
done
python3 -I - "$tmp" <<'PY'
import ast,pathlib,sys
for p in pathlib.Path(sys.argv[1]).rglob("*.py"):
    ast.parse(p.read_text(encoding="utf-8"),filename=str(p))
PY
printf '%s\n' "$rev" > "$tmp/REVISION"
sync -f "$tmp"
mv -T "$tmp" "$base/$rev"
sync -f "$base"
unit=/etc/systemd/system/spinal-dummy-live.service
[[ ! -e "$unit" && ! -L "$unit" ]] || { echo EXISTING_DUMMY_UNIT_REVIEW_REQUIRED; exit 1; }
install -d -m 0700 -o root -g root /var/lib/spinal/dummy-live
cat > "$unit" <<EOF
[Unit]
Description=SPINAL one-assignment QFB DUMMY live snap test
After=docker.service
Requires=docker.service
[Service]
Type=simple
User=root
Group=root
UMask=0077
ExecStart=/usr/bin/python3 -I $base/$rev/ops/netcup-dummy-live/service.py
Restart=no
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths=/var/lib/spinal/dummy-live
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6
TimeoutStopSec=30
[Install]
WantedBy=multi-user.target
EOF
chmod 0644 "$unit"
systemctl daemon-reload
printf 'DUMMY_RELEASE_STAGED=%s\n' "$base/$rev"
echo SERVICE_NOT_STARTED_OPERATOR_APPROVAL_REQUIRED

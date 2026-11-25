#!/usr/bin/env bash
# Administrator-approved first install only. No compiler or runner changes.
set -euo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
umask 077
[[ "$(id -u)" == 0 && "$(hostname -s)" == v2202607376101477840 ]] || exit 1
base="$(cd "$(dirname "$0")" && pwd)"
[[ "$base" == /var/lib/spinal-native-deploy/*/payload/ops/netcup-native-api ]] || exit 1
getent passwd caddy >/dev/null
[[ -x /usr/bin/caddy ]] || { echo CADDY_BINARY_UNAVAILABLE; exit 1; }
for svc in nginx.service caddy.service apache2.service spinal-native-https.service; do
  if systemctl is-active --quiet "$svc"; then
    echo EXISTING_PROXY_ACTIVE_REVIEW_REQUIRED; exit 1
  fi
done
for port in 80 443; do
  if ss -H -ltn "sport = :$port" | grep -q .; then
    echo PUBLIC_PORT_ALREADY_OCCUPIED; exit 1
  fi
done
[[ "$(getent ahostsv4 randogelion.xyz | awk '{print $1}' | sort -u)" == 159.195.58.17 ]] ||
  { echo DNS_IPV4_MISMATCH; exit 1; }
for p in /etc/spinal-native-https /etc/systemd/system/spinal-native-https.service; do
  [[ ! -e "$p" && ! -L "$p" ]] || { echo EXISTING_TLS_CONFIG_REVIEW_REQUIRED; exit 1; }
done
/usr/bin/caddy validate --config "$base/Caddyfile.bootstrap" --adapter caddyfile
echo CADDY_CONFIG_VALIDATED
bash "$base/install-native-api.sh"
install -d -m 0755 -o root -g root /etc/spinal-native-https
install -m 0644 -o root -g root "$base/Caddyfile.bootstrap" /etc/spinal-native-https/Caddyfile
install -m 0644 -o root -g root "$base/spinal-native-https.service" /etc/systemd/system/spinal-native-https.service
systemctl daemon-reload
success=0
trap 'if [[ "$success" != 1 ]]; then systemctl stop spinal-native-https.service || true; echo HTTPS_FAILED_RETAINED; fi' EXIT
systemctl start spinal-native-https.service
# A bounded real TLS and unauthorized-status check. No insecure TLS fallback.
for i in $(seq 1 20); do
  code=$(curl --noproxy '*' --proto '=https' --connect-timeout 3 --max-time 5 \
    --resolve randogelion.xyz:443:127.0.0.1 -s -o /dev/null -w '%{http_code}' \
    -H 'Accept: application/json' https://randogelion.xyz/api/v1/status 2>/dev/null) || code=000
  if [[ "$code" == 401 ]]; then
    systemctl enable spinal-native-https.service
    success=1
    break
  fi
  sleep 5
done
[[ "$success" == 1 ]] || { echo TLS_OR_AUTH_GATE_NOT_VERIFIED; exit 1; }
echo "HTTPS_LOCAL_CERTIFICATE_AND_UNAUTHORIZED_STATUS=PASS"
echo "NATIVE_SMOKE_FRONTEND_DEPLOYED=PASS"
echo "PUBLIC_CLIENT_CONNECTIVITY=REQUIRES_EXTERNAL_TEST"
echo "COMPILER_ADMISSION=DISABLED; LEAN_EXECUTION=NONE"

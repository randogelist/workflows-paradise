#!/usr/bin/env bash
# Root grants exactly one revision-specific, loopback SSH deployment.
set -euo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
umask 077
[[ "$(id -u)" == 0 && "$(hostname -s)" == v2202607376101477840 ]] || exit 1
[[ $# == 1 && "$1" =~ ^[a-f0-9]{40}$ ]] || { echo EXACT_REVISION_REQUIRED; exit 1; }
rev="$1"
repo=/root/workflows-paradise-provider
root=/var/lib/spinal-native-deploy
runner=spinal-runner
[[ "$(id -u "$runner")" != 0 ]] || exit 1
for g in root sudo wheel docker lxd libvirt; do
  if id -nG "$runner" | tr ' ' '\n' | grep -Fxq "$g"; then exit 1; fi
done
runner_group="$(id -gn "$runner")"
git -C "$repo" cat-file -e "$rev^{commit}"
git -C "$repo" merge-base --is-ancestor "$rev" origin/main
install -d -m 0711 -o root -g root "$root"
[[ ! -L "$root" && "$(stat -c %u "$root")" == 0 ]] || exit 1
dir="$root/$rev"
mkdir -m 0711 "$dir"
mkdir -m 0700 "$dir/payload"
git -C "$repo" archive "$rev" ops/netcup-native-api | tar -x -C "$dir/payload"
approved="$dir/payload/ops/netcup-native-api"
cmp -s "$0" "$approved/authorize-ssh-deploy.sh" || exit 1
for f in deploy-native-https.sh native_api.py install-native-api.sh smoke-test.py \
         Caddyfile.bootstrap spinal-native-https.service spinal-native-api.service; do
  [[ -f "$approved/$f" && ! -L "$approved/$f" ]] || exit 1
done
bash -n "$approved/deploy-native-https.sh"
bash -n "$approved/install-native-api.sh"
python3 -I - "$approved" <<'PY'
import ast,sys
from pathlib import Path
for name in ("native_api.py","smoke-test.py"):
    ast.parse((Path(sys.argv[1])/name).read_text(encoding="utf-8"))
PY
expiry="$(date -u -d '+45 minutes' +%s)"
printf '%s\n' "$expiry" > "$dir/expires"
cat > "$dir/forced-command" <<'WRAPPER'
#!/usr/bin/env bash
set -euo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
umask 077
dir="$(cd "$(dirname "$0")" && pwd)"
rev="${dir##*/}"
[[ "$(id -u)" == 0 && "$(hostname -s)" == v2202607376101477840 ]] || exit 1
[[ "$rev" =~ ^[a-f0-9]{40}$ ]] || exit 1
[[ "${SSH_ORIGINAL_COMMAND:-}" == "spinal-native-deploy-v1 $rev" ]] || exit 1
[[ "${SSH_CONNECTION%% *}" == 127.0.0.1 ]] || exit 1
expiry="$(cat "$dir/expires")"
[[ "$expiry" =~ ^[0-9]+$ && "$(date +%s)" -lt "$expiry" ]] || { echo AUTHORIZATION_EXPIRED; exit 1; }
exec 9>"$dir/deploy.lock"
flock -n 9 || exit 1
mkdir -m 0700 "$dir/consumed" || { echo AUTHORIZATION_ALREADY_USED; exit 1; }
rm -f -- "$dir/client/id_ed25519"
echo "AUTHORIZED_DEPLOYMENT_REVISION=$rev"
set +e
/usr/bin/bash "$dir/payload/ops/netcup-native-api/deploy-native-https.sh"
rc=$?
set -e
printf '%s\n' "$rc" > "$dir/consumed/exit-code"
echo "DEPLOYMENT_EXIT_CODE=$rc"
exit "$rc"
WRAPPER
chmod 0700 "$dir/forced-command"
tmp="$(mktemp -d "$dir/key.XXXXXX")"
trap 'rm -rf -- "$tmp"' EXIT
ssh-keygen -q -t ed25519 -N '' -C "spinal-native-deploy-$rev" -f "$tmp/id_ed25519"
host_pub=/etc/ssh/ssh_host_ed25519_key.pub
[[ -f "$host_pub" && ! -L "$host_pub" && "$(stat -c %u "$host_pub")" == 0 ]] || exit 1
read -r host_alg host_key _ < "$host_pub"
[[ "$host_alg" == ssh-ed25519 && "$host_key" =~ ^[A-Za-z0-9+/=]+$ ]] || exit 1
install -d -m 0750 -o root -g "$runner_group" "$dir/client"
printf '127.0.0.1 %s %s\n' "$host_alg" "$host_key" > "$dir/client/known_hosts"
chown root:"$runner_group" "$dir/client/known_hosts"
chmod 0640 "$dir/client/known_hosts"
install -d -m 0700 -o root -g root /root/.ssh
[[ ! -L /root/.ssh && "$(stat -c %u /root/.ssh)" == 0 ]] || exit 1
ak=/root/.ssh/authorized_keys
[[ ! -L "$ak" ]] || exit 1
if [[ ! -e "$ak" ]]; then install -m 0600 -o root -g root /dev/null "$ak"; fi
[[ -f "$ak" && "$(stat -c %u "$ak")" == 0 ]] || exit 1
chmod 0600 "$ak"
stamp="$(date -u -d "@$expiry" +%Y%m%d%H%M%SZ)"
pub="$(cat "$tmp/id_ed25519.pub")"
printf '\nrestrict,from="127.0.0.1",expiry-time="%s",command="%s/forced-command" %s\n' "$stamp" "$dir" "$pub" >> "$ak"
install -m 0400 -o "$runner" -g "$runner_group" "$tmp/id_ed25519" "$dir/client/id_ed25519"
echo "SSH_ONE_SHOT_AUTHORIZED=$rev"
echo "AUTHORIZATION_EXPIRY_UTC=$stamp"
echo "PRIVATE_KEY_STORED_ON_NETCUP_ONLY"
echo "NO_COMPILER_EXECUTION; NO_SSHD_CONFIG_CHANGE"

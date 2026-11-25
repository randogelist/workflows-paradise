#!/usr/bin/env bash
# Operator-only, exact preverified staged release installation. No activation.
set -euo pipefail
umask 077
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
[[ "$(id -u)" == 0 && "$(hostname -s)" == v2202607376101477840 ]] || exit 1
[[ $# == 1 && "$1" =~ ^[a-f0-9]{40}$ ]] || exit 1
rev="$1"
stage="$(pwd -P)"
[[ "$stage" == /root/spinal-manual/spinal-"$rev"-* && ! -L "$stage" ]] || { echo EXACT_VERIFIED_STAGE_REQUIRED; exit 1; }
python3 -I ops/netcup-construction-snap/static_validate.py "$stage"
base=/opt/spinal/construction-snap/releases
install -d -m 0700 -o root -g root /opt/spinal/construction-snap "$base"
[[ ! -e "$base/$rev" && ! -L "$base/$rev" ]] || { echo RELEASE_ALREADY_STAGED_RECONCILE; exit 1; }
tmp="$(mktemp -d "$base/.stage.XXXXXX")"
trap 'rm -rf -- "$tmp"' EXIT
files=(snap.py journal.py evidence.py source_export.py github_release.py delivery.py native_manager.py serve_manager.py archive-construction.sh Dockerfile.binary-archive README.md)
for f in "${files[@]}"; do
    src="ops/netcup-construction-snap/$f"
    [[ -f "$src" && ! -L "$src" && "$(stat -c %u "$src")" == 0 ]] || exit 1
    install -m 0600 "$src" "$tmp/$f"
    cmp -s "$src" "$tmp/$f"
done
for f in native_v6.py openapi.json; do
    src="ops/netcup-native-api/candidate-v6/$f"
    [[ -f "$src" && ! -L "$src" && "$(stat -c %u "$src")" == 0 ]] || exit 1
    install -m 0600 "$src" "$tmp/$f"
    cmp -s "$src" "$tmp/$f"
done
install -d -m 0700 "$tmp/schemas"
for f in LEANER_CONSTRUCTION_ASSIGNMENT LEANER_CONSTRUCTION_UNCONDITIONAL_FLAG NETCUP_CONSTRUCTION_WORK_AUDIT NETCUP_CONSTRUCTION_PREPARED NETCUP_CONSTRUCTION_FINAL_PASS_RECEIPT NETCUP_CONSTRUCTION_REGISTRY_ADMISSION NETCUP_CONSTRUCTION_RELEASE SPINAL_CONSTRUCTION_PACKAGE_MANIFEST; do
    src="schemas/$f.schema.json"
    [[ -f "$src" && ! -L "$src" && "$(stat -c %u "$src")" == 0 ]] || exit 1
    install -m 0600 "$src" "$tmp/schemas/$f.schema.json"
    cmp -s "$src" "$tmp/schemas/$f.schema.json"
done
printf '%s\n' "$rev" > "$tmp/REVISION"
sync -f "$tmp"
mv -T "$tmp" "$base/$rev"
sync -f "$base"
printf 'CONSTRUCTION_RELEASE_STAGED=%s\n' "$base/$rev"
echo ADMISSION_DISABLED_BACKEND_AND_ACTIVATION_REQUIRED

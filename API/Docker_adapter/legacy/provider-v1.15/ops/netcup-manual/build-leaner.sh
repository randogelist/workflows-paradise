#!/usr/bin/env bash
# Operator-run only on authorized Netcup. No mathematical compilation.
set -euo pipefail
umask 077
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
[[ "$(id -u)" == 0 && "$(hostname -s)" == v2202607376101477840 ]] || { echo NETCUP_ADMIN_REQUIRED; exit 1; }
[[ $# == 1 && "$1" =~ ^[0-9a-f]{40}$ ]] || { echo EXACT_REVISION_REQUIRED; exit 1; }
rev="$1"
base="$(cd "$(dirname "$0")" && pwd)"
[[ "$base" == /root/spinal-manual/spinal-"$rev"-*/ops/netcup-manual || "$base" == "/opt/spinal/docker-adapter/releases/$rev/ops/netcup-manual" ]] || { echo REVIEWED_STAGE_REQUIRED; exit 1; }
[[ ! -e /run/spinal/native-manager-v5.sock && ! -L /run/spinal/native-manager-v5.sock ]] || { echo ACTIVE_MANAGER_REVIEW_REQUIRED; exit 1; }
[[ "$(uname -m)" == x86_64 ]] || { echo PLATFORM_MISMATCH; exit 1; }
for x in docker curl tar zstd python3 sha256sum flock; do command -v "$x" >/dev/null || { echo "MISSING_TOOL=$x"; exit 1; }; done
docker info >/dev/null
root=/var/lib/spinal/manual-bootstrap
install -d -m 0700 -o root -g root "$root"
[[ ! -L "$root" && "$(stat -c %u "$root")" == 0 ]] || exit 1
exec 9>"$root/build.lock"
flock -n 9 || { echo BUILD_ALREADY_RUNNING; exit 1; }
readarray -t lock < <(python3 -I - "$base/toolchain-lock.json" <<'PY'
import json, sys
x=json.load(open(sys.argv[1]))
assert x["toolchain"]=="leanprover/lean4:v4.33.0"
assert x["platform"]=="linux/amd64" and x["mathlib"] is False
assert x["admission_enabled"] is False
print(x["url"]); print(x["sha256"]); print(x["bytes"])
PY
)
[[ "${#lock[@]}" == 3 && "${lock[0]}" == https://github.com/leanprover/lean4/releases/download/v4.33.0/lean-4.33.0-linux.tar.zst && "${lock[1]}" =~ ^[a-f0-9]{64}$ && "${lock[2]}" =~ ^[0-9]+$ ]] || exit 1
archive="$root/lean-4.33.0-linux.tar.zst"
verify_archive() {
    [[ -f "$1" && ! -L "$1" && "$(stat -c %s "$1")" == "${lock[2]}" ]] &&
    printf '%s  %s\n' "${lock[1]}" "$1" | sha256sum -c -
}
if [[ ! -e "$archive" ]]; then
    tmp="$(mktemp "$root/download.XXXXXX")"
    trap 'rm -f -- "$tmp"' EXIT
    curl --fail --location --proto '=https' --tlsv1.2 --retry 2 --output "$tmp" "${lock[0]}"
    verify_archive "$tmp"
    mv -T "$tmp" "$archive"
    trap - EXIT
fi
verify_archive "$archive"
base_lock="$root/ubuntu-base-image.txt"
if [[ ! -e "$base_lock" ]]; then
    docker pull --platform linux/amd64 ubuntu:24.04
    image="$(docker image inspect ubuntu:24.04 --format '{{range .RepoDigests}}{{println .}}{{end}}' | grep -E '^(docker.io/library/)?ubuntu@sha256:[0-9a-f]{64}$' | sort -u)"
    [[ "$image" =~ ^(docker.io/library/)?ubuntu@sha256:[0-9a-f]{64}$ ]] || { echo BASE_DIGEST_UNRESOLVED; exit 1; }
    (set -o noclobber; printf '%s\n' "$image" > "$base_lock")
fi
[[ -f "$base_lock" && ! -L "$base_lock" && "$(stat -c %u "$base_lock")" == 0 ]] || exit 1
image="$(cat "$base_lock")"
[[ "$image" =~ ^(docker.io/library/)?ubuntu@sha256:[0-9a-f]{64}$ ]] || exit 1
docker image inspect "$image" >/dev/null || docker pull --platform linux/amd64 "$image"
ctx="$(mktemp -d "$root/context.XXXXXX")"
trap 'rm -rf -- "$ctx"' EXIT
mkdir -m 0755 "$ctx/toolchain"
tar --zstd -xf "$archive" --strip-components=1 --no-same-owner -C "$ctx/toolchain"
[[ -x "$ctx/toolchain/bin/lean" && -x "$ctx/toolchain/bin/lake" && -d "$ctx/toolchain/lib/lean" ]] || { echo TOOLCHAIN_LAYOUT_MISMATCH; exit 1; }
chmod 0755 "$ctx/toolchain"
[[ -z "$(find "$ctx/toolchain" \( -iname mathlib -o -iname mathlib.olean \) -print -quit)" ]] || { echo MATHLIB_PRESENT; exit 1; }
install -m 0600 "$base/Dockerfile.leaner" "$ctx/Dockerfile"
compiler_sha="$(sha256sum "$ctx/toolchain/bin/lean" | cut -d' ' -f1)"
tag="spinal/leaner:4.33.0-$rev"
if ! docker image inspect "$tag" >/dev/null 2>&1; then
    docker build --platform linux/amd64 --network default --pull=false \
      --build-arg "BASE_IMAGE=$image" \
      --label "org.spinal.provider-revision=$rev" \
      --label "org.spinal.lean-release-sha256=${lock[1]}" \
      --label "org.spinal.base-image=$image" \
      --tag "$tag" "$ctx"
fi
id="$(docker image inspect "$tag" --format '{{.Id}}')"
[[ "$id" =~ ^sha256:[0-9a-f]{64}$ ]] || exit 1
[[ "$(docker image inspect "$id" --format '{{index .Config.Labels "org.spinal.provider-revision"}}')" == "$rev" ]] || exit 1
[[ "$(docker image inspect "$id" --format '{{index .Config.Labels "org.spinal.lean-release-sha256"}}')" == "${lock[1]}" ]] || exit 1
[[ "$(docker image inspect "$id" --format '{{index .Config.Labels "org.spinal.base-image"}}')" == "$image" ]] || exit 1
# Version/inventory smoke on Netcup only; never compile a proof.
opts=(--rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges --pids-limit 64 --user 10000:10000)
actual="$(docker run "${opts[@]}" --entrypoint /usr/bin/sha256sum "$id" /opt/lean/bin/lean | cut -d' ' -f1)"
[[ "$actual" == "$compiler_sha" ]] || { echo COMPILER_BYTES_MISMATCH; exit 1; }
version="$(docker run "${opts[@]}" --entrypoint /opt/lean/bin/lean "$id" --version)"
git_version="$(docker run "${opts[@]}" --entrypoint /usr/bin/git "$id" --version)"
[[ "$git_version" =~ ^git\ version\ [0-9]+\.[0-9]+ ]] || { echo GIT_VERSION_MISMATCH; exit 1; }
packages="$(docker run "${opts[@]}" --entrypoint /usr/bin/dpkg-query "$id" -W | LC_ALL=C sort)"
packages_sha="$(printf '%s\n' "$packages" | sha256sum | cut -d' ' -f1)"
[[ "$version" =~ version[[:space:]]4\.33\.0([,[:space:]]|$) ]] || { echo VERSION_MISMATCH; exit 1; }
python3 -I - "$rev" "$image" "$id" "$compiler_sha" "${lock[1]}" "$version" "$git_version" "$packages_sha" "$root" <<'PY'
import json, sys, pathlib, os
rev,base,image,compiler,asset,version,git_version,packages_sha,root=sys.argv[1:]
data={"status":"LEANER_IMAGE_VERSION_SMOKE_PASS","provider_commit":rev,
      "base_image":base,"image_id":image,"compiler_sha256":compiler,
      "toolchain_asset_sha256":asset,"version":version,"git_version":git_version,
      "os_package_inventory_sha256":packages_sha,
      "proof_evidence":False,"compiler_admission":False,
      "foundation_audit":"NOT_VERIFIED","native_link_abi":"NOT_VERIFIED"}
p=pathlib.Path(root)/("image-"+rev+".json")
raw=(json.dumps(data,sort_keys=True,indent=2)+"\n").encode()
if p.exists():
    assert not p.is_symlink() and p.read_bytes()==raw, "RECEIPT_CONFLICT"
else:
    with os.fdopen(os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),"wb") as f:
        f.write(raw); f.flush(); os.fsync(f.fileno())
print(raw.decode(),end="")
PY
printf '%s\n' "$packages" > "$root/packages-$rev.txt"
[[ "$(sha256sum "$root/packages-$rev.txt" | cut -d' ' -f1)" == "$packages_sha" ]] || exit 1
echo NO_LEANER_ADMISSION

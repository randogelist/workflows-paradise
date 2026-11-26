#!/usr/bin/env bash
set -euo pipefail
test "$(hostname -s)" = v2202607376101477840
test "$(id -u)" = 0
foundation_root=/opt/spinal-test02/foundation
foundation_image=sha256:e26ea40a60ac33aa560df302b1d2c23f2eefdd275bca49354ee61244a0d4eb38
foundation_base=sha256:3fc233b25c67dfe398deec1a216578207735a5c4dbb0b218a53cfe4beb6b0159
foundation_base_tag=spinal/leaner:4.33.0-7c9b9b3b172319cf42356771d7ddb2086aaef26f
docker=(docker --host unix:///var/run/docker.sock)
test "$("${docker[@]}" image inspect --format '{{.Id}}' "$foundation_image")" = "$foundation_image"
test "$("${docker[@]}" image inspect --format '{{.Id}}' "$foundation_base_tag")" = "$foundation_base"
if ! test -f "$foundation_root/READY.json"; then
  test ! -e "$foundation_root"
  staging=$(mktemp -d /opt/spinal-test02/foundation-preparing.XXXXXX)
  container=$("${docker[@]}" create --entrypoint /bin/true "$foundation_image")
  trap '"${docker[@]}" rm "$container" >/dev/null 2>&1 || true' EXIT
  mkdir -p "$staging/toolchain" "$staging/mathlib"
  "${docker[@]}" cp "$container:/opt/lean/." "$staging/toolchain/"
  "${docker[@]}" cp "$container:/opt/mathlib/." "$staging/mathlib/"
  test "$(git -C "$staging/mathlib" rev-parse HEAD)" = db584cd6d46c92f209a44c0f1c829460d327499d
  test "$(cat "$staging/mathlib/lean-toolchain")" = leanprover/lean4:v4.33.0
  test -x "$staging/toolchain/bin/lean"
  chmod -R a+rX "$staging/toolchain"
  printf '%s\n' '{"schema":"test02-foundation-v1","image":"sha256:e26ea40a60ac33aa560df302b1d2c23f2eefdd275bca49354ee61244a0d4eb38","mathlib_commit":"db584cd6d46c92f209a44c0f1c829460d327499d"}' > "$staging/READY.json"
  mv "$staging" "$foundation_root"
fi
test "$(git -C "$foundation_root/mathlib" rev-parse HEAD)" = db584cd6d46c92f209a44c0f1c829460d327499d
test -x "$foundation_root/toolchain/bin/lean"
printf '%s\n' 'TEST02_FOUNDATION_READY=PASS'

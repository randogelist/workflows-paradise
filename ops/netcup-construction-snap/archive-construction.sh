#!/usr/bin/env bash
# Mode-bound v6 archive transport only. Trusted manager must authenticate receipts before invocation.
set -euo pipefail
umask 077
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
[[ "$(id -u)" == 0 && "$(hostname -s)" == v2202607376101477840 ]] || { echo NETCUP_ADMIN_REQUIRED; exit 1; }
[[ $# == 1 ]] || { echo USAGE_ARCHIVE_DIRECTORY_REQUIRED; exit 1; }
base="$(cd "$(dirname "$0")" && pwd)"
src="$(realpath -e "$1")"
[[ "$src" == /var/lib/spinal-theorem-registry/* && -d "$src" ]] || { echo TRUSTED_REGISTRY_PATH_REQUIRED; exit 1; }
for f in bundle.tar.gz receipt.json receipt.hmac; do
    [[ -f "$src/$f" && ! -L "$src/$f" && "$(stat -c %u "$src/$f")" == 0 ]] || exit 1
done
python3 -I - "$src" <<'PY'
import pathlib,stat,sys
p=pathlib.Path(sys.argv[1])
for q in [p,*[p/n for n in ("bundle.tar.gz","receipt.json","receipt.hmac")]]:
    s=q.lstat(); assert s.st_uid==0 and not s.st_mode & 0o022, "UNSAFE_ARCHIVE_INPUT"
PY
root=/var/lib/spinal/binary-archives
install -d -m 0700 -o root -g root "$root"
[[ ! -L "$root" && "$(stat -c %u "$root")" == 0 ]] || exit 1
exec 9>"$root/archive.lock"
flock -n 9 || { echo ARCHIVE_BUSY; exit 1; }
tmp="$(mktemp -d "$root/.candidate.XXXXXX")"
cid=""
trap 'if [[ -n "$cid" ]]; then docker rm "$cid" >/dev/null || true; fi; rm -rf -- "$tmp"' EXIT
mkdir "$tmp/context" "$tmp/readback"
for f in bundle.tar.gz receipt.json receipt.hmac; do install -m 0600 "$src/$f" "$tmp/context/$f"; done
install -m 0600 "$base/Dockerfile.binary-archive" "$tmp/context/Dockerfile"
readarray -t ids < <(python3 -I - "$tmp/context" <<'PY'
import hashlib,json,pathlib,sys
p=pathlib.Path(sys.argv[1])
def sha(path):
    with path.open("rb") as f: return hashlib.file_digest(f,"sha256").hexdigest()
r=json.loads((p/"receipt.json").read_bytes())
assert r["schema"]=="netcup-construction-final-pass-receipt-v2"
assert r["profile"]=="NATIVE_MODE_BOUND_AUTO_CLOSE"
mode=r["construction_mode"]; d=r["declaration"]
assert mode in ("BRIDGE","ROOT")
assert d["kind"]==("UNCONDITIONAL_BRIDGE" if mode=="BRIDGE" else "UNCONDITIONAL_THEOREM")
assert ("source_endpoint_sha256" in d)==(mode=="BRIDGE")
assert r["remote_source_readback_verified"] is True
assert r["toolchain"]=="leanprover/lean4:v4.33.0" and r["mathlib_free"] is True
assert r["result"]=="PASS"
b=sha(p/"bundle.tar.gz"); q=sha(p/"receipt.json"); a=sha(p/"receipt.hmac")
assert r["bundle_sha256"]==b and r["bundle_bytes"]==(p/"bundle.tar.gz").stat().st_size
print(b); print(q); print(a)
print(hashlib.sha256(("SPINAL_CONSTRUCTION_ARCHIVE_V2:"+b+":"+q+":"+a).encode()).hexdigest())
PY
)
[[ "${#ids[@]}" == 4 ]] || exit 1
for h in "${ids[@]}"; do [[ "$h" =~ ^[a-f0-9]{64}$ ]] || exit 1; done
key="${ids[3]}"
tag="spinal/archive:sha256-$key"
existing=0
if [[ -e "$root/$key" || -L "$root/$key" ]]; then
    existing=1
    image="$(python3 -I - "$root/$key" "$key" "$tag" "${ids[0]}" "${ids[1]}" "${ids[2]}" <<'PY'
import hashlib,json,pathlib,stat,sys
p=pathlib.Path(sys.argv[1]); key,tag,bundle,receipt,auth=sys.argv[2:]
for q in (p,p/"transport.json",p/"image.tar"):
    s=q.lstat()
    assert s.st_uid==0 and not s.st_mode & 0o022 and not stat.S_ISLNK(s.st_mode)
assert p.is_dir() and (p/"transport.json").is_file() and (p/"image.tar").is_file()
d=json.loads((p/"transport.json").read_bytes())
assert d["schema"]=="spinal-construction-docker-transport-v2" and d["archive_id"]==key
assert d["tag"]==tag and d["bundle_sha256"]==bundle and d["receipt_sha256"]==receipt and d["receipt_auth_sha256"]==auth
assert d["inner_bytes_readback"] is True and d["registry_admission"] is False
with (p/"image.tar").open("rb") as f: saved=hashlib.file_digest(f,"sha256").hexdigest()
assert saved==d["docker_save_sha256"] and (p/"image.tar").stat().st_size==d["docker_save_bytes"]
print(d["image_id"])
PY
)"
else
    if ! docker image inspect "$tag" >/dev/null 2>&1; then
        docker build --network none --pull=false --tag "$tag" "$tmp/context"
    fi
    image="$(docker image inspect "$tag" --format '{{.Id}}')"
fi
[[ "$image" =~ ^sha256:[a-f0-9]{64}$ ]] || exit 1
[[ "$(docker image inspect "$image" --format '{{.Id}}')" == "$image" ]] || exit 1
# A stopped temporary container allows file extraction; it is NEVER started.
cid="$(docker create --network none --entrypoint /spinal/never-execute "$image")"
for f in bundle.tar.gz receipt.json receipt.hmac; do
    docker cp "$cid:/spinal/$f" "$tmp/readback/$f"
    cmp -s "$tmp/context/$f" "$tmp/readback/$f" || { echo ARCHIVE_READBACK_MISMATCH; exit 1; }
done
docker rm "$cid" >/dev/null; cid=""
if [[ "$existing" == 1 ]]; then
    echo ARCHIVE_EXISTING_BYTES_RECONCILED_NOT_CERTIFIED
    exit 0
fi
mkdir "$tmp/output"
docker image save -o "$tmp/output/image.tar" "$image"
python3 -I - "$tmp/output" "$key" "$tag" "$image" "${ids[0]}" "${ids[1]}" "${ids[2]}" <<'PY'
import hashlib,json,pathlib,sys
p=pathlib.Path(sys.argv[1]); key,tag,image,bundle,receipt,auth=sys.argv[2:]
with (p/"image.tar").open("rb") as f: saved=hashlib.file_digest(f,"sha256").hexdigest()
data={"schema":"spinal-construction-docker-transport-v2","archive_id":key,"image_id":image,
      "tag":tag,"bundle_sha256":bundle,"receipt_sha256":receipt,"receipt_auth_sha256":auth,
      "docker_save_sha256":saved,"docker_save_bytes":(p/"image.tar").stat().st_size,
      "inner_bytes_readback":True,"receipt_authenticated":False,
      "status":"ARCHIVE_TRANSPORT_CANDIDATE","registry_admission":False}
(p/"transport.json").write_text(json.dumps(data,sort_keys=True,indent=2)+"\n")
print(json.dumps(data,sort_keys=True))
PY
sync -f "$tmp/output/image.tar"
sync -f "$tmp/output/transport.json"
sync -f "$tmp/output"
mv -T "$tmp/output" "$root/$key"
sync -f "$root"
echo ARCHIVE_BYTES_STORED_NOT_CERTIFIED

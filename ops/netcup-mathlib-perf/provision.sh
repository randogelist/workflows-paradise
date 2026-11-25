#!/usr/bin/env bash
# Runs only inside the authorized Netcup Docker image provisioning job.
set -euo pipefail
umask 022
cd /opt/mathlib
lock=/opt/spinal-mathlib-build/profile-lock.json
pin="$(python3 -I -c 'import json,sys; print(json.load(open(sys.argv[1]))["mathlib_commit"])' "$lock")"
[[ "$pin" == db584cd6d46c92f209a44c0f1c829460d327499d ]] || exit 1
git init -q
git remote add origin https://github.com/leanprover-community/mathlib4.git
git fetch --depth=1 origin "$pin"
git checkout --detach FETCH_HEAD
[[ "$(git rev-parse HEAD)" == "$pin" ]] || exit 1
[[ "$(git hash-object lake-manifest.json)" == 1a4cd1dbe61cb8ca3779d972a6ffcd415ce50c52 ]] || exit 1
[[ "$(git hash-object lean-toolchain)" == 025e59548e48cf71f2744154e2890beefe30a258 ]] || exit 1
[[ "$(cat lean-toolchain)" == leanprover/lean4:v4.33.0 ]] || exit 1
[[ "$(sha256sum /opt/lean/bin/lean | cut -d' ' -f1)" == e8baaa71855a616dc351028f3ad2200051b0671f423a1696a100e809302d5550 ]] || exit 1
export MATHLIB_NO_CACHE_ON_UPDATE=1
# Lake may build its pinned cache helper. Never build Mathlib source as a fallback.
lake exe cache get Mathlib --repo=leanprover-community/mathlib4 --cache-from=master,legacy
[[ "$(git rev-parse HEAD)" == "$pin" && "$(git hash-object lake-manifest.json)" == 1a4cd1dbe61cb8ca3779d972a6ffcd415ce50c52 ]] || exit 1
git diff --exit-code
git diff --cached --exit-code
python3 -I - "$lock" <<'PY'
import json,pathlib,subprocess,sys
lock=json.load(open(sys.argv[1]))
manifest=json.load(open("lake-manifest.json"))
assert {p["name"]:p["rev"] for p in manifest["packages"]}==lock["dependencies"],"DEPENDENCY_MANIFEST_CHANGED"
for name,rev in lock["dependencies"].items():
    p=pathlib.Path(".lake/packages")/name
    assert subprocess.check_output(["git","-C",str(p),"rev-parse","HEAD"],text=True).strip()==rev,"DEPENDENCY_REVISION_MISMATCH"
    subprocess.run(["git","-C",str(p),"diff","--exit-code"],check=True)
    subprocess.run(["git","-C",str(p),"diff","--cached","--exit-code"],check=True)
assert pathlib.Path(".lake/build/lib/lean/Mathlib.olean").is_file(),"MATHLIB_ROOT_CACHE_MISSING"
PY
# Capture the actual environment produced by the pinned Lake configuration.
lake env python3 -I - <<'PY'
import os,pathlib
out=pathlib.Path("/opt/spinal-mathlib-env")
for key in ("LEAN_PATH","LEAN_SRC_PATH","LD_LIBRARY_PATH","LEAN_SYSROOT","PATH"):
    v=os.environ.get(key,"")
    assert "\n" not in v and "\r" not in v and "\x00" not in v
    (out/key).write_text(v+"\n",encoding="utf-8")
    if key=="LEAN_PATH":
        assert v and all(p.startswith(("/opt/mathlib/","/opt/lean/")) for p in v.split(":")),"UNEXPECTED_LEAN_PATH"
        assert "/opt/mathlib/.lake/build/lib/lean" in v.split(":"),"MATHLIB_SEARCH_PATH_MISSING"
PY
# One-time inventory; do not repeat this on every Lean startup.
python3 -I - "$lock" <<'PY'
import hashlib,json,pathlib,sys
root=pathlib.Path("/opt/mathlib")
out=pathlib.Path("/opt/spinal-mathlib-env")
lock=json.load(open(sys.argv[1]))
roots=[root/".lake/build"]+[root/".lake/packages"/n/".lake/build" for n in sorted(lock["dependencies"])]
rows=[]
for base in roots:
    if not base.is_dir(): continue
    for p in sorted(base.rglob("*")):
        if not p.is_file() or not (p.name.endswith((".olean",".olean.server",".olean.private",".ilean",".trace",".so",".a",".o"))): continue
        assert not p.is_symlink(),"ARTIFACT_SYMLINK_REVIEW_REQUIRED"
        with p.open("rb") as f: h=hashlib.file_digest(f,"sha256").hexdigest()
        rows.append({"path":p.relative_to(root).as_posix(),"bytes":p.stat().st_size,"sha256":h})
rows.sort(key=lambda x:x["path"])
assert len(rows)>0 and any(x["path"]==".lake/build/lib/lean/Mathlib.olean" for x in rows)
raw=(json.dumps(rows,sort_keys=True,separators=(",",":"))+"\n").encode()
(out/"cache-inventory.json").write_bytes(raw)
summary={"mathlib_commit":lock["mathlib_commit"],"dependencies":lock["dependencies"],
         "manifest_git_blob":lock["manifest_git_blob"],"inventory_sha256":hashlib.sha256(raw).hexdigest(),
         "artifact_count":len(rows),"artifact_bytes":sum(x["bytes"] for x in rows),
         "olean_count":sum(x["path"].endswith(".olean") for x in rows),
         "certification":"UPSTREAM_CACHE_TRANSPORT_AND_IMPORT_CANDIDATE"}
(out/"cache-summary.json").write_text(json.dumps(summary,sort_keys=True)+"\n")
print("MATHLIB_CACHE_INVENTORY_PREPARED",json.dumps(summary,sort_keys=True))
PY
# Discard only the temporary compressed cache owned by this provisioning job.
rm -rf -- /opt/mathlib-home/download-cache
# Do not include compressed cache download files in the final image.
# The final stage copies only the intact source/build tree and environment.
echo MATHLIB_CACHE_HYDRATED_NO_SOURCE_REBUILD

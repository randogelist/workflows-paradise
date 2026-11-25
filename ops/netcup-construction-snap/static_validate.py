"""Syntax and contract-shape checks only. Never import execution candidates."""
import ast
import json
from pathlib import Path
import subprocess
import sys

root=Path(sys.argv[1]).resolve() if len(sys.argv)==2 else Path(__file__).resolve().parents[2]
snap=root/"ops/netcup-construction-snap"
native=root/"ops/netcup-native-api/candidate-v6"
for path in sorted([*snap.glob("*.py"),native/"native_v6.py"]):
    ast.parse(path.read_text(encoding="utf-8"),filename=str(path))
for path in (snap/"archive-construction.sh",snap/"install-stage.sh"):
    subprocess.run(["/bin/bash","-n",str(path)],check=True)
def load(path):
    return json.loads(path.read_text(encoding="utf-8"))
api=load(native/"openapi.json")
assert set(api["paths"])=={"/api/v1/feed","/api/v1/status/{request_id}",
                           "/api/v1/reset_target","/api/v1/reset_local","/api/v1/supply_identity"}
schemas=api["components"]["schemas"]
assert set(schemas["Snap"]["properties"]["snap_kind"]["enum"])=={"BRIDGE_SNAP","ROOT_SNAP"}
assert set(("closure_id","archive_id","docker_save_sha256","docker_publication_readback_receipt_sha256"))<=set(schemas["BranchFlagStatus"]["required"])
flag=load(root/"schemas/LEANER_CONSTRUCTION_UNCONDITIONAL_FLAG.schema.json")
assert set(("snap_kind","archive_id","docker_save_sha256","docker_publication_readback_receipt_sha256"))<=set(flag["required"])
for name in ("WORK_AUDIT","PREPARED","REGISTRY_ADMISSION","RELEASE","FINAL_PASS_RECEIPT"):
    load(root/("schemas/NETCUP_CONSTRUCTION_"+name+".schema.json"))
load(root/"schemas/LEANER_CONSTRUCTION_ASSIGNMENT.schema.json")
load(root/"schemas/SPINAL_CONSTRUCTION_PACKAGE_MANIFEST.schema.json")
assert "FROM scratch" in (snap/"Dockerfile.binary-archive").read_text()
assert "RUN " not in (snap/"Dockerfile.binary-archive").read_text()
print("CONSTRUCTION_STATIC_VALIDATION_PASS (syntax and schema shape only)")

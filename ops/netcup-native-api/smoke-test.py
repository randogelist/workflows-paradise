#!/usr/bin/env python3
"""Authorized Netcup loopback smoke only; no Lean."""
import hashlib
import json
import os
from pathlib import Path
import secrets
import urllib.request
import urllib.error

if os.geteuid() != 0 or os.uname().nodename.split(".")[0] != "v2202607376101477840":
    raise SystemExit("AUTHORIZED_NETCUP_ADMIN_REQUIRED")
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None
base = "http://127.0.0.1:19435"
key = Path("/etc/spinal-native-api/smoke.key").read_text().strip()
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
nonce = secrets.token_hex(16)
code = "theorem transport_example (p : Prop) : p -> p := fun h => h"
packet = {"schema":"spinal-native-feed-v1", "operation":"SMOKE",
          "request_id":"SMOKE-"+nonce, "challenge":nonce, "code":code,
          "code_sha256":hashlib.sha256(code.encode()).hexdigest()}
def call(path, obj=None, authorized=True):
    headers = {"Accept":"application/json"}
    if authorized:
        headers["Authorization"] = "Bearer "+key
    data = None
    if obj is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(obj).encode()
    try:
        with opener.open(urllib.request.Request(base+path, data=data, headers=headers), timeout=10) as r:
            return r.status, json.loads(r.read(65536))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read(65536))
def check(ok, reason):
    if not ok:
        raise SystemExit("SMOKE_FAILED="+reason)
check(call("/api/v1/status", authorized=False)[0] == 401, "AUTH_REQUIRED")
status, a = call("/api/v1/feed", packet)
check(status == 200 and a.get("status") == "SMOKE_COMPLETE", "FEED")
status, b = call("/api/v1/status/"+packet["request_id"])
check(status == 200 and a == b and b["challenge"] == nonce, "STATUS_MATCH")
check(b["code_sha256"] == packet["code_sha256"] and b["compiler_launched"] is False
      and b["proof_evidence"] is False and b["admission_enabled"] is False, "IDENTITY")
check(len(b["last_output_lines"]) == 15 and b["last_output_lines"][0].startswith("SMOKE 06/20")
      and b["last_output_lines"][-1].startswith("SMOKE 20/20"), "TAIL_15")
check(call("/api/v1/feed",packet)[1] == a,"IDEMPOTENCY")
check(call("/api/v1/feed",dict(packet, code_sha256="0"*64))[0] == 400,"HASH_REJECTION")
check(call("/api/v1/feed",dict(packet, operation="COMPILE"))[0] == 503,"COMPILER_DISABLED")
print(json.dumps({"transport_smoke":"PASS","request_id":packet["request_id"],
                  "tail_lines":15,"compiler_launched":False,
                  "scope":"LOOPBACK_ONLY","proof_evidence":False}, indent=2))

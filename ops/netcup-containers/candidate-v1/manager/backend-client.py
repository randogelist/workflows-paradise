#!/usr/bin/python3 -I
"""Gateway backend_call adapter; only the independent manager has Docker."""
import argparse
import json
import socket
import sys

LIMIT = 1048576
p = argparse.ArgumentParser()
p.add_argument("operation", choices=("probe", "acquire", "release", "work"))
p.add_argument("--worker-id", required=True,
               choices=[f"Leaner_{i:02d}" for i in range(1, 9)])
a = p.parse_args()
raw = sys.stdin.buffer.read(LIMIT + 1)
if len(raw) > LIMIT:
    raise SystemExit(64)
payload = json.loads(raw)
if not isinstance(payload, dict):
    raise SystemExit(64)
msg = json.dumps({"operation": a.operation, "worker_id": a.worker_id,
                  "payload": payload}, separators=(",", ":")).encode() + b"\n"
if len(msg) > LIMIT:
    raise SystemExit(64)
with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
    s.settimeout(15)
    s.connect("/run/spinal-container-manager/backend.sock")
    s.sendall(msg)
    with s.makefile("rb") as f:
        result = f.readline(LIMIT + 1)
if len(result) > LIMIT or not result.endswith(b"\n"):
    raise SystemExit(65)
data = json.loads(result)
if not isinstance(data, dict):
    raise SystemExit(65)
print(json.dumps(data, separators=(",", ":")))

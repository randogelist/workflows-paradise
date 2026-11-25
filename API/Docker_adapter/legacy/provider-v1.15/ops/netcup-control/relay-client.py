#!/usr/bin/python3 -I
"""Restricted central GitHub relay. No subprocess, compiler or installer."""
import argparse
import json
import os
from pathlib import Path
import re
import urllib.error
import urllib.request

LIMIT = 1_048_576
BASE = "http://127.0.0.1:19434"
HOST = "v2202607376101477840"
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{2,127}\Z")

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--request", required=True)
    p.add_argument("--output", required=True)
    a = p.parse_args()
    output = Path(a.output)
    output.mkdir(parents=True, exist_ok=True)
    result = {"schema": "spinal-control-relay-result-v1",
              "classification_ceiling": "TRANSPORT_ONLY", "lean_execution": "NONE"}
    rc = 1
    try:
        if os.uname().nodename.split(".")[0] != HOST:
            raise ValueError("NETCUP_HOST_IDENTITY_MISMATCH")
        request = Path(a.request)
        if request.is_symlink() or not request.is_file() or request.stat().st_size > LIMIT:
            raise ValueError("INVALID_REQUEST_FILE")
        obj = json.loads(request.read_text())
        if set(obj) != {"schema", "event_id", "operation", "payload"} or obj["schema"] != "spinal-control-request-v1":
            raise ValueError("INVALID_ENVELOPE")
        event = obj["event_id"]
        if not isinstance(event, str) or not ID.fullmatch(event) or request.stem != event:
            raise ValueError("EVENT_ID_MISMATCH")
        op, payload = obj["operation"], obj["payload"]
        result.update(event_id=event, operation=op, host=HOST)
        route = {"health": ("GET", "/v1/health"),
                 "lease-acquire": ("POST", "/v1/leases/acquire"),
                 "lease-release": ("POST", "/v1/leases/release"),
                 "work-submit": ("POST", "/v1/work-passes")}.get(op)
        if op == "work-status":
            if not isinstance(payload, dict) or set(payload) != {"request_id", "lease"} or not isinstance(payload["lease"], dict):
                raise ValueError("INVALID_STATUS_PAYLOAD")
            rid = payload["request_id"]
            if not isinstance(rid, str) or not ID.fullmatch(rid):
                raise ValueError("INVALID_REQUEST_ID")
            route = ("POST", "/v1/work-status")
        if route is None:
            raise ValueError("OPERATION_NOT_ALLOWED")
        if op == "health" and payload != {}:
            raise ValueError("INVALID_HEALTH_PAYLOAD")
        if not isinstance(payload, dict):
            raise ValueError("INVALID_PAYLOAD")
        token = Path("/etc/spinal-netcup/relay.token").read_text().strip()
        if len(token) < 32:
            raise ValueError("RELAY_TOKEN_UNAVAILABLE")
        method, path = route
        req = urllib.request.Request(BASE + path,
                 data=json.dumps(payload, separators=(",", ":")).encode() if method == "POST" else None,
                 method=method, headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
        with opener.open(req, timeout=200) as response:
            raw = response.read(LIMIT + 1)
            if len(raw) > LIMIT:
                raise ValueError("RESPONSE_TOO_LARGE")
            reply = json.loads(raw)
            result.update(transport_status="RESPONSE_RECEIVED", response=reply)
            rc = 0
    except urllib.error.HTTPError as e:
        # Keep only the service's bounded error code, not headers or credentials.
        try:
            err = json.loads(e.read(4096)).get("error", "SERVICE_REJECTED")
            if not isinstance(err, str) or not re.fullmatch(r"[A-Z0-9_]{1,128}", err):
                err = "SERVICE_REJECTED"
        except Exception:
            err = "SERVICE_REJECTED"
        result.update(transport_status="REJECTED", http_status=e.code, obstruction=err)
    except Exception as e:
        known = str(e)
        result.update(transport_status="FAILED", obstruction=known if re.fullmatch(r"[A-Z0-9_]{1,128}", known) else "RELAY_OR_SERVICE_UNAVAILABLE")
    (output / "result.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    # No raw response, token, or compiler diagnostic is echoed to the job log.
    print("TRANSPORT_STATUS=" + result["transport_status"])
    raise SystemExit(rc)

if __name__ == "__main__":
    main()

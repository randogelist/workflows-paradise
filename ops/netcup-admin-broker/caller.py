#!/usr/bin/env python3
"""CI caller, local Unix API only."""
import json,os,re,socket,sys
from pathlib import Path
def main():
    assert os.uname().nodename.split(".")[0]=="v2202607376101477840" and os.getuid()!=0
    p=Path(sys.argv[1])
    assert p.stat().st_size<=4096
    req=json.loads(p.read_bytes())
    assert req.get("schema")=="spinal-admin-request-v1" and req.get("request_id")==p.stem
    assert re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{2,95}",p.stem)
    assert req.get("operation") in ("STATUS","APPLY_APPROVED_API")
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as s:
        s.settimeout(180)
        s.connect("/run/spinal-admin-broker/control.sock")
        s.sendall(json.dumps(req,separators=(",",":")).encode()+b"\n")
        with s.makefile("rb") as f:
            raw=f.readline(8193)
    assert len(raw)<=8192 and raw.endswith(b"\n")
    r=json.loads(raw)
    assert isinstance(r,dict) and r.get("proof_evidence") is False
    print(json.dumps(r,sort_keys=True),flush=True)
    return 0 if r.get("status") in ("ADMIN_BROKER_REACHED","API_RELEASE_ACTIVATED_LOOPBACK") else 1
if __name__=="__main__":
    try:
        raise SystemExit(main())
    except (OSError,ValueError,AssertionError):
        print("ADMIN_BROKER_UNAVAILABLE_OR_RESPONSE_UNVERIFIED",flush=True)
        raise SystemExit(1) from None

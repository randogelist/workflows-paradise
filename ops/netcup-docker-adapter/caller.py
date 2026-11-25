#!/usr/bin/env python3
"""API-only CI client. Does not invoke Docker or Lean."""
import hashlib,json,os,re,socket,sys
from pathlib import Path

def canon(o):
    return json.dumps(o,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode()

def main():
    assert os.uname().nodename.split(".")[0]=="v2202607376101477840" and os.getuid()!=0
    p=Path(sys.argv[1])
    assert p.stat().st_size<=4096
    req=json.loads(p.read_bytes())
    assert req.get("schema")=="spinal-docker-request-v1" and req.get("request_id")==p.stem
    assert re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{2,95}",p.stem)
    assert req.get("operation") in ("DOCKER_STATUS","IMAGE_BUILD","IMAGE_INSPECT",
              "CONTAINER_CREATE","CONTAINER_STOP","ARCHIVE_SMOKE","ARCHIVE_LIST","ARCHIVE_GET")
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as s:
        s.settimeout(290)
        s.connect("/run/spinal-docker-adapter/control.sock")
        s.sendall(canon(req)+b"\n")
        with s.makefile("rb") as f: raw=f.readline(65537)
    assert len(raw)<=65536 and raw.endswith(b"\n")
    r=json.loads(raw)
    assert isinstance(r,dict) and r.get("proof_evidence") is False
    print(json.dumps(r,sort_keys=True),flush=True)
    assert r.get("request_id")==req["request_id"] and r.get("request_sha256")==hashlib.sha256(canon(req)).hexdigest()
    expected={"DOCKER_STATUS":{"DOCKER_ENGINE_REACHED"},
              "IMAGE_BUILD":{"IMAGE_BUILD_REQUEST_ACCEPTED","IMAGE_BUILD_RUNNING","IMAGE_READY"},
              "IMAGE_INSPECT":{"IMAGE_READY"},
              "CONTAINER_CREATE":{"INFRA_SMOKE_CONTAINER_RUNNING"},
              "CONTAINER_STOP":{"INFRA_SMOKE_CONTAINER_STOPPED"},
              "ARCHIVE_SMOKE":{"ARCHIVE_TRANSPORT_READBACK_PASS"},
              "ARCHIVE_GET":{"ARCHIVE_TRANSPORT_READBACK_PASS"},
              "ARCHIVE_LIST":{"ARCHIVE_INDEX_READ"}}
    return 0 if r.get("status") in expected[req["operation"]] else 1

if __name__=="__main__":
    try: raise SystemExit(main())
    except (OSError,ValueError,AssertionError,KeyError):
        print("DOCKER_ADAPTER_UNAVAILABLE_OR_RESPONSE_UNVERIFIED",flush=True)
        raise SystemExit(1) from None

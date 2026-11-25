"""Exact host evidence verification; only root-owned, non-writable-by-worker files.
No Lean audit implementation. The configured proof HMAC authority must independently
audit and sign actual evidence on Netcup, outside the compiler container.
"""
import hashlib
import hmac
import json
import os
import re
import stat
import tarfile
from pathlib import Path
from snap import need, hex64

REGISTRY = Path("/var/lib/spinal-theorem-registry")
ARCHIVES = Path("/var/lib/spinal/binary-archives")
MAX_JSON = 16 * 1024**2
MAX_UNPACKED = 32 * 1024**3
MAX_DELTA = 6 * 1024**2

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode()

def sha(data):
    return hashlib.sha256(data).hexdigest()

def strict_pairs(pairs):
    result = {}
    for k,v in pairs:
        need(k not in result,"DUPLICATE_EVIDENCE_KEY")
        result[k]=v
    return result

def parse(raw):
    need(len(raw)<=MAX_JSON,"EVIDENCE_TOO_LARGE")
    def bad(_):
        raise ValueError("INVALID_JSON_CONSTANT")
    return json.loads(raw.decode("utf-8","strict"),object_pairs_hook=strict_pairs,parse_constant=bad)

def trusted(path, directory=False, private=False):
    p=Path(path)
    need(p.is_absolute() and p.resolve(strict=True)==p,"UNSAFE_EVIDENCE_PATH")
    for q in (p,*p.parents):
        s=q.lstat()
        need(s.st_uid==0 and not s.st_mode & 0o022 and not stat.S_ISLNK(s.st_mode),
             "EVIDENCE_NOT_HOST_OWNED")
    st=p.lstat()
    need(stat.S_ISDIR(st.st_mode) if directory else stat.S_ISREG(st.st_mode),
         "EVIDENCE_PATH_TYPE")
    if private:
        need(not st.st_mode & 0o077,"SECRET_NOT_PRIVATE")
    return p

def read(path, limit=MAX_JSON, private=False):
    p=trusted(path,private=private)
    need(p.stat().st_size<=limit,"EVIDENCE_TOO_LARGE")
    with p.open("rb") as stream:
        data=stream.read(limit+1)
    need(len(data)<=limit,"EVIDENCE_TOO_LARGE")
    return data

def hash_file(path):
    p=trusted(path)
    with p.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest(),p.stat().st_size

def key_file(path):
    raw=read(path,limit=1024,private=True)
    need(32<=len(raw)<=1024,"INVALID_HOST_HMAC_KEY")
    return raw

def verified_json(path, auth_path, key):
    raw=read(path)
    sig=read(auth_path,limit=128).rstrip(b"\n")
    need(re.fullmatch(rb"[a-f0-9]{64}",sig) and
         hmac.compare_digest(hmac.new(key,raw,"sha256").hexdigest().encode(),sig),
         "UNAUTHENTICATED_EVIDENCE")
    obj=parse(raw)
    need(isinstance(obj,dict),"INVALID_EVIDENCE_JSON")
    return obj,sha(raw)

def save_once(path,data):
    """Write immutable bytes; reconcile exact existing bytes without replacement."""
    p=Path(path)
    trusted(p.parent,directory=True)
    if p.exists() or p.is_symlink():
        need(read(p,limit=max(len(data),1))==data,"IMMUTABLE_EVIDENCE_CONFLICT")
        return
    import tempfile
    fd,tmp=tempfile.mkstemp(dir=p.parent,prefix=".receipt.")
    try:
        with os.fdopen(fd,"wb") as f:
            os.fchmod(f.fileno(),0o600)
            f.write(data); f.flush(); os.fsync(f.fileno())
        try:
            os.link(tmp,p)
        except FileExistsError:
            need(read(p,limit=max(len(data),1))==data,"IMMUTABLE_EVIDENCE_CONFLICT")
        dfd=os.open(p.parent,os.O_RDONLY|os.O_DIRECTORY)
        try: os.fsync(dfd)
        finally: os.close(dfd)
    finally:
        os.unlink(tmp)

def sign_record(folder,name,value,key):
    raw=canonical(value)
    p=trusted(folder,directory=True)/name
    save_once(p,raw)
    save_once(p.with_suffix(".hmac"),hmac.new(key,raw,"sha256").hexdigest().encode()+b"\n")
    return sha(raw)

def match(obj, expected, reason):
    need(isinstance(obj,dict) and all(k in obj and obj[k]==v for k,v in expected.items()),reason)

def member_path(path):
    return isinstance(path,str) and 1<=len(path)<=1024 and all(
        s not in ("",".","..") for s in path.split("/")) and "\\" not in path and "\0" not in path

def package_changes(folder, prepared, manifest):
    """Read verified package member bytes without extraction or code execution.
    v6 package convention: manifest.json and every declared member, regular files only.
    Signed source_delta maps changed repository paths to actual source member bytes.
    """
    by_path={}
    for k in ("source_members","binary_members","supporting_members"):
        rows=manifest[k]
        need(isinstance(rows,list) and rows,"EMPTY_MEMBER_INVENTORY")
        for row in rows:
            name=row["path"]
            need(member_path(name) and name!="manifest.json" and name not in by_path and
                 hex64(row["sha256"]) and type(row["bytes"]) is int and row["bytes"]>=0,
                 "INVALID_MEMBER_INVENTORY")
            by_path[name]=(row["sha256"],row["bytes"],k)
    need(len(by_path)<=100000 and sum(x[1] for x in by_path.values())<=MAX_UNPACKED,
         "PACKAGE_LIMIT")
    delta=prepared["source_delta"]
    need(isinstance(delta,list) and 0<len(delta)<=256,"INVALID_SOURCE_DELTA")
    wanted={}; changes={}; total=0
    for d in delta:
        name=d["path"]
        need(member_path(name) and name.endswith(".lean") and name not in changes,
             "INVALID_DELTA_PATH")
        if d["action"]=="delete":
            need(set(d)=={"path","action"},"INVALID_DELETE_DELTA")
            changes[name]=None
        else:
            need(d["action"]=="write" and set(d)=={"path","action","member_path"},
                 "INVALID_WRITE_DELTA")
            m=d["member_path"]
            need(m in by_path and by_path[m][2]=="source_members" and m not in wanted,
                 "DELTA_NOT_CERTIFIED_SOURCE")
            wanted[m]=name; changes[name]=b""
            total+=by_path[m][1]
    need(total<=MAX_DELTA,"SOURCE_DELTA_TOO_LARGE")
    seen=set()
    with tarfile.open(trusted(folder/"bundle.tar.gz"),mode="r|gz") as tf:
        for member in tf:
            name=member.name
            need(member_path(name) and name not in seen and member.isfile(),
                 "INVALID_TAR_MEMBER")
            seen.add(name)
            stream=tf.extractfile(member)
            need(stream is not None,"PACKAGE_MEMBER_UNAVAILABLE")
            if name=="manifest.json":
                need(member.size<=MAX_JSON and stream.read(MAX_JSON+1)==read(folder/"manifest.json"),
                     "PACKAGED_MANIFEST_MISMATCH")
                continue
            need(name in by_path and member.size==by_path[name][1],"UNDECLARED_PACKAGE_MEMBER")
            digest=hashlib.sha256(); count=0; collected=bytearray()
            while True:
                b=stream.read(1024*1024)
                if not b: break
                count+=len(b); digest.update(b)
                if name in wanted: collected.extend(b)
            need((digest.hexdigest(),count)==by_path[name][:2],"MEMBER_HASH_MISMATCH")
            if name in wanted: changes[wanted[name]]=bytes(collected)
    need(seen==set(by_path)|{"manifest.json"},"INCOMPLETE_PACKAGE")
    return changes

#!/usr/bin/env python3
"""Fixed-operation Docker host API. Never forward arbitrary Engine requests."""
import argparse
import fcntl
import hashlib
import http.client
import json
import os
from pathlib import Path
import pwd
import re
import socket
import sqlite3
import stat
import struct
import subprocess
import tempfile

HOST = "v2202607376101477840"
RUNNER = "spinal-runner"
ROOT = Path("/opt/spinal/docker-adapter")
STATE = Path("/var/lib/spinal/docker-adapter")
ARCHIVES = STATE / "archives"
REQUESTS = STATE / "requests"
ENGINE = Path("/run/docker.sock")
MANAGER = Path("/run/spinal/native-manager-v5.sock")
BUILD_UNIT = "spinal-docker-build-leaner.service"
SOCKET = Path("/run/spinal-docker-adapter/control.sock")
SMOKE_NAME = "spinal-infrastructure-smoke"
SMOKE_PAYLOAD = b"SPINAL_DOCKER_ARCHIVE_SMOKE_V1\nTransport only; no mathematical evidence.\n"
HASH = re.compile(r"[0-9a-f]{64}\Z")
REV = re.compile(r"[0-9a-f]{40}\Z")
IMAGE = re.compile(r"sha256:[0-9a-f]{64}\Z")
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{2,95}\Z")
ENV = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C",
       "HOME": str(STATE), "DOCKER_CONFIG": str(STATE / "docker-config"),
       "DOCKER_HOST": "unix:///run/docker.sock"}
LIMIT = 4 * 1024 * 1024
MUTATIONS = {"IMAGE_BUILD", "CONTAINER_CREATE", "CONTAINER_STOP", "ARCHIVE_SMOKE"}
FIELDS = {"DOCKER_STATUS": (), "IMAGE_BUILD": ("revision",),
          "IMAGE_INSPECT": (), "CONTAINER_CREATE": ("image_id",),
          "CONTAINER_STOP": ("container_id",), "ARCHIVE_SMOKE": (),
          "ARCHIVE_LIST": (), "ARCHIVE_GET": ("archive_id",)}


def need(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def root_host():
    need(os.getuid() == 0 and socket.gethostname().split(".")[0] == HOST,
         "AUTHORIZED_NETCUP_ROOT_REQUIRED")


def exists(path):
    return path.exists() or path.is_symlink()


def directory(path, private=False):
    s = path.lstat()
    need(stat.S_ISDIR(s.st_mode) and s.st_uid == 0 and
         not s.st_mode & 0o022 and (not private or not s.st_mode & 0o077),
         "UNSAFE_DIRECTORY")


def regular(path, private=False):
    s = path.lstat()
    need(stat.S_ISREG(s.st_mode) and s.st_uid == 0 and
         not s.st_mode & 0o022 and (not private or not s.st_mode & 0o077),
         "UNSAFE_FILE")
    return s


def read(path, private=False, limit=LIMIT):
    need(regular(path, private).st_size <= limit, "FILE_SIZE_LIMIT")
    return path.read_bytes()


def file_hash(path):
    regular(path)
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def fsync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def write_new(path, raw, mode=0o600):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as f:
        os.fchmod(f.fileno(), mode)
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())
    fsync_dir(path.parent)


def revision():
    raw = read(ROOT / "revision", True).decode("ascii").strip()
    need(REV.fullmatch(raw), "INVALID_APPROVED_REVISION")
    return raw


def runner():
    p = pwd.getpwnam(RUNNER)
    r = subprocess.run(["/usr/bin/id", "-nG", RUNNER], env=ENV,
                       stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                       check=True, timeout=5)
    need(p.pw_uid > 0 and not set(r.stdout.decode().split()) &
         {"root", "sudo", "wheel", "docker", "lxd", "libvirt"},
         "PRIVILEGED_RUNNER_REJECTED")
    return p


def engine_socket():
    s = ENGINE.lstat()
    need(stat.S_ISSOCK(s.st_mode) and s.st_uid == 0 and not s.st_mode & 0o002,
         "UNSAFE_DOCKER_SOCKET")


class EngineConnection(http.client.HTTPConnection):
    def __init__(self):
        super().__init__("localhost", timeout=8)

    def connect(self):
        engine_socket()
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(8)
        try:
            s.connect(str(ENGINE))
            _, uid, _ = struct.unpack("3i", s.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
            need(uid == 0, "DOCKER_DAEMON_UID_MISMATCH")
            self.sock = s
        except Exception:
            s.close()
            raise


def engine_get(path):
    # Callers cannot choose a URL, method or Docker operation.
    need(path in ("/_ping", "/version") or
         re.fullmatch(r"/images/sha256:[0-9a-f]{64}/json", path) or
         re.fullmatch(r"/containers/[0-9a-f]{64}/json", path),
         "ENGINE_READ_ROUTE_REJECTED")
    c = EngineConnection()
    try:
        c.request("GET", path)
        response = c.getresponse()
        raw = response.read(LIMIT + 1)
        need(response.status == 200 and len(raw) <= LIMIT, "ENGINE_READ_FAILED")
        return raw if path == "/_ping" else json.loads(raw)
    finally:
        c.close()


def docker(*args, timeout=30, check=True):
    engine_socket()
    p = subprocess.run(["/usr/bin/docker", "--host", "unix:///run/docker.sock", *args],
                       env=ENV, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                       stderr=subprocess.DEVNULL, timeout=timeout)
    if check:
        need(p.returncode == 0, "FIXED_DOCKER_OPERATION_FAILED")
    need(len(p.stdout) <= LIMIT, "DOCKER_OUTPUT_LIMIT")
    return p


def system(*args, check=True):
    p = subprocess.run(["/usr/bin/systemctl", *args], env=ENV,
                       stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=12)
    if check:
        need(p.returncode == 0, "FIXED_SYSTEMD_OPERATION_FAILED")
    return p


def build_state():
    p = system("show", "-p", "ActiveState", "-p", "SubState", "-p", "Result",
               "-p", "LoadState", BUILD_UNIT)
    rows = dict(x.split("=", 1) for x in p.stdout.decode().splitlines() if "=" in x)
    need(rows.get("LoadState") == "loaded", "BUILD_UNIT_NOT_LOADED")
    return {k: rows.get(k) for k in ("ActiveState", "SubState", "Result")}


def idle_only():
    need(not exists(MANAGER), "ACTIVE_MANAGER_REVIEW_REQUIRED")


def verified_build_inputs():
    rev = revision()
    approved = json.loads(read(ROOT / "approved.json", True))
    need(approved.get("revision") == rev and
         isinstance(approved.get("members"), dict), "BUILD_APPROVAL_MISMATCH")
    for rel, sha in approved["members"].items():
        need(rel in ("ops/netcup-manual/build-leaner.sh",
                     "ops/netcup-manual/Dockerfile.leaner",
                     "ops/netcup-manual/toolchain-lock.json",
                     "ops/netcup-docker-adapter/Dockerfile.archive-smoke")
             and HASH.fullmatch(sha), "APPROVED_MEMBER_INVALID")
        f = ROOT / "releases" / rev / rel
        for p in (f.parent, f.parent.parent, ROOT / "releases" / rev, ROOT / "releases"):
            directory(p)
        need(digest(read(f)) == sha, "APPROVED_MEMBER_CHANGED")
    need(len(approved["members"]) == 4, "APPROVED_MEMBER_SET")
    return rev


def image_receipt():
    rev = revision()
    bs = build_state()
    need(bs["ActiveState"] == "active" and bs["SubState"] == "exited" and
         bs["Result"] == "success", "IMAGE_BUILD_NOT_VERIFIED")
    root = Path("/var/lib/spinal/manual-bootstrap")
    directory(root, True)
    raw = read(root / ("image-" + rev + ".json"), True)
    r = json.loads(raw)
    need(r.get("status") == "LEANER_IMAGE_VERSION_SMOKE_PASS" and
         r.get("provider_commit") == rev and r.get("proof_evidence") is False and
         r.get("compiler_admission") is False and IMAGE.fullmatch(r.get("image_id", "")) and
         isinstance(r.get("git_version"), str) and r["git_version"].startswith("git version ") and
         re.search(r"\bversion 4\.33\.0\b", r.get("version", "")) and
         r.get("toolchain_asset_sha256") ==
         "4b3fb03c29a1e0a253fb1d11f9bae3725f19a0dc6fc09b3ea16d2c9df3349e2c" and
         HASH.fullmatch(r.get("compiler_sha256", "")) and
         HASH.fullmatch(r.get("os_package_inventory_sha256", "")), "IMAGE_RECEIPT_MISMATCH")
    packages = root / ("packages-" + rev + ".txt")
    need(file_hash(packages) == r["os_package_inventory_sha256"], "PACKAGE_INVENTORY_MISMATCH")
    image = engine_get("/images/" + r["image_id"] + "/json")
    cfg = image.get("Config", {})
    labels = cfg.get("Labels") or {}
    need(image.get("Id") == r["image_id"] and image.get("Architecture") == "amd64" and
         image.get("Os") == "linux" and cfg.get("User") == "10000:10000" and
         labels.get("org.spinal.provider-revision") == rev and
         labels.get("org.spinal.lean-release-sha256") == r["toolchain_asset_sha256"] and
         labels.get("org.spinal.base-image") == r.get("base_image"),
         "LIVE_IMAGE_IDENTITY_MISMATCH")
    return {"image_id": r["image_id"], "revision": rev, "lean_version": r["version"],
            "git_version": r["git_version"], "compiler_sha256": r["compiler_sha256"],
            "package_inventory_sha256": r["os_package_inventory_sha256"],
            "image_receipt_sha256": digest(raw), "size_bytes": image.get("Size"),
            "foundation_audit": "NOT_VERIFIED", "compiler_admission": False}


def request_build(rev):
    idle_only()
    need(isinstance(rev, str) and REV.fullmatch(rev) and rev == verified_build_inputs(), "REVISION_NOT_APPROVED")
    bs = build_state()
    if bs["ActiveState"] == "active" and bs["SubState"] == "exited":
        return {"status": "IMAGE_READY", **image_receipt()}
    if bs["ActiveState"] == "activating":
        return {"status": "IMAGE_BUILD_RUNNING", "revision": rev}
    need(bs["ActiveState"] == "inactive" and bs["Result"] == "success",
         "BUILD_STATE_RECONCILE_REQUIRED")
    system("start", "--no-block", BUILD_UNIT)
    return {"status": "IMAGE_BUILD_REQUEST_ACCEPTED", "revision": rev,
            "note": "HOST_SERVICE_ONLY_NOT_IMAGE_CERTIFICATION"}


def inspect_container(cid):
    need(isinstance(cid, str) and HASH.fullmatch(cid), "INVALID_CONTAINER_ID")
    return engine_get("/containers/" + cid + "/json")


def verify_smoke_container(c, cid, image_id=None):
    cfg, host = c.get("Config", {}), c.get("HostConfig", {})
    labels = cfg.get("Labels") or {}
    need(c.get("Id") == cid and c.get("Name") == "/" + SMOKE_NAME and
         labels.get("org.spinal.kind") == "infra-smoke" and
         labels.get("org.spinal.adapter-revision") == revision() and
         (image_id is None or c.get("Image") == image_id) and
         cfg.get("User") == "10000:10000" and
         cfg.get("Entrypoint") == ["/usr/bin/sleep"] and
         cfg.get("Cmd") == ["infinity"] and
         host.get("Privileged") is False and host.get("ReadonlyRootfs") is True and
         host.get("NetworkMode") == "none" and not host.get("Binds") and
         not host.get("Devices") and not host.get("DeviceRequests") and
         not c.get("Mounts") and "ALL" in (host.get("CapDrop") or []) and
         any(x in ("no-new-privileges", "no-new-privileges:true") for x in (host.get("SecurityOpt") or [])) and
         host.get("Memory") == 134217728 and host.get("PidsLimit") == 32 and
         host.get("NanoCpus") == 500000000 and
         host.get("RestartPolicy", {}).get("Name") == "no",
         "MANAGED_SMOKE_CONTAINER_MISMATCH")


def create_container(image_id):
    idle_only()
    need(isinstance(image_id, str) and IMAGE.fullmatch(image_id), "INVALID_IMAGE_ID")
    need(image_receipt()["image_id"] == image_id, "IMAGE_NOT_APPROVED")
    old = docker("container", "inspect", SMOKE_NAME, check=False)
    need(old.returncode != 0, "SMOKE_CONTAINER_ALREADY_EXISTS_RECONCILE")
    cid = docker("create", "--pull", "never", "--name", SMOKE_NAME,
                 "--label", "org.spinal.kind=infra-smoke",
                 "--label", "org.spinal.adapter-revision=" + revision(),
                 "--network", "none", "--read-only", "--cap-drop", "ALL",
                 "--security-opt", "no-new-privileges", "--pids-limit", "32",
                 "--memory", "128m", "--cpus", "0.5", "--restart", "no",
                 "--user", "10000:10000", "--entrypoint", "/usr/bin/sleep",
                 image_id, "infinity").stdout.decode().strip()
    verify_smoke_container(inspect_container(cid), cid, image_id)
    docker("start", cid)
    c = inspect_container(cid)
    verify_smoke_container(c, cid, image_id)
    need(c.get("State", {}).get("Running") is True, "SMOKE_CONTAINER_NOT_RUNNING")
    return {"status": "INFRA_SMOKE_CONTAINER_RUNNING", "container_id": cid,
            "image_id": image_id, "compiler_admission": False}


def stop_container(cid):
    idle_only()
    c = inspect_container(cid)
    verify_smoke_container(c, cid)
    if c.get("State", {}).get("Running") is True:
        docker("stop", "--time", "5", cid)
    c = inspect_container(cid)
    verify_smoke_container(c, cid)
    need(c.get("State", {}).get("Running") is False, "SMOKE_STOP_UNVERIFIED")
    return {"status": "INFRA_SMOKE_CONTAINER_STOPPED", "container_id": cid}


def archive_db():
    p = STATE / "archives.sqlite3"
    if exists(p):
        regular(p, True)
    db = sqlite3.connect(p, timeout=5)
    db.execute("PRAGMA journal_mode=DELETE")
    db.execute("PRAGMA synchronous=FULL")
    db.execute("""CREATE TABLE IF NOT EXISTS archives(
        archive_id TEXT PRIMARY KEY, record_json BLOB NOT NULL
    )""")
    db.commit()
    return db


def archive_row(aid):
    need(isinstance(aid, str) and HASH.fullmatch(aid), "INVALID_ARCHIVE_ID")
    with archive_db() as db:
        row = db.execute("SELECT record_json FROM archives WHERE archive_id=?", (aid,)).fetchone()
    if row is None:
        return None
    return json.loads(row[0])


def archive_image(image_id):
    need(isinstance(image_id, str) and IMAGE.fullmatch(image_id), "INVALID_ARCHIVE_IMAGE")
    image = engine_get("/images/" + image_id + "/json")
    cfg = image.get("Config", {})
    labels = cfg.get("Labels") or {}
    need(image.get("Id") == image_id and not cfg.get("Entrypoint") and not cfg.get("Cmd") and
         labels.get("org.spinal.kind") == "archive-smoke" and
         labels.get("org.spinal.payload-sha256") == digest(SMOKE_PAYLOAD) and
         len(image.get("RootFS", {}).get("Layers", [])) == 1,
         "ARCHIVE_IMAGE_NOT_INERT")


def archive_readback(image_id, tmp):
    archive_image(image_id)
    # A stopped container exists solely for docker cp. It is never started.
    cid = docker("create", "--pull", "never", "--network", "none",
                 "--entrypoint", "/spinal/never-execute", image_id).stdout.decode().strip()
    need(HASH.fullmatch(cid), "INVALID_ARCHIVE_CONTAINER")
    try:
        c = inspect_container(cid)
        need(c.get("Image") == image_id and c.get("State", {}).get("Running") is False,
             "ARCHIVE_CONTAINER_IDENTITY")
        target = tmp / "readback.bin"
        docker("cp", cid + ":/spinal/payload.bin", str(target))
        need(read(target, limit=4096) == SMOKE_PAYLOAD, "ARCHIVE_BYTES_MISMATCH")
    finally:
        docker("rm", cid)


def archive_get(aid):
    r = archive_row(aid)
    need(r is not None, "ARCHIVE_NOT_INDEXED")
    need(r.get("archive_id") == aid and r.get("kind") == "TRANSPORT_SMOKE" and
         r.get("registry_admission") is False and r.get("proof_evidence") is False and
         r.get("payload_sha256") == digest(SMOKE_PAYLOAD) and
         r.get("payload_bytes") == len(SMOKE_PAYLOAD), "ARCHIVE_INDEX_MISMATCH")
    dest = ARCHIVES / aid
    directory(dest, True)
    saved = dest / "image.tar"
    need(read(dest / "transport.json", True) == canon(r) + b"\n" and
         regular(saved, True).st_size == r["docker_save_bytes"] and
         file_hash(saved) == r["docker_save_sha256"], "ARCHIVE_SAVED_BYTES_MISMATCH")
    with tempfile.TemporaryDirectory(prefix=".readback-", dir=STATE) as temp:
        archive_readback(r["image_id"], Path(temp))
    return {"status": "ARCHIVE_TRANSPORT_READBACK_PASS", **r}


def archive_smoke():
    idle_only()
    rev = verified_build_inputs()
    aid = digest(SMOKE_PAYLOAD)
    if archive_row(aid) is not None:
        return archive_get(aid)
    dest = ARCHIVES / aid
    need(not exists(dest), "ARCHIVE_STORAGE_RECONCILE")
    tag = "spinal/archive-smoke:sha256-" + aid
    with tempfile.TemporaryDirectory(prefix=".archive-", dir=STATE) as temp:
        p = Path(temp)
        ctx = p / "context"
        ctx.mkdir(mode=0o700)
        write_new(ctx / "payload.bin", SMOKE_PAYLOAD)
        dockerfile = read(ROOT / "releases" / rev / "ops/netcup-docker-adapter/Dockerfile.archive-smoke")
        need(dockerfile == b"FROM scratch\nCOPY payload.bin /spinal/payload.bin\n", "ARCHIVE_DOCKERFILE_MISMATCH")
        write_new(ctx / "Dockerfile", dockerfile)
        found = docker("image", "inspect", tag, check=False)
        if found.returncode != 0:
            docker("build", "--network", "none", "--pull=false",
                   "--label", "org.spinal.kind=archive-smoke",
                   "--label", "org.spinal.payload-sha256=" + aid,
                   "--tag", tag, str(ctx), timeout=120)
        image_id = docker("image", "inspect", "--format", "{{.Id}}", tag).stdout.decode().strip()
        archive_readback(image_id, p)
        out = p / "archive"
        out.mkdir(mode=0o700)
        saved = out / "image.tar"
        docker("image", "save", "-o", str(saved), image_id, timeout=90)
        os.chmod(saved, 0o600)
        with saved.open("rb") as f:
            os.fsync(f.fileno())
        r = {"archive_id": aid, "kind": "TRANSPORT_SMOKE", "image_id": image_id,
             "payload_sha256": aid, "payload_bytes": len(SMOKE_PAYLOAD),
             "docker_save_sha256": file_hash(saved), "docker_save_bytes": saved.stat().st_size,
             "inner_bytes_verified": True, "registry_admission": False,
             "proof_evidence": False}
        write_new(out / "transport.json", canon(r) + b"\n")
        fsync_dir(out)
        os.rename(out, dest)
        fsync_dir(ARCHIVES)
        with archive_db() as db:
            db.execute("INSERT INTO archives VALUES (?,?)", (aid, canon(r)))
            db.commit()
    return archive_get(aid)


def dispatch(req):
    need(isinstance(req, dict) and req.get("schema") == "spinal-docker-request-v1" and
         isinstance(req.get("request_id"), str) and ID.fullmatch(req["request_id"]),
         "INVALID_REQUEST")
    op = req.get("operation")
    need(isinstance(op, str) and op in FIELDS and set(req) ==
         {"schema", "request_id", "operation"} | set(FIELDS[op]), "OPERATION_OR_FIELDS_NOT_ALLOWED")
    if op == "DOCKER_STATUS":
        need(engine_get("/_ping") == b"OK", "DOCKER_PING_FAILED")
        v = engine_get("/version")
        need(isinstance(v.get("Version"), str) and isinstance(v.get("ApiVersion"), str),
             "ENGINE_VERSION_UNAVAILABLE")
        return {"status": "DOCKER_ENGINE_REACHED", "engine_version": v["Version"],
                "engine_api_version": v["ApiVersion"], "revision": revision(),
                "image_build": build_state(), "manager_socket_present": exists(MANAGER)}
    if op == "IMAGE_BUILD":
        return request_build(req["revision"])
    if op == "IMAGE_INSPECT":
        return {"status": "IMAGE_READY", **image_receipt()}
    if op == "CONTAINER_CREATE":
        return create_container(req["image_id"])
    if op == "CONTAINER_STOP":
        return stop_container(req["container_id"])
    if op == "ARCHIVE_SMOKE":
        return archive_smoke()
    if op == "ARCHIVE_GET":
        return archive_get(req["archive_id"])
    with archive_db() as db:
        rows = db.execute("SELECT record_json FROM archives ORDER BY archive_id LIMIT 17").fetchall()
    return {"status": "ARCHIVE_INDEX_READ", "records": [
        json.loads(row[0]) for row in rows[:16]], "more": len(rows) > 16}


def result(req):
    result = dispatch(req)
    return {**result, "request_id": req["request_id"], "request_sha256": digest(canon(req)),
            "compiler_admission_by_adapter": False, "proof_evidence": False}


def blocked(req, why):
    return {"status": "BLOCKED", "reason": why, "request_id": req.get("request_id"),
            "request_sha256": digest(canon(req)), "proof_evidence": False,
            "compiler_admission_by_adapter": False}


def safe_result(req):
    try:
        return result(req)
    except Exception as e:
        why = str(e) if isinstance(e, RuntimeError) else "DOCKER_OPERATION_FAILED_RECONCILE"
        if not re.fullmatch(r"[A-Z0-9_]{3,96}", why):
            why = "DOCKER_OPERATION_FAILED_RECONCILE"
        return blocked(req, why)


def process(req):
    need(isinstance(req, dict) and isinstance(req.get("request_id"), str) and
         ID.fullmatch(req["request_id"]) and isinstance(req.get("operation"), str),
         "INVALID_REQUEST")
    if req["operation"] not in MUTATIONS:
        return safe_result(req)
    path = REQUESTS / (req["request_id"] + ".json")
    rh = digest(canon(req))
    if exists(path):
        row = json.loads(read(path, True))
        need(row["request_sha256"] == rh, "REQUEST_ID_CONFLICT")
        return row["result"] or blocked(req, "INTERRUPTED_REQUEST_RECONCILE")
    write_new(path, canon({"request_sha256": rh, "result": None}))
    r = safe_result(req)
    with tempfile.NamedTemporaryFile(prefix=".receipt-", dir=REQUESTS, delete=False) as f:
        temp = Path(f.name)
        f.write(canon({"request_sha256": rh, "result": r}))
        f.flush()
        os.fsync(f.fileno())
    os.replace(temp, path)
    fsync_dir(REQUESTS)
    return r


def serve_one():
    root_host()
    for path in (ROOT, STATE, REQUESTS, ARCHIVES, STATE / "docker-config"):
        directory(path, path != ROOT)
    with socket.socket(fileno=os.dup(0)) as conn:
        _, uid, _ = struct.unpack("3i", conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
        need(uid == runner().pw_uid, "CALLER_UID_REJECTED")
        conn.settimeout(5)
        with conn.makefile("rb") as f:
            raw = f.readline(4097)
        need(0 < len(raw) <= 4096 and raw.endswith(b"\n"), "REQUEST_SIZE")
        req = json.loads(raw)
        fd = os.open(STATE / "operation.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            s = os.fstat(fd)
            need(stat.S_ISREG(s.st_mode) and s.st_uid == 0 and not s.st_mode & 0o077, "UNSAFE_LOCK")
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            r = process(req)
        finally:
            os.close(fd)
        conn.sendall(canon(r) + b"\n")


if __name__ == "__main__":
    os.umask(0o077)
    try:
        need(len(os.sys.argv) == 2 and os.sys.argv[1] == "serve-one", "FIXED_ENTRYPOINT_REQUIRED")
        serve_one()
    except Exception:
        try:
            os.write(1, canon({"status": "BLOCKED", "reason": "DOCKER_ADAPTER_REQUEST_REJECTED",
                               "compiler_admission_by_adapter": False, "proof_evidence": False}) + b"\n")
        except OSError:
            pass

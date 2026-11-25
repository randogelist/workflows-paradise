#!/usr/bin/env python3
"""Stage-1 independent Netcup Docker lifecycle manager. No Lean execution.

The socket supports the existing gateway RPC shape but deliberately refuses
live lease acquisition, work and release until source/cache/exit controls
are implemented and reviewed. The administrator-only smoke path exercises
the actual isolated idle-container lifecycle, never the registry.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import socket
import socketserver
import stat
import struct
import subprocess
import tempfile
import uuid

HOST = "v2202607376101477840"
TOOLCHAIN = "leanprover/lean4:v4.33.0"
ROOT = Path("/var/lib/spinal-container-manager")
CONFIG = Path("/etc/spinal-container-manager/manager.json")
SOCKET = "/run/spinal-container-manager/backend.sock"
WRAPPER = Path("/opt/spinal/container-manager/worker.sh")
DOCKER_CONFIG = "/etc/spinal-container-manager/docker-cli"
SLOTS = tuple(f"Leaner_{i:02d}" for i in range(1, 9))
HEX = re.compile(r"[0-9a-f]{64}\Z")
IMAGE = re.compile(r"sha256:[0-9a-f]{64}\Z")
LIMIT = 1048576
UID = 10001
# Cannot be changed by a mailbox event or JSON config.
LIVE_BACKEND_IMPLEMENTED = False

class Blocked(Exception):
    pass

def need(ok, code):
    if not ok:
        raise Blocked(code)

def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True).encode()

def digest(obj):
    return hashlib.sha256(canonical(obj)).hexdigest()

def sha_file(path):
    h = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1048576), b""):
            h.update(chunk)
    return h.hexdigest()

def trusted(path, directory=False):
    path = Path(path)
    need(path.is_absolute() and path.resolve(strict=True) == path,
         "UNTRUSTED_PATH")
    for parent in (path, *path.parents):
        st = parent.stat()
        need(st.st_uid == 0 and not st.st_mode & 0o022,
             "UNTRUSTED_OWNERSHIP")
        need((stat.S_ISDIR(st.st_mode) if parent != path or directory
              else stat.S_ISREG(st.st_mode)), "UNTRUSTED_FILE_TYPE")
    return path

def strict_pairs(pairs):
    result = {}
    for k, v in pairs:
        need(k not in result, "DUPLICATE_JSON_KEY")
        result[k] = v
    return result

def decode(data):
    need(len(data) <= LIMIT, "MESSAGE_TOO_LARGE")
    return json.loads(data, object_pairs_hook=strict_pairs)

def save(path, obj):
    """Root-owned metadata only. Atomic rename and directory fsync."""
    trusted(path.parent, directory=True)
    fd, temp = tempfile.mkstemp(prefix=".state-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as file:
            file.write(canonical(obj) + b"\n")
            file.flush()
            os.fsync(file.fileno())
        os.replace(temp, path)
        dfd = os.open(path.parent, os.O_DIRECTORY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)

def config():
    p = trusted(CONFIG)
    obj = decode(p.read_bytes())
    need(set(obj) == {"schema", "image_id", "image_manifest_digest",
                     "wrapper_sha256", "smoke_enabled", "live_admission"},
         "CONFIG_FIELDS")
    need(obj["schema"] == "spinal-container-manager-config-v1" and
         obj["live_admission"] is False and type(obj["smoke_enabled"]) is bool,
         "LIVE_ADMISSION_FORBIDDEN")
    return obj

def docker(*args):
    # No untrusted shell, PATH lookup, Docker context or inherited credentials.
    p = subprocess.run(
        ["/usr/bin/docker", "--host", "unix:///var/run/docker.sock",
         "--config", DOCKER_CONFIG, *args],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, env={"PATH": "/usr/bin:/bin",
                                      "LC_ALL": "C", "HOME": "/nonexistent"},
        timeout=45, check=False)
    need(p.returncode == 0 and len(p.stdout) <= 4 * LIMIT,
         "DOCKER_OPERATION_FAILED")
    return p.stdout.decode("utf-8", errors="strict").strip()

def inspect_image(cfg):
    image = cfg["image_id"]
    need(isinstance(image, str) and IMAGE.fullmatch(image),
         "IMAGE_ID_UNINSTANTIATED")
    expected = cfg["image_manifest_digest"]
    need(isinstance(expected, str) and IMAGE.fullmatch(expected),
         "IMAGE_MANIFEST_DIGEST_UNINSTANTIATED")
    rows = json.loads(docker("image", "inspect", image))
    need(len(rows) == 1, "IMAGE_INSPECTION_AMBIGUOUS")
    row = rows[0]
    need(row["Id"] == image and row["Os"] == "linux" and
         row["Architecture"] == "amd64", "IMAGE_ID_OR_PLATFORM_MISMATCH")
    need(any(x.endswith("@" + expected) for x in row.get("RepoDigests", [])),
         "MANIFEST_DIGEST_NOT_PRESENT")
    # An inherited VOLUME creates an uncontrolled writable mount.
    need(not row["Config"].get("Volumes"), "IMAGE_HAS_DECLARED_VOLUMES")
    need(isinstance(cfg["wrapper_sha256"], str) and
         HEX.fullmatch(cfg["wrapper_sha256"]) and
         sha_file(trusted(WRAPPER)) == cfg["wrapper_sha256"],
         "WRAPPER_HASH_MISMATCH")
    return image

def inspect_container(cid, rec):
    need(isinstance(cid, str) and HEX.fullmatch(cid), "INVALID_CONTAINER_ID")
    rows = json.loads(docker("container", "inspect", cid))
    need(len(rows) == 1, "AMBIGUOUS_CONTAINER")
    row = rows[0]
    hc = row["HostConfig"]
    cc = row["Config"]
    labels = cc.get("Labels", {})
    need(row["Id"] == cid and row["Image"] == rec["image_id"] and
         row["Name"] == "/" + rec["name"] and
         labels.get("spinal.manager") == "candidate-v1" and
         labels.get("spinal.binding") == rec["binding_sha256"] and
         labels.get("spinal.purpose") == rec["purpose"],
         "CONTAINER_IDENTITY_MISMATCH")
    need(cc["User"] == "10001:10001" and cc["Entrypoint"] == ["/bin/sh"] and
         cc["Cmd"] == ["/opt/spinal/worker.sh", "idle"] and
         hc["ReadonlyRootfs"] and not hc["Privileged"] and
         hc["NetworkMode"] == "none" and not hc.get("CapAdd") and
         "ALL" in (hc.get("CapDrop") or []) and
         "no-new-privileges" in " ".join(hc.get("SecurityOpt") or []) and
         hc["Memory"] == rec["memory_bytes"] and
         hc["MemorySwap"] == rec["memory_bytes"] and
         hc["NanoCpus"] == rec["nano_cpus"] and
         hc["PidsLimit"] == rec["pids_limit"] and
         hc["RestartPolicy"]["Name"] == "no" and
         hc["LogConfig"]["Type"] == "none", "CONTAINER_SANDBOX_MISMATCH")
    expected = {"/work": (rec["workspace"], True),
                "/opt/spinal/worker.sh": (str(WRAPPER), False)}
    mounts = row.get("Mounts", [])
    need(len(mounts) == len(expected), "UNEXPECTED_MOUNT")
    for m in mounts:
        need(m["Type"] == "bind" and
             expected.get(m["Destination"]) == (m["Source"], m["RW"]),
             "MOUNT_IDENTITY_MISMATCH")
    need(set(hc.get("Tmpfs") or {}) == {"/tmp"}, "UNEXPECTED_TMPFS")
    return row["State"]

def create_args(rec):
    # All mounts, environment, commands and limits are host-generated.
    return (
        "container", "create", "--pull=never", "--name", rec["name"],
        "--label", "spinal.manager=candidate-v1",
        "--label", "spinal.binding=" + rec["binding_sha256"],
        "--label", "spinal.purpose=" + rec["purpose"],
        "--user", "10001:10001", "--network", "none",
        "--read-only", "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges",
        "--ipc", "private", "--restart", "no", "--no-healthcheck",
        "--memory", str(rec["memory_bytes"]),
        "--memory-swap", str(rec["memory_bytes"]),
        "--cpus", str(rec["nano_cpus"] / 1000000000),
        "--pids-limit", str(rec["pids_limit"]),
        "--log-driver", "none",
        "--tmpfs", "/tmp:rw,nosuid,nodev,noexec,size=64m,mode=1777",
        "--mount", "type=bind,src=" + rec["workspace"] + ",dst=/work",
        "--mount", "type=bind,src=" + str(WRAPPER) +
        ",dst=/opt/spinal/worker.sh,readonly",
        "--env", "SPINAL_TOOLCHAIN=" + TOOLCHAIN,
        "--env", "HOME=/work/home",
        "--env", "PATH=/usr/bin:/bin",
        "--env", "LD_PRELOAD=",
        "--env", "LD_LIBRARY_PATH=",
        "--workdir", "/work", "--entrypoint", "/bin/sh",
        rec["image_id"], "/opt/spinal/worker.sh", "idle",
    )

def smoke():
    """Actual idle-only start/inspect/stop/remove, no proof or registration."""
    cfg = config()
    need(cfg["smoke_enabled"], "ADMIN_SMOKE_DISABLED")
    image = inspect_image(cfg)
    root = trusted(ROOT, directory=True)
    smoke_root = root / "smoke"
    smoke_root.mkdir(mode=0o700, exist_ok=True)
    trusted(smoke_root, directory=True)
    sid = uuid.uuid4().hex
    directory = smoke_root / sid
    directory.mkdir(mode=0o700)
    workspace = directory / "work"
    workspace.mkdir(mode=0o700)
    os.chown(workspace, UID, UID)
    for name in ("source", "home", "output", "last-good"):
        child = workspace / name
        child.mkdir(mode=0o700)
        os.chown(child, UID, UID)
    rec = {
        "schema": "spinal-idle-lifecycle-v1", "purpose": "ADMIN_SMOKE",
        "binding_sha256": digest({"smoke_id": sid, "image_id": image,
                                  "toolchain": TOOLCHAIN}),
        "name": "spinal-smoke-" + sid, "image_id": image,
        "workspace": str(workspace), "toolchain": TOOLCHAIN,
        "memory_bytes": 536870912, "nano_cpus": 500000000, "pids_limit": 64,
        "container_id": None, "phase": "CREATING",
        "lean_execution": "NONE", "classification": "INFRASTRUCTURE_ONLY",
    }
    path = directory / "state.json"
    save(path, rec)
    # Any interruption or failed inspection leaves a durable nonterminal
    # record and private workspace. Never guess that teardown succeeded.
    cid = docker(*create_args(rec))
    need(HEX.fullmatch(cid), "CREATE_OUTCOME_AMBIGUOUS")
    rec.update(container_id=cid, phase="CREATED")
    save(path, rec)
    need(not inspect_container(cid, rec)["Running"], "UNEXPECTED_RUNNING")
    docker("container", "start", cid)
    need(inspect_container(cid, rec)["Running"], "IDLE_NOT_RUNNING")
    rec["phase"] = "IDLE_RUNNING"
    save(path, rec)
    rec["phase"] = "STOPPING"
    save(path, rec)
    docker("container", "stop", "--time", "5", cid)
    need(not inspect_container(cid, rec)["Running"], "STOP_UNCONFIRMED")
    rec["phase"] = "STOPPED"
    save(path, rec)
    docker("container", "rm", cid)
    remaining = docker("container", "ls", "-a", "--no-trunc", "--quiet",
                       "--filter", "id=" + cid)
    need(not remaining, "REMOVAL_UNCONFIRMED")
    rec["phase"] = "SMOKE_COMPLETE"
    save(path, rec)
    print(canonical(rec).decode())

def dispatch(obj):
    need(isinstance(obj, dict) and set(obj) ==
         {"operation", "worker_id", "payload"}, "RPC_FIELDS")
    slot, op = obj["worker_id"], obj["operation"]
    need(slot in SLOTS and op in ("probe", "acquire", "release", "work"),
         "RPC_OPERATION")
    need(isinstance(obj["payload"], dict), "RPC_PAYLOAD")
    # Crucial: readiness is never inferred from Docker reachability.
    if op == "probe":
        need(obj["payload"] == {}, "PROBE_PAYLOAD")
        try:
            inspect_image(config())
            image_status = "METADATA_MATCH_ONLY"
        except (Blocked, OSError, ValueError, KeyError, subprocess.SubprocessError):
            image_status = "UNVERIFIED"
        return {"worker_id": slot, "status": "NOT_READY",
                "independent_netcup_service": True,
                "isolated_workspace": False,
                "immutable_dependencies_verified": False,
                "lease_fencing_supported": False,
                "image_status": image_status,
                "classification_ceiling": "INFRASTRUCTURE_ONLY",
                "lean_execution": "NONE",
                "obstruction": "SOURCE_CACHE_LEASE_AND_EXIT_ADAPTERS_PENDING"}
    raise Blocked("LIVE_BACKEND_NOT_IMPLEMENTED")

class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        self.request.settimeout(5)
        cred = self.request.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED,
                                      struct.calcsize("3i"))
        _, uid, _ = struct.unpack("3i", cred)
        # No access from spinal-runner, ordinary users or compiler containers.
        if uid != pwd.getpwnam("spinal-control").pw_uid:
            return
        try:
            line = self.rfile.readline(LIMIT + 1)
            need(line.endswith(b"\n") and len(line) <= LIMIT, "BAD_FRAME")
            response = dispatch(decode(line))
        except Exception:
            response = {"status": "BLOCKED",
                        "obstruction": "BACKEND_REQUEST_REJECTED",
                        "classification_ceiling": "INFRASTRUCTURE_ONLY"}
        self.wfile.write(canonical(response) + b"\n")

class Server(socketserver.UnixStreamServer):
    request_queue_size = 8

def serve():
    config()
    trusted(ROOT, directory=True)
    parent = trusted(Path(SOCKET).parent, directory=True)
    need(not os.path.lexists(SOCKET), "SOCKET_ALREADY_EXISTS")
    with Server(SOCKET, Handler) as server:
        os.chown(SOCKET, 0, pwd.getpwnam("spinal-control").pw_gid)
        os.chmod(SOCKET, 0o660)
        try:
            server.serve_forever()
        finally:
            if Path(SOCKET).parent == parent:
                os.unlink(SOCKET)

def main():
    need(os.getuid() == 0 and os.uname().nodename.split(".")[0] == HOST,
         "AUTHORIZED_NETCUP_ADMIN_REQUIRED")
    need(not LIVE_BACKEND_IMPLEMENTED, "UNREVIEWED_ACTIVATION")
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=("serve", "admin-smoke"))
    args = p.parse_args()
    if args.mode == "serve":
        serve()
    else:
        smoke()

if __name__ == "__main__":
    main()

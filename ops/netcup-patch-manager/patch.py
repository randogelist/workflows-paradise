#!/usr/bin/env python3
"""Exact-revision Netcup patch relay: file staging only, no service activation."""
import argparse
import ast
import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import shutil
import socket
import stat
import subprocess
import tempfile
import time

HOST = "v2202607376101477840"
RUNNER = "spinal-runner"
ROOT_REPO = Path("/root/workflows-paradise-provider")
ROOT = Path("/var/lib/spinal-patch-manager")
RELEASES = Path("/opt/spinal/native-v5/releases")
SCRIPT = "ops/netcup-patch-manager/patch.py"
API = "ops/netcup-native-api/candidate-v5/"
FILES = (
    API + "native_v5.py", API + "openapi.json",
    API + "spinal-native-v5.service.example", API + "principals.example.json",
    API + "README.md", "templates/LEANER_DEFAULT_433_LIBRARY_PROFILE.json",
    "schemas/NETCUP_LIBRARY_FINAL_PASS_RECEIPT.schema.json",
    "schemas/SPINAL_LIBRARY_PACKAGE_MANIFEST.schema.json",
    "schemas/LEANER_BRANCH_UNCONDITIONAL_FLAG.schema.json",
    "templates/LEANER_IDENTITY_FINALIZATION.json",
    "templates/LEANER_BRANCH_FLAG_STATUS.json",
    "provider/LEANER_BINARY_LIBRARY_PROTOCOL.md",
    "provider/LEANER_IDENTITY_FINALIZATION.md",
    "provider/LEANER_BRANCH_UNCONDITIONAL_FLAG.md",
)
SHA = re.compile(r"[0-9a-f]{40}\Z")
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{2,95}\Z")
LIMIT = 1024 * 1024
ROUTES = {"/api/v1/feed": "post", "/api/v1/status/{request_id}": "get",
          "/api/v1/reset_target": "post", "/api/v1/reset_local": "post",
          "/api/v1/supply_identity": "post"}
ENV = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C",
       "GIT_TERMINAL_PROMPT": "0", "GIT_CONFIG_NOSYSTEM": "1"}


def need(ok, code):
    if not ok:
        raise RuntimeError(code)


def canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def emit(obj):
    print(canon(obj).decode(), flush=True)


def call(args, timeout=20):
    return subprocess.check_output(args, env=dict(ENV,
        HOME=pwd.getpwuid(os.getuid()).pw_dir), timeout=timeout)


def git(repo, *args):
    return call(["/usr/bin/git", "-C", str(repo), *args])


def host():
    need(socket.gethostname().split(".")[0] == HOST, "WRONG_HOST")


def runner():
    p = pwd.getpwnam(RUNNER)
    need(p.pw_uid > 0 and not set(call(["/usr/bin/id", "-nG", RUNNER]).decode().split())
         & {"root", "sudo", "wheel", "docker", "lxd", "libvirt"},
         "PRIVILEGED_RUNNER_REJECTED")
    return p


def safe_dir(p, uid, mode=None):
    if mode is not None:
        try:
            p.mkdir(mode=0o700)
            p.chmod(mode)
        except FileExistsError:
            pass
    s = p.lstat()
    need(stat.S_ISDIR(s.st_mode) and s.st_uid == uid and
         not s.st_mode & 0o022, "UNSAFE_DIRECTORY")


def safe_file(p, uid, private=False):
    s = p.lstat()
    need(stat.S_ISREG(s.st_mode) and s.st_uid == uid and
         not s.st_mode & 0o022 and (not private or not s.st_mode & 0o077),
         "UNSAFE_FILE")
    return s


def write(p, data, mode=0o600):
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as f:
        os.fchmod(f.fileno(), mode)
        f.write(data)
        f.flush()
        os.fsync(f.fileno())


def sync_dir(p):
    fd = os.open(p, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def lock(p, uid):
    fd = os.open(p, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    s = os.fstat(fd)
    if not (stat.S_ISREG(s.st_mode) and s.st_uid == uid and not s.st_mode & 0o077):
        os.close(fd)
        raise RuntimeError("UNSAFE_LOCK")
    fcntl.flock(fd, fcntl.LOCK_EX)
    return fd


def blob(repo, rev, path):
    row = git(repo, "ls-tree", rev, "--", path).decode("ascii").rstrip("\n")
    match = re.fullmatch(r"100644 blob ([0-9a-f]{40})\t" + re.escape(path), row)
    need(match is not None, "NONREGULAR_OR_MISSING_GIT_BLOB")
    size = int(git(repo, "cat-file", "-s", match.group(1)))
    need(0 < size <= LIMIT, "PATCH_MEMBER_SIZE")
    data = git(repo, "cat-file", "blob", match.group(1))
    need(len(data) == size, "PATCH_MEMBER_SIZE_CHANGED")
    return data


def validate(payload):
    need(set(payload) == set(FILES), "PATCH_FILE_SET")
    for p, data in payload.items():
        if p.endswith(".py"):
            ast.parse(data.decode("utf-8", "strict"), filename=p)
        elif p.endswith(".json"):
            json.loads(data.decode("utf-8", "strict"))
    api = json.loads(payload[API + "openapi.json"])
    need(set(api["paths"]) == set(ROUTES) and all(
        set(api["paths"][p]) == {m} for p, m in ROUTES.items()),
        "PUBLIC_ROUTE_MISMATCH")
    profile = json.loads(payload["templates/LEANER_DEFAULT_433_LIBRARY_PROFILE.json"])
    need(profile["toolchain"] == "leanprover/lean4:v4.33.0" and
         profile["admission_enabled"] is False and
         not any(profile["mathlib"].values()) and
         "/cache/mathlib" not in profile["read_only_mounts"],
         "FOUNDATION_OR_ADMISSION_MISMATCH")
    need(json.loads(payload[API + "principals.example.json"])["principals"] == [],
         "NONEMPTY_CREDENTIAL_TEMPLATE")


def manifest(rev, payload):
    return canon({"schema": "spinal-native-v5-patch-manifest-v1",
                  "revision": rev, "operation": "INSTALL_RELEASE_ONLY",
                  "members": {p: {"sha256": digest(b), "bytes": len(b)}
                              for p, b in payload.items()},
                  "compiler_admission": False})


def read_revision(repo, rev, anchor):
    need(isinstance(rev, str) and SHA.fullmatch(rev), "INVALID_REVISION")
    need(SHA.fullmatch(anchor) or anchor == "refs/remotes/origin/main",
         "INVALID_ANCHOR")
    need(git(repo, "cat-file", "-t", rev).strip() == b"commit", "NOT_COMMIT")
    git(repo, "merge-base", "--is-ancestor", rev, anchor)
    payload = {p: blob(repo, rev, p) for p in FILES}
    validate(payload)
    return payload, manifest(rev, payload)


def read_bundle(root, rev, uid):
    safe_dir(root, uid)
    m = root / "manifest.json"
    need(safe_file(m, uid).st_size <= LIMIT, "MANIFEST_SIZE")
    raw = m.read_bytes()
    payload = {}
    for p in FILES:
        f = root / "files" / p
        for parent in f.parents:
            if parent == root:
                break
            safe_dir(parent, uid)
        need(safe_file(f, uid).st_size <= LIMIT, "PATCH_MEMBER_SIZE")
        payload[p] = f.read_bytes()
    expected = {"manifest.json"} | {"files/" + p for p in FILES}
    actual = set()
    for d, dirs, files in os.walk(root, followlinks=False):
        for n in dirs:
            safe_dir(Path(d) / n, uid)
        for n in files:
            f = Path(d) / n
            safe_file(f, uid)
            actual.add(f.relative_to(root).as_posix())
    need(actual == expected and raw == manifest(rev, payload), "PATCH_MANIFEST_MISMATCH")
    validate(payload)
    return payload, raw


def install(parent, rev, payload, raw, uid):
    fd = lock(parent / ".install.lock", uid)
    tmp = None
    try:
        final = parent / rev
        if final.exists() or final.is_symlink():
            old, old_raw = read_bundle(final, rev, uid)
            need(old == payload and old_raw == raw, "EXISTING_RELEASE_CONFLICT")
            return
        tmp = Path(tempfile.mkdtemp(prefix=".stage-", dir=parent))
        write(tmp / "manifest.json", raw)
        for p, data in payload.items():
            f = tmp / "files" / p
            f.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            write(f, data)
        read_bundle(tmp, rev, uid)
        for d, _, _ in os.walk(tmp, topdown=False):
            sync_dir(Path(d))
        os.rename(tmp, final)
        tmp = None
        sync_dir(parent)
        read_bundle(final, rev, uid)
    finally:
        if tmp is not None:
            shutil.rmtree(tmp)
        os.close(fd)


def result(status, rev, raw):
    return {"status": status, "revision": rev, "manifest_sha256": digest(raw),
            "compiler_admission": False, "services_changed": False}


def relay(event_path, anchor):
    host()
    p = runner()
    need(os.getuid() == p.pw_uid, "RUNNER_IDENTITY_MISMATCH")
    need(event_path.stat().st_size <= 4096, "EVENT_SIZE")
    event = json.loads(event_path.read_bytes())
    need(set(event) == {"schema", "event_id", "revision", "operation"} and
         event["schema"] == "spinal-netcup-patch-event-v1" and
         ID.fullmatch(event["event_id"]) and event["event_id"] == event_path.stem and
         event["operation"] in ("STAGE_NATIVE_V5", "APPLY_APPROVED_NATIVE_V5"),
         "INVALID_EVENT")
    rev = event["revision"]
    payload, raw = read_revision(Path.cwd(), rev, anchor)
    home = Path(p.pw_dir)
    safe_dir(home, p.pw_uid)
    inbox = home / ".spinal-patch-inbox"
    safe_dir(inbox, p.pw_uid, 0o700)
    install(inbox, rev, payload, raw, p.pw_uid)
    emit(result("PATCH_STAGED", rev, raw))
    if event["operation"] == "STAGE_NATIVE_V5":
        return
    client = ROOT / "grants" / rev / "client"
    key, known = client / "id_ed25519", client / "known_hosts"
    try:
        for d in (ROOT, ROOT / "grants", ROOT / "grants" / rev, client):
            safe_dir(d, 0)
        safe_file(key, p.pw_uid, True)
        safe_file(known, 0)
    except (OSError, RuntimeError):
        raise RuntimeError("SSH_ADMIN_GRANT_REQUIRED") from None
    reply = call(["/usr/bin/ssh", "-n", "-F", "/dev/null",
                  "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
                  "-o", "IdentitiesOnly=yes", "-o", "UserKnownHostsFile=" + str(known),
                  "-o", "GlobalKnownHostsFile=/dev/null", "-o", "HostKeyAlgorithms=ssh-ed25519",
                  "-o", "RequestTTY=no", "-o", "ClearAllForwardings=yes",
                  "-o", "ConnectTimeout=5", "-o", "ServerAliveInterval=10",
                  "-o", "ServerAliveCountMax=3", "-i", str(key),
                  "root@127.0.0.1", "spinal-patch-v1 " + rev], timeout=90)
    expected = result("PATCH_RELEASE_INSTALLED", rev, raw)
    need(len(reply) <= 4096 and json.loads(reply) == expected, "SSH_RECEIPT_MISMATCH")
    emit(expected)


def authorize(rev):
    host()
    need(os.getuid() == 0, "ADMIN_REQUIRED")
    p = runner()
    safe_dir(ROOT_REPO, 0)
    payload, raw = read_revision(ROOT_REPO, rev, "refs/remotes/origin/main")
    reviewed = blob(ROOT_REPO, rev, SCRIPT)
    need(Path(__file__).read_bytes() == reviewed, "REVIEWED_SCRIPT_MISMATCH")
    safe_dir(ROOT, 0, 0o711)
    grants = ROOT / "grants"
    safe_dir(grants, 0, 0o711)
    grant = grants / rev
    grant.mkdir(mode=0o700)
    grant.chmod(0o711)
    approved = grant / "approved"
    safe_dir(approved, 0, 0o700)
    install(approved, rev, payload, raw, 0)
    write(grant / "patch.py", reviewed)
    expires = int(time.time()) + 45 * 60
    write(grant / "expires", str(expires).encode())
    client = grant / "client"
    client.mkdir(mode=0o700)
    os.chown(client, 0, p.pw_gid)
    client.chmod(0o750)
    with tempfile.TemporaryDirectory(dir=grant) as tmp:
        k = Path(tmp) / "key"
        call(["/usr/bin/ssh-keygen", "-q", "-t", "ed25519", "-N", "",
              "-C", "spinal-patch-" + rev, "-f", str(k)])
        pub = k.with_suffix(".pub").read_text().strip()
        need(re.fullmatch(r"ssh-ed25519 [A-Za-z0-9+/=]+ spinal-patch-" + rev, pub),
             "INVALID_GENERATED_PUBLIC_KEY")
        hostkey = Path("/etc/ssh/ssh_host_ed25519_key.pub")
        safe_file(hostkey, 0)
        parts = hostkey.read_text().split()
        need(len(parts) >= 2 and parts[0] == "ssh-ed25519" and
             re.fullmatch(r"[A-Za-z0-9+/=]+", parts[1]), "INVALID_HOST_KEY")
        write(client / "known_hosts", ("127.0.0.1 " + " ".join(parts[:2]) + "\n").encode(), 0o640)
        os.chown(client / "known_hosts", 0, p.pw_gid)
        write(client / "id_ed25519", k.read_bytes(), 0o400)
        os.chown(client / "id_ed25519", p.pw_uid, p.pw_gid)
        sshdir = Path("/root/.ssh")
        safe_dir(sshdir, 0, 0o700)
        ak = sshdir / "authorized_keys"
        fd = os.open(ak, os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "ab") as f:
            st = os.fstat(f.fileno())
            need(stat.S_ISREG(st.st_mode) and st.st_uid == 0 and
                 not st.st_mode & 0o077, "UNSAFE_AUTHORIZED_KEYS")
            fcntl.flock(f.fileno(), fcntl.LOCK_EX)
            stamp = datetime.datetime.fromtimestamp(expires, datetime.timezone.utc).strftime("%Y%m%d%H%M%SZ")
            cmd = "/usr/bin/python3 -I " + str(grant / "patch.py") + " apply " + rev
            f.write(('\nrestrict,from="127.0.0.1",expiry-time="' + stamp +
                     '",command="' + cmd + '" ' + pub + "\n").encode("ascii"))
            f.flush()
            os.fsync(f.fileno())
    emit({"status": "SSH_ONE_SHOT_PATCH_AUTHORIZED", "revision": rev,
          "manifest_sha256": digest(raw), "expires_utc": stamp,
          "private_key_on_netcup_only": True})


def apply(rev):
    host()
    need(os.getuid() == 0 and SHA.fullmatch(rev), "ADMIN_OR_REVISION_MISMATCH")
    need(os.environ.get("SSH_ORIGINAL_COMMAND") == "spinal-patch-v1 " + rev and
         os.environ.get("SSH_CONNECTION", "").split(" ")[0] == "127.0.0.1",
         "FORCED_COMMAND_REQUIRED")
    grant = ROOT / "grants" / rev
    need(Path(__file__) == grant / "patch.py", "WRONG_APPROVED_SCRIPT")
    for d in (ROOT, ROOT / "grants", grant):
        safe_dir(d, 0)
    safe_file(grant / "expires", 0, True)
    fd = lock(grant / ".apply.lock", 0)
    try:
        need(time.time() < int((grant / "expires").read_text()), "GRANT_EXPIRED")
        (grant / "consumed").mkdir(mode=0o700)
        sync_dir(grant)
        (grant / "client" / "id_ed25519").unlink(missing_ok=True)
        payload, raw = read_bundle(grant / "approved" / rev, rev, 0)
        for d in (Path("/opt/spinal"), Path("/opt/spinal/native-v5"), RELEASES):
            safe_dir(d, 0, 0o700)
        install(RELEASES, rev, payload, raw, 0)
        receipt = result("PATCH_RELEASE_INSTALLED", rev, raw)
        write(grant / "consumed" / "receipt.json", canon(receipt))
        sync_dir(grant / "consumed")
        emit(receipt)
    finally:
        os.close(fd)


def main():
    p = argparse.ArgumentParser()
    subs = p.add_subparsers(dest="command", required=True)
    r = subs.add_parser("relay")
    r.add_argument("event", type=Path)
    r.add_argument("anchor")
    for name in ("authorize", "apply"):
        q = subs.add_parser(name)
        q.add_argument("revision")
    a = p.parse_args()
    os.umask(0o077)
    try:
        if a.command == "relay":
            relay(a.event, a.anchor)
        elif a.command == "authorize":
            authorize(a.revision)
        else:
            apply(a.revision)
    except RuntimeError as e:
        msg = str(e)
        print(msg if re.fullmatch(r"[A-Z][A-Z0-9_]{2,95}", msg) else
              "PATCH_OPERATION_BLOCKED", flush=True)
        raise SystemExit(1) from None
    except (OSError, ValueError, TypeError, KeyError, SyntaxError, subprocess.SubprocessError):
        print("PATCH_OPERATION_FAILED_RECONCILE", flush=True)
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()

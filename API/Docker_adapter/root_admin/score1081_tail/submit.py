"""Submit or recover the fixed synthetic score tail replay on the designated Netcup runner."""
import base64
import io
import json
import os
from pathlib import Path
import re
import runpy
import stat
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "score1081"))
sys.path.insert(0, str(HERE.parent))
import primeroot_ci as v1
import relay
import score_relay as original


OP = "RUN_PRIMEROOT1081_TAIL_REPLAY"
JOB = "ROOT-ADMIN-DEPLOY-20261128-11"
REQUEST = "score1081_tail_request.json"
ROOT_PIN = "366479c9ec1f7be8e52a90bc435c4521747a5d49"
REFERENCE_SHA = "f25df3b1d68fea3887056eed5bef437bf907884a2e4262d1874d8337437838b6"
IMAGE = "docker.io/library/python@sha256:5f6832e5000620ac0f6262ae9f99c58315ed38f0c10d6898d6a69f3da72e2f02"
C_FILES = ("main.c", "pr_rng.c", "pr_rng.h", "pr_sha.c", "pr_sha.h")
PINS = ("source_revision", "source_sha256", "protocol_sha256")
require = relay.require
canonical = original.canonical
sha = original.sha


def request_file():
    with os.fdopen(os.open(HERE.parent / REQUEST, os.O_RDONLY | os.O_NOFOLLOW), "rb") as stream:
        require(stat.S_ISREG(os.fstat(stream.fileno()).st_mode), "REQUEST_NOT_REGULAR")
        raw = stream.read(4097)
    require(len(raw) <= 4096, "REQUEST_TOO_LARGE")
    request = json.loads(raw, object_pairs_hook=relay.unique_object)
    require(isinstance(request, dict) and
            set(request) == {"schema", "operation", "request_id", "enabled", *PINS} and
            request["schema"] == "user-root-admin-request-v1" and request["operation"] == OP and
            request["request_id"] == JOB and type(request["enabled"]) is bool, "INVALID_TAIL_REQUEST")
    if not request["enabled"] and all(request[k] is None for k in PINS):
        return request, raw
    for key, pattern in zip(PINS, (relay.HEX40, relay.HEX64, relay.HEX64)):
        require(isinstance(request[key], str) and pattern.fullmatch(request[key]), "INVALID_TAIL_PINS")
    return request, raw


def check_live_request(raw):
    url = f"https://api.github.com/repos/{original.REPO}/contents/{original.SCOPE}{REQUEST}?ref=main"
    headers = {"User-Agent": "Netcup-Score-Tail-Relay", "Accept": "application/vnd.github.raw+json",
               "Authorization": "Bearer " + os.environ["SCORE_READ_TOKEN"]}
    opener = urllib.request.build_opener(relay.NoRedirect())
    with opener.open(urllib.request.Request(url, headers=headers), timeout=15) as response:
        require(response.read(4097) == raw, "ACTIVATION_SUPERSEDED")


def job_body(request, head):
    revision = request["source_revision"]
    subprocess.run(["git", "-C", str(HERE), "merge-base", "--is-ancestor", revision, head],
                   check=True, timeout=10, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for name in ("primeroot_ci.py", "primeroot_verify.py", "relay.py", "score1081/score_relay.py",
                 "score1081/score_receipt.py"):
        v1.pinned(ROOT_PIN, name)
    names = (*C_FILES, "protocol.md", "reference.json", "verify.py", "worker.py", "submit.py")
    files = {name: v1.pinned(revision, "score1081_tail/" + name) for name in names}
    manifest = {key: files[key].decode("utf-8") for key in (*C_FILES, "protocol.md", "reference.json", "verify.py")}
    require(sha(canonical({k: manifest[k] for k in C_FILES})) == request["source_sha256"] and
            sha(files["protocol.md"]) == request["protocol_sha256"] and
            sha(files["reference.json"]) == REFERENCE_SHA, "TAIL_SOURCE_BINDING")
    reader = ("import base64,sys,zlib;"
              "exec(compile(zlib.decompress(base64.b64decode(sys.argv.pop(1),validate=True)),"
              "'worker.py','exec'))")
    # Reuse the compiler image that already served the four-shard Bitcoin experiment.
    # The process has no host mounts and cannot fetch an image or open the network.
    args = ["/usr/bin/docker", "--host", "unix:///var/run/docker.sock", "run", "--rm",
            "--pull=never", "--platform=linux/amd64", "--network=none", "--read-only",
            "--user=65534:65534", "--cap-drop=ALL", "--security-opt=no-new-privileges",
            "--memory=256m", "--cpus=2", "--pids-limit=32", "--hostname=primeroot1081",
            "--workdir=/tmp", "--tmpfs=/tmp:rw,exec,nosuid,nodev,size=64m,mode=1777",
            "--entrypoint=/usr/local/bin/python3", IMAGE, "-I", "-c", reader,
            v1.encoded(files["worker.py"]), v1.encoded(canonical(manifest))]
    body = {"request_id": JOB, "argv": args, "cwd": "/tmp", "timeout_seconds": 520}
    require(len(relay.canonical(body)) <= 32768, "TAIL_BODY_LIMIT")
    return body, files


def native_job(body, status, request_bytes):
    binding = {"request_id": JOB, "request_sha256": sha(relay.canonical(body)), "state": "QUEUED"}
    client = relay.Client(relay.read_token(), relay.read_port())
    code, _ = client.http("GET", "/admin/v1/jobs/" + JOB)
    if code == 404:
        if status:
            return None
        check_live_request(request_bytes)
        accepted = client.submit(body)
        require(accepted == binding, "TAIL_ACCEPTANCE_BINDING")
        return client.observe(accepted, 590)
    require(code == 200, "TAIL_STATUS_UNAVAILABLE")
    return client.saved_job(binding) if status else client.observe(binding, 590)


def verify_native(native, request, files, info):
    if native["state"] != "SUCCEEDED" or native["exit_code"] != 0:
        # Project only the bounded worker stage and numeric failure. Other service output stays private.
        for line in native["stdout"].splitlines():
            if line.startswith("TAIL1081=") and len(line) < 512:
                item = json.loads(line[9:], object_pairs_hook=relay.unique_object)
                stage = item.get("stage") if isinstance(item, dict) else None
                if isinstance(stage, str) and re.fullmatch(r"[a-z][a-z0-9-]{0,31}", stage) and type(item.get("exit")) is int:
                    print("TAIL_WORKER_FAILURE=" + canonical({"stage": stage, "exit": item["exit"]}).decode())
        raise relay.Obstruction("TAIL_NATIVE_FAILED")
    require(not native["timed_out"] and not native["output_truncated"] and not native["stderr"].strip(),
            "TAIL_NATIVE_OUTPUT")
    lines = native["stdout"].splitlines()
    require(len(lines) == 1 and lines[0].startswith("TAIL1081=") and len(lines[0]) <= 210000, "TAIL_MARKER")
    obj = json.loads(lines[0][9:], object_pairs_hook=relay.unique_object)
    keys = {"schema", "uid", "hostname", "compiler", "source_sha256", "protocol_sha256",
            "binary_b64", "binary_sha256", "result"}
    require(isinstance(obj, dict) and set(obj) == keys and obj["schema"] == "score1081.tail.worker.v1" and
            obj["hostname"] == "primeroot1081" and type(obj["uid"]) is int and obj["uid"] == 65534 and
            obj["source_sha256"] == request["source_sha256"] and obj["protocol_sha256"] == request["protocol_sha256"],
            "TAIL_WORKER_BINDING")
    require(isinstance(obj["compiler"], str) and re.fullmatch(r"[ -~]{1,256}", obj["compiler"]) and
            isinstance(obj["binary_b64"], str) and len(obj["binary_b64"]) <= 174764, "TAIL_WORKER_FIELDS")
    binary = base64.b64decode(obj["binary_b64"], validate=True)
    require(64 <= len(binary) <= 131072 and binary.startswith(b"\x7fELF") and
            sha(binary) == obj["binary_sha256"], "TAIL_BINARY_DIGEST")
    result = obj["result"]
    require(len(canonical(result)) <= 32768, "TAIL_RESULT_LIMIT")
    verify = runpy.run_path(str(HERE / "verify.py"))["verify_result"]
    verify(result, json.loads(files["reference.json"]))
    receipt = dict(info, schema="score1081.tail.ci.v1", state="SUCCEEDED", request_id=JOB,
                   request_sha256=native["request_sha256"], server_revision=native["source_revision"],
                   source_revision=request["source_revision"], source_sha256=request["source_sha256"],
                   protocol_sha256=request["protocol_sha256"], reference_sha256=REFERENCE_SHA,
                   worker_sha256=sha(files["worker.py"]), verifier_sha256=sha(files["verify.py"]),
                   binary_sha256=sha(binary), result_sha256=sha(canonical(result)), host=v1.HOST,
                   compiler=obj["compiler"], compiler_image=IMAGE, uid=obj["uid"])
    return binary, result, receipt


def stage_bundle(files, binary, result, receipt):
    # Identical archive bytes on the independent publication job of the same CI run/attempt.
    members = dict(files)
    members.update({"score1081": binary, "result.json": canonical(result), "receipt.json": canonical(receipt)})
    members["SHA256SUMS"] = "".join(f"{sha(data)}  {name}\n" for name, data in sorted(members.items())).encode("ascii")
    blob = io.BytesIO()
    with zipfile.ZipFile(blob, "w") as archive:
        for name, data in sorted(members.items()):
            spec = zipfile.ZipInfo(name)
            spec.create_system = 3
            spec.external_attr = (0o100755 if name == "score1081" else 0o100644) << 16
            archive.writestr(spec, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)
    raw = blob.getvalue()
    require(len(raw) <= 222 * 1024, "TAIL_BUNDLE_LIMIT")
    directory = Path(os.environ["RUNNER_TEMP"]) / f"score1081-tail-{receipt['run_id']}-{receipt['attempt']}"
    directory.mkdir(mode=0o700, exist_ok=True)
    require(stat.S_ISDIR(directory.lstat().st_mode) and directory.stat().st_uid == os.getuid(),
            "TAIL_BUNDLE_DIRECTORY")
    path = directory / "score1081-tail.zip"
    with tempfile.NamedTemporaryFile(dir=directory, prefix="zip-", delete=True) as temporary:
        temporary.write(raw)
        temporary.flush()
        try:
            os.link(temporary.name, path)
        except FileExistsError:
            require(stat.S_ISREG(path.lstat().st_mode) and path.stat().st_size == len(raw) and
                    path.read_bytes() == raw, "TAIL_STAGING_CONFLICT")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as stream:
        for key, value in (("bundle", path), ("bundle_sha256", sha(raw)),
                           ("receipt_sha256", sha(members["receipt.json"])), ("ready", "true")):
            print(f"{key}={value}", file=stream)
    return sha(raw)


def main():
    info, event, mode = original.context()
    job = os.environ.get("GITHUB_JOB")
    require(not sys.argv[1:] and job in ("replay", "publish") and mode in ("", "status"), "TAIL_CI_CONTEXT")
    status = event == "workflow_dispatch" or job == "publish"
    request, raw = request_file()
    if not request["source_revision"] or (not status and not request["enabled"]):
        print("TAIL_REPLAY_STATE=DISABLED")
        return
    body, files = job_body(request, info["relay_commit"])
    native = native_job(body, status, raw)
    if native is None or native["state"] in {"QUEUED", "RUNNING"}:
        print("TAIL_REPLAY_STATE=" + (native["state"] if native else "NOT_FOUND"))
        require(job != "publish", "TAIL_PUBLICATION_INCOMPLETE")
        return
    binary, result, receipt = verify_native(native, request, files, info)
    bundle_hash = stage_bundle(files, binary, result, receipt)
    print("TAIL_REPLAY_RESULT=" + canonical(result).decode("ascii"))
    print("TAIL_REPLAY_RECEIPT=" + canonical(receipt).decode("ascii"))
    print("TAIL_REPLAY_BUNDLE_SHA256=" + bundle_hash)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        code = str(exc) if isinstance(exc, relay.Obstruction) else type(exc).__name__
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{1,80}", code):
            code = "TAIL_RELAY_FAILED"
        print("TAIL_REPLAY_ERROR=" + code, file=sys.stderr)
        raise SystemExit(1)

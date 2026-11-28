"""Run one blinded class-frequency study on the fixed public historical archive."""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import urllib.request

import verify

HERE = Path(__file__).resolve().parent
ADMIN = HERE.parent
sys.path.insert(0, str(ADMIN / "score1081"))
import score_relay
import primeroot_ci
import relay

REQUEST = "winner1081_request.json"
OPERATION = "RUN_WINNER_CLASS_1081"
JOB = "ROOT-ADMIN-DEPLOY-20261128-10"
SOURCES = ("main.c", "pr_rng.c", "pr_rng.h", "pr_sha.c", "pr_sha.h")
PIN_FIELDS = ("source_sha256", "protocol_sha256", "headers_sha256")
ROOT = "API/Docker_adapter/root_admin/"
require = relay.require
sha = score_relay.sha
canonical = score_relay.canonical


def read_request():
    descriptor = os.open(ADMIN / REQUEST, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(descriptor, "rb") as stream:
        require(stat.S_ISREG(os.fstat(stream.fileno()).st_mode), "REQUEST_NOT_REGULAR")
        raw = stream.read(4097)
    require(len(raw) <= 4096, "REQUEST_TOO_LARGE")
    data = json.loads(raw, object_pairs_hook=relay.unique_object)
    keys = {"schema", "operation", "request_id", "enabled", "source_revision", *PIN_FIELDS}
    require(isinstance(data, dict) and set(data) == keys and
            data["schema"] == "user-root-admin-request-v1" and data["operation"] == OPERATION and
            data["request_id"] == JOB and type(data["enabled"]) is bool, "INVALID_WINNER_REQUEST")
    if data["enabled"]:
        require(isinstance(data["source_revision"], str) and relay.HEX40.fullmatch(data["source_revision"]) and
                all(isinstance(data[k], str) and relay.HEX64.fullmatch(data[k]) for k in PIN_FIELDS),
                "INVALID_WINNER_PINS")
    return data, raw


def require_live_request(raw):
    url = "https://api.github.com/repos/randogelist/workflows-paradise/contents/" + ROOT + REQUEST + "?ref=main"
    headers = {"User-Agent": "Netcup-Winner1081", "Accept": "application/vnd.github.raw+json",
               "Authorization": "Bearer " + os.environ["WINNER_READ_TOKEN"]}
    opener = urllib.request.build_opener(relay.NoRedirect())
    with opener.open(urllib.request.Request(url, headers=headers), timeout=15) as response:
        require(response.read(4097) == raw, "ACTIVATION_SUPERSEDED")


def prepare_job(request, info):
    revision = request["source_revision"]
    ancestor = subprocess.run(["git", "-C", str(HERE), "merge-base", "--is-ancestor",
                               revision, info["relay_commit"]], stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, timeout=10)
    require(ancestor.returncode == 0, "SOURCE_NOT_ON_BRANCH")
    primeroot_ci.pinned(score_relay.V1_PIN, "primeroot_ci.py")
    primeroot_ci.pinned(info["relay_commit"], "relay.py")
    primeroot_ci.pinned(revision, "score1081/score_relay.py")

    def pinned(name):
        return primeroot_ci.pinned(revision, "winner1081/" + name)

    pinned("submit.py")
    pinned("verify.py")
    primeroot_ci.pinned(revision, "historical1081/historical_verify.py")
    worker = pinned("worker.py")
    files = {name: pinned(name).decode("ascii") for name in SOURCES}
    require(sha(canonical(files)) == request["source_sha256"], "SOURCE_DIGEST")
    protocol = pinned("protocol.md")
    raw_headers = primeroot_ci.pinned(revision, "historical1081/headers.tsv")
    require(sha(raw_headers) == "c8e50a6ac9d222610a01f2a28e8d1c8d4a15778183969d85bd82e7569e024e57", "PUBLIC_ARCHIVE_REQUIRED")
    require(sha(protocol) == request["protocol_sha256"] and
            sha(raw_headers) == request["headers_sha256"], "FIXTURE_DIGEST")
    headers = verify.verify_headers(raw_headers)
    require(len(headers) == 64, "WINNER_HEADER_COUNT")
    files.update({"protocol.md": protocol.decode("utf-8"), "headers.tsv": raw_headers.decode("ascii")})
    launch = primeroot_ci.DOCKER_LAUNCH
    require(launch.count("--cpus=1") == 1, "LAUNCHER_PIN")
    launch = launch.replace("--cpus=1", "--cpus=2")
    reader = ("import base64,sys,zlib;"
              "exec(compile(zlib.decompress(base64.b64decode(sys.argv.pop(1))),"
              "'worker.py','exec'))")
    args = ["/bin/bash", "-c", launch, "winner1081", primeroot_ci.COMPILER_IMAGE,
            primeroot_ci.CACHED_IMAGE, reader, primeroot_ci.encoded(worker), primeroot_ci.encoded(canonical(files))]
    body = {"request_id": JOB, "argv": args, "cwd": "/tmp", "timeout_seconds": 590}
    require(len(relay.canonical(body)) <= 32768, "ADMIN_REQUEST_SIZE")
    return body, headers


def verified_package(result, request, info, headers):
    if (result["state"] != "SUCCEEDED" or result["exit_code"] != 0 or
            result["timed_out"] or result["output_truncated"]):
        print("WINNER_DIAGNOSTIC=" + json.dumps(relay.failure_projection(result), sort_keys=True))
        raise relay.Obstruction("WINNER_JOB_INCOMPLETE")
    lines = result["stdout"].splitlines()
    images = [s.partition("=")[2] for s in lines if s.startswith("PRIMEROOT_IMAGE=")]
    markers = [s.partition("=")[2] for s in lines if s.startswith("WINNER1081=")]
    require(len(markers) == 1 and len(images) == 1 and
            images[0] in {primeroot_ci.CACHED_IMAGE, primeroot_ci.COMPILER_IMAGE}, "WORKER_MARKERS")
    record = json.loads(markers[0], object_pairs_hook=relay.unique_object)
    fields = {"schema", "uid", "hostname", "compiler", *PIN_FIELDS, "binary_sha256", "binary_b64", "output"}
    require(isinstance(record, dict) and set(record) == fields and record["schema"] == "winner1081.worker.v1"
            and type(record["uid"]) is int and record["uid"] == 65534 and record["hostname"] == "primeroot1081"
            and all(record[k] == request[k] for k in PIN_FIELDS), "WORKER_BINDING")
    require(isinstance(record["compiler"], str) and re.fullmatch(r"[a-zA-Z0-9 +,.:_()/~-]{1,256}", record["compiler"])
            and isinstance(record["binary_b64"], str) and len(record["binary_b64"]) <= 131072
            and isinstance(record["output"], str) and len(record["output"]) <= 73728, "WORKER_FIELDS")
    binary = base64.b64decode(record["binary_b64"], validate=True)
    require(64 <= len(binary) <= 98304 and binary.startswith(b"\x7fELF") and
            sha(binary) == record["binary_sha256"], "NATIVE_ELF_DIGEST")
    stats = verify.verify_output(record["output"], headers)
    require(isinstance(stats, dict) and len(canonical(stats)) <= 98304, "RESULT_SIZE")
    receipt = {**info, **{k: request[k] for k in PIN_FIELDS}, "schema": "winner1081.ci.v1",
               "source_revision": request["source_revision"], "request_id": JOB, "request_sha256": result["request_sha256"],
               "compiler_image": images[0], "host": primeroot_ci.HOST, "uid": record["uid"],
               "compiler": record["compiler"], "binary_sha256": sha(binary), "result": stats}
    return binary, (json.dumps(receipt, indent=2, sort_keys=True) + "\n").encode(), stats


def stage_files(binary, receipt, info):
    root = Path(os.environ["RUNNER_TEMP"])
    directory = root / ("winner1081-" + info["run_id"] + "-" + info["attempt"])
    directory.mkdir(mode=0o700, exist_ok=True)
    require(stat.S_ISDIR(directory.lstat().st_mode) and directory.stat().st_uid == os.getuid(), "STAGING_DIRECTORY")
    sums = (sha(binary) + "  winner1081\n" + sha(receipt) + "  receipt.json\n").encode("ascii")
    for name, data in (("winner1081", binary), ("receipt.json", receipt), ("SHA256SUMS", sums)):
        path = directory / name
        try:
            with path.open("xb") as handle:
                handle.write(data)
        except FileExistsError:
            require(stat.S_ISREG(path.lstat().st_mode) and path.stat().st_size == len(data) and
                    path.read_bytes() == data, "STAGING_CONFLICT")
        path.chmod(0o755 if name == "winner1081" else 0o600)


def run():
    info, event, _ = score_relay.context()
    packaging = sys.argv[1:] == ["--recover-for-publication"]
    job = os.environ.get("GITHUB_JOB")
    require(event == "push" and ((not sys.argv[1:] and job == "replay") or
            (packaging and job == "publish" and info["attempt"] == "1")), "INVALID_INVOCATION")
    request, raw = read_request()
    if not request["enabled"]:
        require(not packaging, "RECOVERY_NOT_ENABLED")
        return {"state": "DISABLED"}
    if not packaging:
        require_live_request(raw)
    body, headers = prepare_job(request, info)
    digest = sha(relay.canonical(body))
    client = relay.Client(relay.read_token(), relay.read_port())
    binding = {"request_id": JOB, "request_sha256": digest, "state": "QUEUED"}
    if packaging:
        result = client.saved_job(binding)
    else:
        code, _ = client.http("GET", "/admin/v1/jobs/" + JOB, authenticated=False)
        require(code == 401, "ADMIN_AUTHENTICATION_GATE_FAILED")
        accepted = client.submit(body)
        require(accepted == binding, "REQUEST_BINDING")
        result = client.observe(accepted, 660)
    binary, receipt, stats = verified_package(result, request, info, headers)
    hashes = {"binary_sha256": sha(binary), "receipt_sha256": sha(receipt)}
    if packaging:
        require(hashes["binary_sha256"] == os.environ["WINNER_BINARY_SHA256"] and
                hashes["receipt_sha256"] == os.environ["WINNER_RECEIPT_SHA256"], "PUBLICATION_BINDING")
    stage_files(binary, receipt, info)
    if not packaging and info["attempt"] == "1":
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as handle:
            print("winner_ready=true", file=handle)
            for key, value in hashes.items():
                print(key + "=" + value, file=handle)
    print("WINNER_RESULT=" + json.dumps(stats, sort_keys=True, separators=(",", ":")))
    return {**hashes, "state": "SUCCEEDED", "request_id": JOB, "request_sha256": digest,
            "source_revision": request["source_revision"], **{k: request[k] for k in PIN_FIELDS}}


if __name__ == "__main__":
    try:
        print("WINNER_RELAY=" + json.dumps(run(), sort_keys=True))
    except Exception as exc:
        code = str(exc) if isinstance(exc, relay.Obstruction) else ""
        print("WINNER_RELAY=" + json.dumps({"state": "OBSTRUCTED",
              "error": code if re.fullmatch("[A-Z][A-Z0-9_]{1,80}", code) else "WINNER_RELAY_FAILED"}))
        raise SystemExit(1)

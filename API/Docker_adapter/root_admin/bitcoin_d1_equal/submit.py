"""Authenticated Netcup relay for one fixed, equal-attempt difficulty-one pilot."""
import base64
import io
import json
import math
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

OP = "RUN_BITCOIN_D1_EQUAL_ATTEMPTS"
BASE_JOB = "BITCOIN-D1-EQUAL-20261129-01"
SCOPE = "bitcoin_d1_equal/"
ROOT_PIN = "9a1fbb670d18c590802085a52842a328878d61a4"
IMAGE = "docker.io/library/python@sha256:5f6832e5000620ac0f6262ae9f99c58315ed38f0c10d6898d6a69f3da72e2f02"
C_FILES = ("main.c", "d1_sha.c", "d1_sha.h")
NAMES = (*C_FILES, "protocol.md", "verify.py", "worker.py", "submit.py", "independentreview.md")
PINS = ("source_revision", "source_sha256", "protocol_sha256")
require = relay.require
canonical = original.canonical
sha = original.sha


def request_file():
    with os.fdopen(os.open(HERE / "request.json", os.O_RDONLY | os.O_NOFOLLOW), "rb") as stream:
        require(stat.S_ISREG(os.fstat(stream.fileno()).st_mode), "D1_REQUEST_NOT_REGULAR")
        raw = stream.read(4097)
    require(len(raw) <= 4096, "D1_REQUEST_LIMIT")
    obj = json.loads(raw, object_pairs_hook=relay.unique_object)
    require(isinstance(obj, dict) and
            set(obj) == {"schema", "operation", "request_id", "enabled", *PINS} and
            obj["schema"] == "user-root-admin-request-v1" and obj["operation"] == OP and
            obj["request_id"] == BASE_JOB and type(obj["enabled"]) is bool, "D1_REQUEST_SHAPE")
    if not obj["enabled"] and all(obj[k] is None for k in PINS):
        return obj, raw
    for key, pattern in zip(PINS, (relay.HEX40, relay.HEX64, relay.HEX64)):
        require(isinstance(obj[key], str) and pattern.fullmatch(obj[key]), "D1_REQUEST_PIN")
    return obj, raw


def check_live_request(raw):
    url = f"https://api.github.com/repos/{original.REPO}/contents/{original.SCOPE}{SCOPE}request.json?ref=main"
    headers = {"User-Agent": "Netcup-Bitcoin-D1-Relay", "Accept": "application/vnd.github.raw+json",
               "Authorization": "Bearer " + os.environ["SCORE_READ_TOKEN"]}
    opener = urllib.request.build_opener(relay.NoRedirect())
    with opener.open(urllib.request.Request(url, headers=headers), timeout=15) as response:
        require(response.read(4097) == raw, "D1_ACTIVATION_SUPERSEDED")


def source_files(request, head):
    revision = request["source_revision"]
    subprocess.run(["git", "-C", str(HERE), "merge-base", "--is-ancestor", revision, head],
                   check=True, timeout=10, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for name in ("primeroot_ci.py", "primeroot_verify.py", "relay.py", "score1081/score_relay.py",
                 "score1081/score_receipt.py"):
        v1.pinned(ROOT_PIN, name)
    files = {name: v1.pinned(revision, SCOPE + name) for name in NAMES}
    require(sha(canonical({key: files[key].decode("utf-8") for key in C_FILES})) == request["source_sha256"] and
            sha(files["protocol.md"]) == request["protocol_sha256"], "D1_SOURCE_BINDING")
    return files


def job_body(files, shard):
    require(type(shard) is int and 0 <= shard < 16, "D1_SHARD")
    manifest = {key: files[key].decode("utf-8") for key in (*C_FILES, "verify.py")}
    manifest["protocol_sha256"] = sha(files["protocol.md"])
    reader = ("import base64,sys,zlib;"
              "exec(compile(zlib.decompress(base64.b64decode(sys.argv.pop(1),validate=True)),"
              "'worker.py','exec'))")
    args = ["/usr/bin/docker", "--host", "unix:///var/run/docker.sock", "run", "--rm",
            "--pull=never", "--platform=linux/amd64", "--network=none", "--read-only",
            "--user=65534:65534", "--cap-drop=ALL", "--security-opt=no-new-privileges",
            "--memory=512m", "--cpus=2", "--pids-limit=64", "--hostname=bitcoin-d1-equal",
            "--workdir=/tmp", "--tmpfs=/tmp:rw,exec,nosuid,nodev,size=128m,mode=1777",
            "--entrypoint=/usr/local/bin/python3", IMAGE, "-I", "-c", reader,
            v1.encoded(files["worker.py"]), v1.encoded(canonical(manifest)), str(shard)]
    body = {"request_id": f"{BASE_JOB}-S{shard:02d}", "argv": args, "cwd": "/tmp", "timeout_seconds": 590}
    require(len(relay.canonical(body)) <= 32768, "D1_BODY_LIMIT")
    return body


def native_job(body, status, request_bytes):
    binding = {"request_id": body["request_id"], "request_sha256": sha(relay.canonical(body)), "state": "QUEUED"}
    client = relay.Client(relay.read_token(), relay.read_port())
    code, _ = client.http("GET", "/admin/v1/jobs/" + body["request_id"])
    if code == 404:
        if status:
            return None
        check_live_request(request_bytes)
        accepted = client.submit(body)
        require(accepted == binding, "D1_ACCEPTANCE_BINDING")
        return client.observe(accepted, 660)
    require(code == 200, "D1_NATIVE_STATUS")
    return client.saved_job(binding) if status else client.observe(binding, 660)


def verify_native(native, request, files, info, shard):
    require(isinstance(native, dict), "D1_NATIVE_MISSING")
    if native["state"] != "SUCCEEDED" or native["exit_code"] != 0:
        # Only fixed worker diagnostics from the isolated, secret-free container are projected.
        for line in native.get("stdout", "").splitlines():
            if line.startswith("D1_WORKER_FAILURE=") and len(line) <= 5000:
                item = json.loads(line.partition("=")[2], object_pairs_hook=relay.unique_object)
                if isinstance(item, dict) and re.fullmatch(r"[a-z-]{1,32}", str(item.get("stage", ""))):
                    print("D1_REMOTE_FAILURE=" + canonical(item).decode("ascii"))
        raise relay.Obstruction("D1_NATIVE_FAILED")
    require(not native["timed_out"] and not native["output_truncated"] and not native["stderr"].strip(),
            "D1_NATIVE_OUTPUT")
    lines = native["stdout"].splitlines()
    require(len(lines) == 1 and lines[0].startswith("D1_EQUAL=") and len(lines[0]) <= 240010, "D1_MARKER")
    obj = json.loads(lines[0][9:], object_pairs_hook=relay.unique_object)
    keys = {"schema", "uid", "hostname", "compiler", "shard", "source_sha256", "protocol_sha256",
            "verifier_sha256", "binary_sha256", "binary_b64", "check", "result", "verification",
            "compile_warnings", "worker_seconds", "environment"}
    require(isinstance(obj, dict) and set(obj) == keys and obj["schema"] == "bitcoin.d1.equal.worker.v1" and
            obj["hostname"] == "bitcoin-d1-equal" and type(obj["uid"]) is int and obj["uid"] == 65534 and
            type(obj["shard"]) is int and obj["shard"] == shard and
            obj["source_sha256"] == request["source_sha256"] and
            obj["protocol_sha256"] == request["protocol_sha256"] and
            obj["verifier_sha256"] == sha(files["verify.py"]), "D1_WORKER_BINDING")
    require(isinstance(obj["compiler"], str) and re.fullmatch(r"[ -~]{1,256}", obj["compiler"]) and
            isinstance(obj["binary_b64"], str) and len(obj["binary_b64"]) <= 174764 and
            isinstance(obj["compile_warnings"], str) and len(obj["compile_warnings"]) <= 16384,
            "D1_WORKER_FIELDS")
    binary = base64.b64decode(obj["binary_b64"], validate=True)
    require(64 <= len(binary) <= 131072 and binary.startswith(b"\x7fELF") and
            sha(binary) == obj["binary_sha256"], "D1_BINARY_DIGEST")
    require(obj["check"] == {"schema": "d1.equal.check.v1", "pass": True, "seed": 20261129,
                             "sha_selfcheck": True, "coinbase_header_check": True,
                             "validation_only": True, "primary_attempts": 0,
                             "coinbase_bytes": 100, "late_early_gate_active": False}, "D1_REMOTE_SELFCHECK")
    environment = obj["environment"]
    require(isinstance(environment, dict) and set(environment) ==
            {"architecture", "logical_cpu_count", "affinity_cpu_ids", "affinity_pinned", "cpu_model",
             "openssl_version", "benchmark_processes", "benchmark_threads", "docker_cpu_quota", "other_host_load"} and
            environment["architecture"] == "x86_64" and
            type(environment["logical_cpu_count"]) is int and 1 <= environment["logical_cpu_count"] <= 4096 and
            isinstance(environment["affinity_cpu_ids"], list) and
            1 <= len(environment["affinity_cpu_ids"]) <= 4096 and
            all(type(x) is int and 0 <= x < 4096 for x in environment["affinity_cpu_ids"]) and
            environment["affinity_cpu_ids"] == sorted(set(environment["affinity_cpu_ids"])) and
            environment["affinity_pinned"] is False and environment["benchmark_processes"] == 1 and
            environment["benchmark_threads"] == 1 and environment["docker_cpu_quota"] == 2 and
            environment["other_host_load"] == "uncontrolled" and
            all(isinstance(environment[k], str) and re.fullmatch(r"[ -~]{1,256}", environment[k])
                for k in ("cpu_model", "openssl_version")), "D1_ENVIRONMENT")
    require(type(obj["worker_seconds"]) in (int, float) and math.isfinite(obj["worker_seconds"]) and
            0 < obj["worker_seconds"] < 590, "D1_WORKER_TIME")
    result = obj["result"]
    require(len(canonical(result)) <= 65536, "D1_RESULT_LIMIT")
    verification = runpy.run_path(str(HERE / "verify.py"))["verify_shard"](result, shard)
    require(verification == obj["verification"], "D1_VERIFIER_BINDING")
    receipt = dict(info, schema="bitcoin.d1.equal.ci.v1", state="SUCCEEDED", shard=shard,
                   request_id=f"{BASE_JOB}-S{shard:02d}", request_sha256=native["request_sha256"],
                   server_revision=native["source_revision"], source_revision=request["source_revision"],
                   source_sha256=request["source_sha256"], protocol_sha256=request["protocol_sha256"],
                   worker_sha256=sha(files["worker.py"]), verifier_sha256=sha(files["verify.py"]),
                   binary_sha256=sha(binary), result_sha256=sha(canonical(result)), host=v1.HOST,
                   compiler=obj["compiler"], compiler_image=IMAGE, uid=obj["uid"],
                   check=obj["check"], verification=verification, worker_seconds=obj["worker_seconds"],
                   compile_warnings=obj["compile_warnings"], environment=environment)
    return binary, result, receipt


def stage_bundle(members, info, label):
    members = dict(members)
    members["SHA256SUMS"] = "".join(f"{sha(data)}  {name}\n" for name, data in sorted(members.items())).encode("ascii")
    blob = io.BytesIO()
    with zipfile.ZipFile(blob, "w") as archive:
        for name, data in sorted(members.items()):
            spec = zipfile.ZipInfo(name)
            spec.create_system = 3
            spec.external_attr = (0o100755 if name == "d1-benchmark" else 0o100644) << 16
            archive.writestr(spec, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)
    raw = blob.getvalue()
    require(len(raw) <= 2 * 1024 * 1024, "D1_BUNDLE_LIMIT")
    directory = Path(os.environ["RUNNER_TEMP"]) / f"bitcoin-d1-equal-{info['run_id']}-{info['attempt']}-{label}"
    directory.mkdir(mode=0o700, exist_ok=True)
    require(stat.S_ISDIR(directory.lstat().st_mode) and directory.stat().st_uid == os.getuid(), "D1_BUNDLE_DIRECTORY")
    path = directory / "Bitcoin-D1-Equal-Attempts.zip"
    with tempfile.NamedTemporaryFile(dir=directory, prefix="zip-", delete=True) as temporary:
        temporary.write(raw)
        temporary.flush()
        try:
            os.link(temporary.name, path)
        except FileExistsError:
            require(stat.S_ISREG(path.lstat().st_mode) and path.stat().st_size == len(raw) and
                    path.read_bytes() == raw, "D1_STAGING_CONFLICT")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as stream:
        print(f"bundle={path}", file=stream)
        print(f"bundle_sha256={sha(raw)}", file=stream)
        print("ready=true", file=stream)
    return sha(raw)


def main():
    info, event, mode = original.context()
    args = sys.argv[1:]
    job = os.environ.get("GITHUB_JOB")
    require(event == "push" and mode == "" and job in {"preflight", "benchmark", "aggregate"}, "D1_CI_CONTEXT")
    request, raw = request_file()
    if args == ["--enabled"]:
        require(job == "preflight", "D1_PREFLIGHT_CONTEXT")
        if request["enabled"]:
            check_live_request(raw)
            files = source_files(request, info["relay_commit"])
            for shard in range(16):
                job_body(files, shard)
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as stream:
            print("enabled=" + str(request["enabled"]).lower(), file=stream)
        print("D1_ACTIVATION=" + ("ENABLED" if request["enabled"] else "DISABLED"))
        return
    require(request["enabled"] and request["source_revision"], "D1_NOT_ENABLED")
    files = source_files(request, info["relay_commit"])
    if len(args) == 2 and args[0] == "--shard":
        require(job == "benchmark" and re.fullmatch(r"[0-9]{1,2}", args[1]), "D1_INVOCATION")
        shard = int(args[1])
        check_live_request(raw)
        native = native_job(job_body(files, shard), False, raw)
        require(native is not None and native["state"] not in {"QUEUED", "RUNNING"}, "D1_NATIVE_INCOMPLETE")
        binary, result, receipt = verify_native(native, request, files, info, shard)
        members = dict(files, **{"d1-benchmark": binary, "request.json": raw,
                                "result.json": canonical(result), "receipt.json": canonical(receipt)})
        digest = stage_bundle(members, info, f"shard-{shard:02d}")
        print("D1_SHARD_RESULT=" + canonical(result).decode("ascii"))
        print("D1_SHARD_RECEIPT=" + canonical(receipt).decode("ascii"))
        print("D1_SHARD_BUNDLE_SHA256=" + digest)
        return
    require(args == ["--aggregate"] and job == "aggregate", "D1_INVOCATION")
    members = dict(files, **{"request.json": raw})
    results, receipts, binaries = [], [], []
    for shard in range(16):
        native = native_job(job_body(files, shard), True, raw)
        require(native is not None and native["state"] not in {"QUEUED", "RUNNING"}, "D1_AGGREGATE_INCOMPLETE")
        binary, result, receipt = verify_native(native, request, files, info, shard)
        results.append(result)
        receipts.append(receipt)
        binaries.append(binary)
        members[f"shards/{shard:02d}.json"] = canonical(result)
        members[f"receipts/{shard:02d}.json"] = canonical(receipt)
    require(len({sha(b) for b in binaries}) == 1, "D1_BINARY_REPRODUCIBILITY")
    summary = runpy.run_path(str(HERE / "verify.py"))["aggregate_shards"](results)
    members["d1-benchmark"] = binaries[0]
    members["summary.json"] = canonical(summary)
    aggregate_receipt = dict(info, schema="bitcoin.d1.equal.aggregate.ci.v1", state="SUCCEEDED",
                             host=v1.HOST, source_revision=request["source_revision"],
                             source_sha256=request["source_sha256"], protocol_sha256=request["protocol_sha256"],
                             binary_sha256=sha(binaries[0]), summary_sha256=sha(canonical(summary)),
                             shard_receipt_sha256=[sha(canonical(r)) for r in receipts])
    members["aggregate-receipt.json"] = canonical(aggregate_receipt)
    digest = stage_bundle(members, info, "all")
    print("D1_AGGREGATE_RESULT=" + canonical(summary).decode("ascii"))
    print("D1_AGGREGATE_RECEIPT=" + canonical(aggregate_receipt).decode("ascii"))
    print("D1_AGGREGATE_BUNDLE_SHA256=" + digest)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        code = str(exc) if isinstance(exc, relay.Obstruction) else type(exc).__name__
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{1,80}", code):
            code = "D1_RELAY_FAILED"
        print("D1_RELAY_ERROR=" + code, file=sys.stderr)
        raise SystemExit(1) from None

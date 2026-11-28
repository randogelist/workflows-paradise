"""Single fixed Bitcoin diagnostic job for the authenticated Netcup relay."""
import base64
import hashlib
import json
import os
import re
import subprocess
import zlib
from pathlib import Path

from primeroot_verify import verify_output

HERE = Path(__file__).resolve().parent
PREFIX = "API/Docker_adapter/root_admin/"
NAMES = ("main.c", "pr_rng.c", "pr_rng.h", "pr_sha.c", "pr_sha.h", "pr_test.c", "pr_test.h")
SOURCE_SHA = "bf35f691215ea09690a14b9bc251b9ced0fee9bf53da8402877c624f5d094268"
JOB = "ROOT-ADMIN-DEPLOY-20261128-05"
HOST = "v2202607376101477840"
CACHED_IMAGE = "sha256:e26ea40a60ac33aa560df302b1d2c23f2eefdd275bca49354ee61244a0d4eb38"
COMPILER_IMAGE = "docker.io/library/python@sha256:bcf8d6564d8525b2f63a8fdcb03af7c26b569eb55b1355b1a0cea0398b51cf20"

# Probe tools before starting the experiment. The C program runs exactly once.
DOCKER_LAUNCH = r"""set -eu
docker=(/usr/bin/docker --host=unix:///var/run/docker.sock)
limits=(--rm --user=65534:65534 --network=none --read-only --cap-drop=ALL
        --security-opt=no-new-privileges --memory=256m --cpus=1 --pids-limit=32
        --hostname=primeroot1081 --workdir=/tmp --tmpfs=/tmp:rw,exec,nosuid,nodev,size=64m,mode=1777)
compiler_image=$1
interpreter=/usr/local/bin/python3
if "${docker[@]}" image inspect "$2" >/dev/null 2>&1 &&
   "${docker[@]}" run "${limits[@]}" --pull=never --entrypoint=/bin/sh "$2" -c 'test -x /usr/bin/cc && test -x /usr/bin/python3 && test -f /usr/include/math.h'; then
    compiler_image=$2
    interpreter=/usr/bin/python3
elif ! "${docker[@]}" image inspect "$compiler_image" >/dev/null 2>&1; then
    if ! "${docker[@]}" pull --quiet "$compiler_image" >/dev/null; then
        echo 'PRIMEROOT1081_ERROR={"schema":"primeroot1081.worker.v1","stage":"compiler-image","exit":1}'
        exit 1
    fi
fi
printf 'PRIMEROOT_IMAGE=%s\n' "$compiler_image"
exec "${docker[@]}" run "${limits[@]}" --pull=never --entrypoint="$interpreter" "$compiler_image" -I -c "$3" "$4" "$5"
"""


def ensure(condition, error):
    if not condition:
        raise ValueError(error)


def encoded(raw):
    return base64.b64encode(zlib.compress(raw, 9)).decode("ascii")


def pinned(revision, name):
    raw = subprocess.check_output(
        ["git", "-C", str(HERE), "show", revision + ":" + PREFIX + name],
        timeout=10, stderr=subprocess.DEVNULL)
    ensure(raw == (HERE / name).read_bytes(), "PINNED_SOURCE_MISMATCH")
    return raw


def build_body(request):
    revision = request["source_revision"]
    ensure(request["request_id"] == JOB and re.fullmatch("[0-9a-f]{40}", revision),
           "PRIMEROOT_JOB_PIN")
    files = {n: pinned(revision, "primeroot1081/" + n).decode("ascii") for n in NAMES}
    source = json.dumps(files, sort_keys=True, separators=(",", ":")).encode("ascii")
    ensure(hashlib.sha256(source).hexdigest() == SOURCE_SHA, "C_SOURCE_HASH")
    worker = pinned(revision, "primeroot_worker.py")
    # Only fixed, content-bound code enters an isolated, unprivileged container.
    reader = ("import base64,sys,zlib;"
              "exec(compile(zlib.decompress(base64.b64decode(sys.argv.pop(1))),"
              "'primeroot_worker.py','exec'))")
    argv = ["/bin/bash", "-c", DOCKER_LAUNCH, "primeroot1081", COMPILER_IMAGE,
            CACHED_IMAGE, reader, encoded(worker), encoded(source)]
    body = {"request_id": JOB, "argv": argv, "cwd": "/tmp", "timeout_seconds": 590}
    ensure(len(json.dumps(body).encode()) < 32768, "REQUEST_SIZE")
    return body


def finish(result, request, info):
    require_ok = (result["state"] == "SUCCEEDED" and result["exit_code"] == 0
                  and not result["timed_out"] and not result["output_truncated"])
    ensure(require_ok and request["request_id"] == JOB, "WORKER_DID_NOT_SUCCEED")
    matches = [line for line in result["stdout"].splitlines() if line.startswith("PRIMEROOT1081=")]
    ensure(len(matches) == 1, "EXPECTED_ONE_RECEIPT")
    images = [line.split("=", 1)[1] for line in result["stdout"].splitlines()
              if line.startswith("PRIMEROOT_IMAGE=")]
    ensure(len(images) == 1 and images[0] in (CACHED_IMAGE, COMPILER_IMAGE), "COMPILER_IMAGE_BINDING")
    record = json.loads(matches[0].split("=", 1)[1])
    ensure(set(record) == {"schema", "uid", "hostname", "source_sha256", "binary_sha256",
                           "binary_b64", "output", "compiler"}, "WORKER_SHAPE")
    ensure(record["schema"] == "primeroot1081.worker.v1" and
           record["hostname"] == "primeroot1081" and
           type(record["uid"]) is int and record["uid"] == 65534 and
           record["source_sha256"] == SOURCE_SHA, "WORKER_BINDING")
    image = base64.b64decode(record["binary_b64"], validate=True)
    binary_hash = hashlib.sha256(image).hexdigest()
    ensure(64 <= len(image) <= 131072 and image.startswith(b"\x7fELF") and
           binary_hash == record["binary_sha256"], "ELF_DIGEST")
    ensure(re.fullmatch(r"[a-zA-Z0-9 +,.:_()/~-]{1,256}", record["compiler"]), "COMPILER")
    evidence = verify_output(record["output"])
    run_id, attempt = info["github_run_id"], info["github_run_attempt"]
    ensure(str(run_id).isdecimal() and str(attempt).isdecimal(), "RUN_ID")
    receipt = {"schema": "primeroot1081.ci.v1", "host": HOST, "uid": record["uid"],
               "compiler": record["compiler"], "compiler_image": images[0], "source_sha256": SOURCE_SHA,
               "source_revision": request["source_revision"], "binary_sha256": binary_hash,
               "request_id": JOB, "request_sha256": result["request_sha256"],
               "admin_source_revision": result["source_revision"],
               "relay_commit": info["relay_commit"], "run_id": run_id, "attempt": attempt,
               "result": evidence}
    raw = (json.dumps(receipt, indent=2, sort_keys=True) + "\n").encode()
    target = Path(os.environ["RUNNER_TEMP"]) / ("primeroot1081-" + run_id + "-" + attempt)
    target.mkdir(mode=0o700)
    (target / "primeroot1081").write_bytes(image)
    (target / "receipt.json").write_bytes(raw)
    (target / "primeroot1081").chmod(0o755)
    receipt_hash = hashlib.sha256(raw).hexdigest()
    (target / "SHA256SUMS").write_text(
        binary_hash + "  primeroot1081\n" + receipt_hash + "  receipt.json\n", encoding="ascii")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
        f.write("primeroot_ready=true\n")
    print("PRIMEROOT_RESULT=" + json.dumps(evidence, sort_keys=True, separators=(",", ":")))
    return {"binary_sha256": binary_hash, "receipt_sha256": receipt_hash}

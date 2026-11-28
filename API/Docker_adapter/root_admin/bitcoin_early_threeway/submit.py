"""Submit the fixed 2009 mainnet audit to the Netcup native queue."""
import base64
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import socket
import sys
import zlib

HERE = Path(__file__).resolve().parent
HOST = "v2202607376101477840"
IMAGE = "docker.io/library/python@sha256:5f6832e5000620ac0f6262ae9f99c58315ed38f0c10d6898d6a69f3da72e2f02"
GENESIS = "000000000019d6689c085ae165831e934ff763ae46a2a6c172b3f1b60a8ce26f"
PROTOCOL = "netcup-early-threeway-v1"
CHECK = "PASS: genesis PoW, digest order and three-way equivalence."
COMPILE = ["cc", "-std=c11", "-O3", "-Wall", "-Wextra", "-Wpedantic", "audit.c", "-o", "audit", "-lcrypto"]
FIRST, LAST, SHARD_SIZE = 1, 2015, 128


def sha(data):
    return hashlib.sha256(data).hexdigest()


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("ascii")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read_inputs():
    pins = json.loads((HERE / "pins.json").read_bytes())
    source = (HERE / "audit.c").read_bytes()
    data = (HERE / "headers.bin").read_bytes()
    require(pins["first_height"] == FIRST and pins["last_height"] == LAST, "wrong height endpoints")
    require(pins["first_prev"] == GENESIS, "wrong genesis anchor")
    require(sha(source) == pins["source_sha256"] and sha(data) == pins["dataset_sha256"], "input pin mismatch")
    require(len(data) == (LAST - FIRST + 1) * 80 and 0 < len(source) < 120000, "input size mismatch")
    previous = GENESIS
    ids = []
    for pos in range(0, len(data), 80):
        header = data[pos:pos + 80]
        digest = hashlib.sha256(hashlib.sha256(header).digest()).digest()[::-1]
        require(header[4:36][::-1].hex() == previous, "broken header chain")
        require(int.from_bytes(header[72:76], "little") == 0x1d00ffff, "difficulty mismatch")
        require(int.from_bytes(digest, "big") <= (0xffff << 208), "invalid published proof")
        previous = digest.hex()
        ids.append(previous)
    require(previous == pins["last_hash"], "tip hash mismatch")
    return source, data, ids


# The runner forwards this worker as data. Only the isolated native worker builds and runs audit.c.
WORKER = r"""
import base64
import hashlib
import json
import os
import pathlib
import platform
import resource
import socket
import subprocess
import sys
import tempfile
import zlib

def need(condition, message):
    if not condition:
        raise SystemExit(message)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def run(command, limit):
    task = subprocess.run(command, capture_output=True, timeout=limit)
    need(task.returncode == 0, "EARLY_NATIVE_COMMAND_FAILED")
    return task.stdout

need(socket.gethostname().split(".")[0] == "v2202607376101477840", "EARLY_NATIVE_HOST")
need(platform.system() == "Linux" and platform.machine() == "x86_64", "EARLY_NATIVE_PLATFORM")
need(os.geteuid() == 65534 and os.getegid() == 65534 and set(os.getgroups()) <= {65534}, "EARLY_NATIVE_ID")
resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
os.umask(0o077)
source = zlib.decompress(base64.b64decode(sys.argv[1], validate=True))
data = zlib.decompress(base64.b64decode(sys.argv[3], validate=True))
first = int(sys.argv[5])
need(sha(source) == sys.argv[2] and 0 < len(source) < 120000, "EARLY_NATIVE_SOURCE")
need(sha(data) == sys.argv[4] and len(data) % 80 == 0 and 0 < len(data) <= 128*80, "EARLY_NATIVE_DATA")
need(1 <= first <= first + len(data)//80 - 1 <= 2015, "EARLY_NATIVE_RANGE")
with tempfile.TemporaryDirectory(dir="/tmp") as directory:
    os.chdir(directory)
    pathlib.Path("audit.c").write_bytes(source)
    pathlib.Path("headers.bin").write_bytes(data)
    build = ["cc", "-std=c11", "-O3", "-Wall", "-Wextra", "-Wpedantic", "audit.c", "-o", "audit", "-lcrypto"]
    compiler = run(["cc", "--version"], 5).decode("ascii").splitlines()[0]
    run(build, 35)
    binary = pathlib.Path("audit").read_bytes()
    need(binary.startswith(b"\x7fELF"), "EARLY_NATIVE_ELF")
    check = run(["./audit", "check"], 10)
    report = run(["./audit", "headers.bin", str(first)], 25)
    need(0 < len(check) <= 512 and 0 < len(report) <= 8192, "EARLY_NATIVE_OUTPUT")
    print(json.dumps(dict(
        host=socket.gethostname().split(".")[0], uid=os.geteuid(), compiler=compiler,
        compile_argv=build, source_sha256=sha(source), dataset_sha256=sha(data),
        binary_sha256=sha(binary), self_check=check.decode("ascii"), self_check_sha256=sha(check),
        report_sha256=sha(report), report_b64=base64.b64encode(report).decode("ascii")
    ), separators=(",", ":")))
"""


def pack(value):
    return base64.b64encode(zlib.compress(value, 9)).decode("ascii")


def body_for(source, data, first):
    argv = [
        "/usr/bin/docker", "--host", "unix:///var/run/docker.sock", "run", "--rm", "--pull=never",
        "--platform=linux/amd64", "--network=none", "--uts=host", "--user=65534:65534",
        "--security-opt=no-new-privileges", "--cap-drop=ALL", "--read-only",
        "--cpus=1", "--memory=256m", "--pids-limit=48",
        "--tmpfs=/tmp:rw,exec,nosuid,nodev,mode=1777,size=64m", "--workdir=/tmp",
        "--entrypoint=/usr/bin/env", IMAGE, "-i", "PATH=/usr/local/bin:/usr/bin:/bin",
        "LANG=C", "TZ=UTC", "HOME=/tmp", "/usr/local/bin/python3", "-I", "-c", WORKER,
        pack(source), sha(source), pack(data), sha(data), str(first),
    ]
    body = {"argv": argv, "cwd": "/tmp", "timeout_seconds": 90}
    body["request_id"] = f"NETCUP-EARLY-THREEWAY-{first:04d}-{sha(canonical(body))[:16]}"
    require(len(canonical(body)) <= 32768, "native request too large")
    return body


def verify_shard(result, data, ids, first, source_sha):
    require(result["state"] == "SUCCEEDED" and result["exit_code"] == 0, "native job failed")
    require(not result["timed_out"] and not result["output_truncated"] and not result["stderr"].strip(),
            "invalid native completion")
    out = json.loads(result["stdout"])
    require(out["host"] == HOST and out["uid"] == 65534 and out["source_sha256"] == source_sha, "native identity mismatch")
    require(out["dataset_sha256"] == sha(data) and out["compile_argv"] == COMPILE, "native input/build mismatch")
    require(re.fullmatch(r"[a-f0-9]{64}", out["binary_sha256"]) and
            re.fullmatch(r"[ -~]{1,256}", out["compiler"]), "invalid compiler receipt")
    check = (CHECK + "\n").encode("ascii")
    require(out["self_check"].encode("ascii") == check and out["self_check_sha256"] == sha(check), "self-check mismatch")
    raw = base64.b64decode(out.pop("report_b64"), validate=True)
    require(0 < len(raw) <= 8192 and sha(raw) == out["report_sha256"], "native report digest mismatch")
    report = json.loads(raw)
    count = len(data) // 80
    last = first + count - 1
    require((report["first_height"], report["last_height"], report["accepted_proofs"]) ==
            (first, last, count), "shard range mismatch")
    require(report["first_prev"] == (GENESIS if first == FIRST else ids[first - FIRST - 1]) and
            report["last_hash"] == ids[last - FIRST] and report["dataset_sha256"] == sha(data), "shard chain mismatch")
    ranks, votes = report["ranks"], report["votes"]
    require(len(ranks) == len(votes) == count and set(ranks) <= set("1234") and set(votes) <= set("0123"),
            "invalid rank or vote array")
    ties = report["ties"]
    require(type(ties) is int and 0 <= ties <= count, "invalid tie count")
    expected = ranks.translate(str.maketrans("1234", "3100"))
    require(sum(actual != predicted for actual, predicted in zip(votes, expected)) <= ties, "rank/vote mismatch")
    return out, report


def main():
    request = json.loads((HERE / "request.json").read_bytes())
    require(set(request) == {"enabled", "protocol"} and type(request["enabled"]) is bool and
            request["protocol"] == PROTOCOL, "invalid fixed request")
    if not request["enabled"]:
        print("EARLY_THREEWAY_STATE=DISABLED")
        return
    require(socket.gethostname().split(".")[0] == HOST and pwd.getpwuid(os.geteuid()).pw_name == "spinal-runner" and
            os.geteuid() != 0 and os.environ["GITHUB_EVENT_NAME"] == "push" and os.environ["GITHUB_REF"] == "refs/heads/main"
            and os.environ["GITHUB_REPOSITORY"] == "randogelist/workflows-paradise", "unexpected runner")
    commit = os.environ["GITHUB_SHA"]
    require(re.fullmatch(r"[a-f0-9]{40}", commit), "invalid source commit")
    sys.path.insert(0, str(HERE.parent))
    import relay

    source, data, ids = read_inputs()
    client = relay.Client(relay.read_token(), relay.read_port())
    shards, receipts = [], []
    for index in range(0, len(ids), SHARD_SIZE):
        first = FIRST + index
        shard = data[80 * index:80 * (index + SHARD_SIZE)]
        body = body_for(source, shard, first)
        accepted = client.submit(body)
        outcome = client.observe(accepted, 110)
        native, report = verify_shard(outcome, shard, ids, first, sha(source))
        native.update(request_id=accepted["request_id"], request_sha256=accepted["request_sha256"],
                      first_height=first, last_height=report["last_height"], native_service_revision=outcome["source_revision"])
        receipts.append(native)
        shards.append(report)
    require(len(shards) == 16 and sum(row["accepted_proofs"] for row in shards) == LAST - FIRST + 1, "incomplete cohort")
    require(len({row["binary_sha256"] for row in receipts}) == 1, "native builds differ across shards")
    combined = {"protocol": PROTOCOL, "first_height": FIRST, "last_height": LAST, "dataset_sha256": sha(data),
                "source_sha256": sha(source), "shards": shards}
    raw = canonical(combined)
    receipt = {"protocol": PROTOCOL, "host": HOST, "image": IMAGE, "source_commit": commit,
               "ci_run_id": os.environ["GITHUB_RUN_ID"], "ci_run_attempt": os.environ["GITHUB_RUN_ATTEMPT"],
               "dataset_sha256": sha(data), "source_sha256": sha(source), "report_sha256": sha(raw),
               "shards": receipts}
    print("EARLY_THREEWAY_RECEIPT=" + canonical(receipt).decode("ascii"))
    print("EARLY_THREEWAY_REPORT_B64=" + pack(raw))


if __name__ == "__main__":
    main()

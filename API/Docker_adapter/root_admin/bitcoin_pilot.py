"""Single fixed Netcup native C experiment for the authenticated root-admin relay."""
import base64
import hashlib
import json
import math
import os
from pathlib import Path
import re
import tempfile


OPERATION = "RUN_BITCOIN_PRIME_ROOT_PILOT"
HOST = "v2202607376101477840"
BUNDLE_SHA = "e26df192c55272c86c2db6027a483d72cc18e180a790e4de8760c62d9f7d0567"
SOURCE_SHA = "7a3406fff868e929c69acae59886ed2ca32c7bc748a6b6878e378c280dbcc32c"
FILES = {
    "BitcoinPrimeRootPilot.c", "BitcoinPrimeRootPilot", "compiler.txt", "build.log",
    "self-check.txt", "parity-native.json", "parity-reference.json", "report.json",
    "receipt.txt", "SHA256SUMS",
}
GROUPS = (
    "primary_on_gate_root_vs_uniform_fresh", "on_gate_root_vs_uniform_two_bit",
    "off_gate_root_vs_uniform_fresh", "whole_rule_vs_uniform_from_scratch",
)
C_CHECK = "PASS: SHA256d, CPython sampling, root partition, exact gate, tie and threshold checks."
# Executed in the Netcup native service after privilege drop and environment reset.
NATIVE = r'''
import base64, hashlib, io, json, os, pathlib, resource, socket, subprocess, sys, tarfile, tempfile
from pathlib import Path
def need(ok, code):
    if not ok:
        raise SystemExit(code)
digest = lambda data: hashlib.sha256(data).hexdigest()
bundle = base64.b64decode(sys.argv[1], validate=True)
need(digest(bundle) == "e26df192c55272c86c2db6027a483d72cc18e180a790e4de8760c62d9f7d0567", "PILOT_BUNDLE_HASH")
need(os.getuid() == os.geteuid() == 65534 and os.getgid() == 65534 and set(os.getgroups()) <= {65534}, "PILOT_ID")
hostname = socket.gethostname().split(".")[0]
need(hostname == "v2202607376101477840", "PILOT_HOST")
os.umask(0o077)
resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
resource.setrlimit(resource.RLIMIT_FSIZE, (32*1024*1024, 32*1024*1024))
files = ["BitcoinPrimeRootPilot.c", "BitcoinPrimeRootPilot", "compiler.txt", "build.log",
         "self-check.txt", "parity-native.json", "parity-reference.json", "report.json",
         "receipt.txt", "SHA256SUMS"]
inputs = {"BitcoinPrimeRootPilot.c", "BitcoinPrimeRootPilot.py", "run-netcup.sh", "source.sha256"}
with tempfile.TemporaryDirectory(prefix="prime-root-", dir="/tmp") as work:
    work = Path(work)
    os.environ["HOME"] = str(work)
    os.environ["TMPDIR"] = str(work)
    src = work / "input"
    src.mkdir()
    with tarfile.open(fileobj=io.BytesIO(bundle), mode="r:gz") as archive:
        for name in inputs:
            member = archive.getmember("netcup-prime-root/" + name)
            need(member.isfile() and member.size <= 65536, "PILOT_INPUT_MEMBER")
            (src / name).write_bytes(archive.extractfile(member).read())
    proc = subprocess.run(["/bin/bash", str(src / "run-netcup.sh")], cwd=work,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=180)
    if proc.returncode:
        errors = proc.stderr
        for log in work.glob("prime-root-result.*/build.log"):
            if log.is_file():
                errors += log.read_bytes()[:4096]
        # Emit fixed diagnostic categories only. No raw compiler or server trace.
        category = "subprocess"
        for needle, tag in [(b"openssl/sha.h", "missing_openssl_header"),
                            (b"cannot find -lcrypto", "missing_crypto_link"),
                            (b"cc: command not found", "missing_compiler"),
                            (b"AssertionError", "sentinel_or_report_check")]:
            if needle in errors:
                category = tag
                break
        raise SystemExit("PILOT_NATIVE_FAILURE_" + category)
    outputs = list(work.glob("prime-root-result.*"))
    need(len(outputs) == 1 and outputs[0].is_dir(), "PILOT_RESULT_DIRECTORY")
    data = {}
    total = 0
    for name in files:
        path = outputs[0] / name
        need(path.is_file() and not path.is_symlink() and path.stat().st_size <= 100000,
             "PILOT_RESULT_FILE")
        content = path.read_bytes()
        total += len(content)
        data[name] = base64.b64encode(content).decode("ascii")
    need(total <= 145000, "PILOT_RESULT_LIMIT")
    print(json.dumps({"schema": "bitcoin-prime-root-native-v1", "host":hostname,
                      "uid": os.getuid(), "gid": os.getgid(), "source_revision": sys.argv[2],
                      "package_sha256": digest(bundle), "files": data}, separators=(",",":")))
'''


HOST_NATIVE = r'''
import json, os, re, socket, subprocess, sys
def fail(code):
    raise SystemExit("PILOT_RUNTIME_" + code)
host = socket.gethostname().split(".")[0]
if host != "v2202607376101477840" or os.geteuid() != 0:
    fail("HOST")
docker = ["/usr/bin/docker", "--host", "unix:///var/run/docker.sock"]
if not os.path.isfile(docker[0]):
    fail("DOCKER_UNAVAILABLE")
official_digest = "sha256:5f6832e5000620ac0f6262ae9f99c58315ed38f0c10d6898d6a69f3da72e2f02"
official = "docker.io/library/python@" + official_digest
choices = [
    ("sha256:e26ea40a60ac33aa560df302b1d2c23f2eefdd275bca49354ee61244a0d4eb38", None),
    ("sha256:3fc233b25c67dfe398deec1a216578207735a5c4dbb0b218a53cfe4beb6b0159", None),
    (official, "sha256:a1c404451f1f5d5a2068abcef4e09ee9778792df37830f8ef45a7f1e8dae86b1"),
]
def inspect(ref):
    args = ["image","inspect","--format","{{.Id}} {{.Os}} {{.Architecture}} {{json .RepoDigests}}",ref]
    proc = subprocess.run(docker+args,capture_output=True,timeout=6)
    if proc.returncode:
        return None
    value = proc.stdout.decode("ascii").strip().split(" ",3)
    if len(value) != 4 or value[1:3] != ["linux","amd64"]:
        return None
    try:
        repo_digests = json.loads(value[3]) or []
    except ValueError:
        return None
    if ref == official and not any(x in repo_digests for x in
            ("python@"+official_digest,"library/python@"+official_digest,official)):
        return None
    return value[0]
options = ["run","--rm","--pull=never","--platform=linux/amd64","--network=none","--uts=host",
           "--user=65534:65534","--security-opt=no-new-privileges","--cap-drop=ALL","--read-only",
           "--tmpfs=/tmp:rw,exec,nosuid,nodev,mode=1777,size=256m","--pids-limit=64","--memory=512m",
           "--workdir=/tmp","--entrypoint=/usr/bin/env"]
env = ["-i","PATH=/usr/local/bin:/usr/bin:/bin","LANG=C","TZ=UTC","HOME=/tmp","TMPDIR=/tmp"]
smoke = """import pathlib, shutil, subprocess, tempfile, sys
if not all(shutil.which(x) for x in ('cc','bash','sha256sum','hostname','uname','cp','mktemp','dirname','date','mv','cat')):
    sys.exit(2)
with tempfile.TemporaryDirectory(dir='/tmp') as root:
    out = str(pathlib.Path(root)/'check')
    check = subprocess.run(['cc','-x','c','-','-o',out,'-lcrypto','-lm'],
        input=b'#include <openssl/sha.h>\\nint main(void){unsigned char d[32];return SHA256(d,0,d)==0;}\\n',
        capture_output=True)
    if check.returncode or subprocess.run([out],capture_output=True).returncode:
        sys.exit(2)
"""
def container_args(image):
    return docker + options + [image] + env + ["python3","-I","-c"]
pulled = False
for ref,config in choices:
    expected = config or ref
    image = inspect(ref)
    if ref == official and image != expected:
        try:
            proc = subprocess.run(docker+["pull","--platform=linux/amd64",ref],timeout=300,
                                  stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            fail("PULL_TIMEOUT")
        if proc.returncode:
            fail("PULL_FAILED")
        pulled = True
        image = inspect(ref)
        if image != expected:
            fail("IMAGE_BINDING")
    if image != expected:
        continue
    try:
        proc = subprocess.run(container_args(image)+[smoke],timeout=12,
                              stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        continue
    if proc.returncode == 0:
        break
else:
    fail("MISSING_TOOLS")
try:
    proc = subprocess.run(container_args(image) + sys.argv[1:], timeout=200, capture_output=True)
except subprocess.TimeoutExpired:
    fail("CONTAINER_TIMEOUT")
if proc.returncode:
    for line in proc.stderr.splitlines():
        if re.fullmatch(rb"PILOT_NATIVE_FAILURE_(missing_openssl_header|missing_crypto_link|missing_compiler|sentinel_or_report_check|subprocess)|PILOT_(BUNDLE_HASH|HOST|ID|INPUT_MEMBER|RESULT_DIRECTORY|RESULT_FILE|RESULT_LIMIT)",line):
            raise SystemExit(line.decode("ascii"))
    fail("CONTAINER_FAILED")
try:
    if len(proc.stdout) > 210000:
        fail("RECEIPT")
    envelope = json.loads(proc.stdout)
    if envelope["host"] != host:
        fail("RECEIPT")
except (KeyError, ValueError, TypeError):
    fail("RECEIPT")
envelope["image_id"] = image
envelope["image_ref"] = ref
envelope["image_pulled"] = pulled
envelope["native_host"] = host
print(json.dumps(envelope,separators=(",",":")))
'''


IMAGE_PINS = {
    "sha256:e26ea40a60ac33aa560df302b1d2c23f2eefdd275bca49354ee61244a0d4eb38":
    "sha256:e26ea40a60ac33aa560df302b1d2c23f2eefdd275bca49354ee61244a0d4eb38",
    "sha256:3fc233b25c67dfe398deec1a216578207735a5c4dbb0b218a53cfe4beb6b0159":
    "sha256:3fc233b25c67dfe398deec1a216578207735a5c4dbb0b218a53cfe4beb6b0159",
    "docker.io/library/python@sha256:5f6832e5000620ac0f6262ae9f99c58315ed38f0c10d6898d6a69f3da72e2f02":
    "sha256:a1c404451f1f5d5a2068abcef4e09ee9778792df37830f8ef45a7f1e8dae86b1",
}


def require(ok, code):
    if not ok:
        raise ValueError(code)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def body(request):
    require(request.get("operation") == OPERATION, "PILOT_OPERATION")
    revision = request.get("source_revision", "")
    require(isinstance(revision, str) and re.fullmatch("[0-9a-f]{40}", revision), "PILOT_REVISION")
    payload = "".join(Path(__file__).with_name("bitcoin_pilot_bundle.b64").read_text("ascii").splitlines())
    require(len(payload) < 20000 and sha(base64.b64decode(payload, validate=True)) == BUNDLE_SHA,
            "PILOT_PACKAGE_HASH")
    argv = ["/usr/bin/env", "-i", "PATH=/usr/bin:/bin", "LANG=C", "TZ=UTC",
            "/usr/bin/python3", "-I", "-c", HOST_NATIVE, NATIVE, payload, revision]
    return {"request_id": request["request_id"], "argv": argv, "cwd": "/tmp", "timeout_seconds": 590}


def verify_report(report, cases, seed):
    require(report.get("protocol") == "prime-root-pilot-v1" and report.get("templates") == cases and
            report.get("seed") == seed and report.get("root_class") == [65, 130] and
            report.get("target_hex") == "00" + "ff"*31, "PILOT_EXPERIMENT_ID")
    inputs = [report["gates"], report["nine_misses"], report["rule_logical_queries"],
              report["uniform_from_scratch_logical_queries"], report["physical_hashes_for_all_comparisons"]]
    require(all(type(x) is int for x in inputs), "PILOT_BUDGET_TYPE")
    gates, misses, rule_queries, baseline, physical = inputs
    require(0 <= gates <= misses <= cases and cases <= min(rule_queries, baseline) and
            max(rule_queries, baseline) <= 10*cases and max(rule_queries, baseline) <= physical <= 22*cases,
            "PILOT_QUERY_BUDGET")
    groups = report["matched_comparisons"]
    require(set(groups) == set(GROUPS), "PILOT_ARM_SET")
    for (label, denominator) in zip(GROUPS, (gates, gates, misses - gates, cases)):
        arm = groups[label]
        a, b, both, neither = (arm[k] for k in ("rule_only","control_only","both","neither"))
        require(all(type(x) is int and x >= 0 for x in (a,b,both,neither)) and
                type(arm["n"]) is int and arm["n"] == a+b+both+neither == denominator,
                "PILOT_PAIRED_COUNTS")
        expected = {
            "rule_hit_rate": (a+both)/denominator if denominator else None,
            "control_hit_rate": (b+both)/denominator if denominator else None,
            "absolute_lift": (a-b)/denominator if denominator else None,
            "relative_lift": (a-b)/(b+both) if b+both else None,
            "one_sided_p_upper_bound": (math.exp(-max(0,a-b)**2/(2*(a+b)))
                                         if a+b else 1) if denominator else None,
        }
        for key, wanted in expected.items():
            value = arm[key]
            require((value is None) if wanted is None else
                    type(value) in (int,float) and math.isclose(value,wanted,rel_tol=2e-14,abs_tol=1e-15),
                    "PILOT_PAIRED_METRIC")


def verify_parity(a, b):
    if isinstance(b, dict):
        require(type(a) is dict and a.keys() == b.keys(), "PILOT_PARITY_KEYS")
        for name in b:
            verify_parity(a[name], b[name])
    elif type(b) is float:
        require(type(a) in (int,float) and math.isclose(a,b,rel_tol=2e-14,abs_tol=1e-15),
                "PILOT_PARITY_RATE")
    else:
        require(a == b, "PILOT_PARITY_VALUE")


def accept(result, request):
    require(result["state"] == "SUCCEEDED" and result["exit_code"] == 0 and
            result["timed_out"] is False and result["output_truncated"] is False and
            not result["stderr"].strip(), "PILOT_NATIVE_JOB_FAILED")
    output = result["stdout"]
    require(isinstance(output,str) and len(output) <= 210000, "PILOT_ENVELOPE_SIZE")
    envelope = json.loads(output)
    require(envelope["schema"] == "bitcoin-prime-root-native-v1" and envelope["host"] == HOST and
            envelope["uid"] == envelope["gid"] == 65534 and envelope["source_revision"] == request["source_revision"]
            and envelope["package_sha256"] == BUNDLE_SHA and set(envelope["files"]) == FILES,
            "PILOT_NATIVE_BINDING")
    require(envelope.get("native_host") == HOST and envelope.get("image_ref") in IMAGE_PINS
            and IMAGE_PINS[envelope["image_ref"]] == envelope["image_id"]
            and type(envelope.get("image_pulled")) is bool
            and (not envelope["image_pulled"] or envelope["image_ref"].startswith("docker.io/")),
            "PILOT_RUNTIME_BINDING")
    files = {name:base64.b64decode(data,validate=True) for name,data in envelope["files"].items()}
    require(sum(map(len,files.values())) <= 145000 and
            sha(files["BitcoinPrimeRootPilot.c"]) == SOURCE_SHA, "PILOT_NATIVE_FILES")
    require(files["BitcoinPrimeRootPilot"].startswith(b"\x7fELF") and
            files["self-check.txt"].decode("ascii").strip() == C_CHECK and
            len(files["compiler.txt"]) > 0, "PILOT_NATIVE_SELF_CHECK")
    checks = {}
    for line in files["SHA256SUMS"].decode("ascii").splitlines():
        match = re.fullmatch(r"([0-9a-f]{64})  ([A-Za-z0-9_.-]+)",line)
        require(match and match[2] not in checks, "PILOT_NATIVE_CHECKSUM_FORMAT")
        checks[match[2]] = match[1]
    require(checks == {n:sha(raw) for n,raw in files.items() if n != "SHA256SUMS"}, "PILOT_NATIVE_CHECKSUM")
    receipt = files["receipt.txt"].decode("ascii").splitlines()
    require("host=" + HOST in receipt and
            "build=cc -std=c11 -O3 -Wall -Wextra -Wpedantic BitcoinPrimeRootPilot.c -o BitcoinPrimeRootPilot -lcrypto -lm" in receipt and
            "experiment=./BitcoinPrimeRootPilot run --templates 100000 --seed 20261128" in receipt,
            "PILOT_RECEIPT")
    parity_a, parity_b = (json.loads(files[n]) for n in ("parity-native.json","parity-reference.json"))
    verify_report(parity_a,128,20261129)
    verify_report(parity_b,128,20261129)
    verify_parity(parity_a,parity_b)
    report = json.loads(files["report.json"])
    verify_report(report,100000,20261128)
    run_id, attempt = os.environ["GITHUB_RUN_ID"], os.environ["GITHUB_RUN_ATTEMPT"]
    require(run_id.isdecimal() and attempt.isdecimal(), "PILOT_RUN_ID")
    folder = Path(os.environ["RUNNER_TEMP"]) / ("prime-root-pilot-" + run_id + "-" + attempt)
    # Fresh directory prevents a pre-existing symlink or files from entering publication.
    folder.mkdir(mode=0o700, exist_ok=False)
    for name,data in files.items():
        (folder/name).write_bytes(data)
    digest = sha(files["report.json"])
    public = {"schema":"bitcoin-prime-root-ci-receipt-v1", "host":HOST, "uid":65534,
              "request_id":request["request_id"], "source_revision":request["source_revision"],
              "request_sha256":result["request_sha256"], "admin_source_revision":result["source_revision"],
              "bundle_sha256":BUNDLE_SHA, "source_sha256":SOURCE_SHA, "report_sha256":digest,
              "binary_sha256":checks["BitcoinPrimeRootPilot"], "checksums_sha256":sha(files["SHA256SUMS"]),
              "parity_templates":128, "templates":100000, "seed":20261128,
              "runtime_image":envelope["image_ref"], "runtime_image_id":envelope["image_id"],
              "runtime_image_pulled":envelope["image_pulled"]}
    (folder/"ci-receipt.json").write_text(json.dumps(public,sort_keys=True)+"\n",encoding="ascii")
    print("BITCOIN_PILOT_REPORT_SHA256=" + digest)
    print("BITCOIN_PILOT_REPORT_B64=" + base64.b64encode(files["report.json"]).decode("ascii"))
    return public

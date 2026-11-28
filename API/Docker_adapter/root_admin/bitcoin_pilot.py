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
import base64, hashlib, io, json, os, platform, resource, socket, subprocess, sys, tarfile, tempfile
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
need(sys.platform == "linux" and platform.machine().lower() in ("amd64", "x86_64"), "PILOT_NATIVE_PLATFORM")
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
                      "platform": "linux/amd64",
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
def digest(value):
    return value if isinstance(value,str) and re.fullmatch("sha256:[0-9a-f]{64}",value) else None
def word(value):
    return value if isinstance(value,str) and re.fullmatch("[a-z0-9_]{1,16}",value) else None
def inspect(ref):
    # Daemon stores differ. Inspection is diagnostic only; docker run receives the literal pin.
    result = {"daemon_id":None, "descriptor":None, "os":None, "arch":None}
    try:
        proc = subprocess.run(docker+["image","inspect",ref],capture_output=True,timeout=6)
        info = json.loads(proc.stdout)[0] if proc.returncode == 0 else {}
        descriptor = info.get("Descriptor") or {}
        result = {"daemon_id":digest(info.get("Id") or info.get("ID")),
                  "descriptor":digest(descriptor.get("digest")),
                  "os":word(info.get("Os") or info.get("OS")), "arch":word(info.get("Architecture"))}
    except (IndexError, KeyError, ValueError, TypeError, AttributeError, subprocess.TimeoutExpired):
        pass
    return result
def diagnostic(family, source, attempt, status, code, detail):
    print("PILOT_RUNTIME_META=" + json.dumps(dict(source,family=family,attempt=attempt,
                stage=status,rc=code,detail=detail),separators=(",",":")),flush=True)
options = ["run","--rm","--pull=never","--platform=linux/amd64","--network=none","--uts=host",
           "--user=65534:65534","--security-opt=no-new-privileges","--cap-drop=ALL","--read-only",
           "--tmpfs=/tmp:rw,exec,nosuid,nodev,mode=1777,size=256m","--pids-limit=64","--memory=512m",
           "--workdir=/tmp","--entrypoint=/usr/bin/env"]
env = ["-i","PATH=/usr/local/bin:/usr/bin:/bin","LANG=C","TZ=UTC","HOME=/tmp","TMPDIR=/tmp"]
smoke = """import pathlib, shutil, subprocess, tempfile, sys
import platform
if sys.platform != 'linux' or platform.machine().lower() not in ('x86_64','amd64'):
    sys.exit('PILOT_SMOKE_PLATFORM')
for tool in ('cc','bash','sha256sum','hostname','uname','cp','mktemp','dirname','date','mv','cat'):
    if not shutil.which(tool):
        sys.exit('PILOT_SMOKE_NO_'+tool)
with tempfile.TemporaryDirectory(dir='/tmp') as root:
    out = str(pathlib.Path(root)/'check')
    check = subprocess.run(['cc','-x','c','-','-o',out,'-lcrypto','-lm'],
        input=b'#include <openssl/sha.h>\\nint main(void){unsigned char d[32];return SHA256(d,0,d)==0;}\\n',
        capture_output=True)
    if check.returncode:
        sys.exit('PILOT_SMOKE_CC_LINK')
    if subprocess.run([out],capture_output=True).returncode:
        sys.exit('PILOT_SMOKE_EXEC')
"""
def container_args(image):
    return docker + options + [image] + env + ["python3","-I","-c"]
def probe(ref):
    try:
        proc = subprocess.run(container_args(ref)+[smoke],timeout=12,capture_output=True)
    except subprocess.TimeoutExpired:
        return 124, "smoke_timeout"
    details = []
    for line in proc.stderr.splitlines():
        if re.fullmatch(rb"PILOT_SMOKE_(NO_(cc|bash|sha256sum|hostname|uname|cp|mktemp|dirname|date|mv|cat)|CC_LINK|EXEC|PLATFORM)",line):
            details.append(line.decode("ascii"))
    if details:
        detail = details[0]
    else:
        text = proc.stderr.lower()
        detail = "unclassified"
        for needle, label in [(b"no such image","image_unavailable"),(b"unable to find image","image_unavailable"),
                              (b"manifest unknown","manifest_unknown"),(b"exec format","exec_format"),
                              (b"executable file not found","missing_entrypoint"),(b"no such file","missing_file"),
                              (b"no matching manifest","missing_platform"),(b"permission denied","permission_denied"),
                              (b"operation not permitted","operation_not_permitted"),(b"no space","no_space"),
                              (b"conflicting options","options_conflict")]:
            if needle in text:
                detail = label
                break
    return proc.returncode,detail
pulled = False
for choice,(ref,config) in enumerate(choices):
    family = ("mathlib","base","official")[choice]
    meta = inspect(ref)
    rc, detail = probe(ref)
    if ref == official and rc == 125:
        # Pull only the immutable platform manifest. A subsequent run still uses the exact ref
        # with --pull=never, regardless of the representation returned by image inspect.
        try:
            proc = subprocess.run(docker+["pull","--platform=linux/amd64",ref],timeout=300,
                                  stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            diagnostic(family,meta,"pull","pull",124,"timeout")
            fail("PULL_TIMEOUT")
        if proc.returncode:
            diagnostic(family,meta,"pull","pull",proc.returncode,"pull_error")
            fail("PULL_FAILED")
        pulled = True
        meta = inspect(ref)
        rc, detail = probe(ref)
    if rc == 0:
        break
    if ref == official:
        diagnostic(family,meta,"after_pull" if pulled else "cache","smoke",rc,detail)
else:
    fail("MISSING_TOOLS")
try:
    proc = subprocess.run(container_args(ref) + sys.argv[1:], timeout=200, capture_output=True)
except subprocess.TimeoutExpired:
    diagnostic(family,meta,"execute","native",124,"timeout")
    fail("CONTAINER_TIMEOUT")
if proc.returncode:
    diagnostic(family,meta,"execute","native",proc.returncode,"native_nonzero")
    for line in proc.stderr.splitlines():
        if re.fullmatch(rb"PILOT_NATIVE_FAILURE_(missing_openssl_header|missing_crypto_link|missing_compiler|sentinel_or_report_check|subprocess)|PILOT_(BUNDLE_HASH|HOST|ID|INPUT_MEMBER|RESULT_DIRECTORY|RESULT_FILE|RESULT_LIMIT|NATIVE_PLATFORM)",line):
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
envelope["metadata"] = meta
envelope["image_ref"] = ref
envelope["expected_manifest"] = official_digest if ref == official else None
envelope["published_config"] = config
envelope["launch_binding"] = "registry_manifest_digest" if ref == official else "local_image_id"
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


def valid_metadata(meta):
    return (isinstance(meta,dict) and set(meta) == {"daemon_id","descriptor","os","arch"}
            and all(meta[k] is None or (isinstance(meta[k],str) and re.fullmatch("sha256:[0-9a-f]{64}",meta[k]))
                    for k in ("daemon_id","descriptor"))
            and all(meta[k] is None or (isinstance(meta[k],str) and re.fullmatch("[a-z0-9_]{1,16}",meta[k]))
                    for k in ("os","arch")))


def runtime_diagnostic(result):
    """Return only known numeric IDs, platform fields and fixed diagnostic categories."""
    if len(result.get("stdout","")) > 210000:
        return {}
    details = {"smoke_timeout","unclassified","timeout","pull_error","native_nonzero","image_unavailable",
               "manifest_unknown","exec_format","missing_entrypoint","missing_file","missing_platform",
               "permission_denied","operation_not_permitted","no_space","options_conflict",
               "PILOT_SMOKE_CC_LINK","PILOT_SMOKE_EXEC","PILOT_SMOKE_PLATFORM"}
    details.update("PILOT_SMOKE_NO_" + tool for tool in
                   ("cc","bash","sha256sum","hostname","uname","cp","mktemp","dirname","date","mv","cat"))
    for line in result.get("stdout","").splitlines():
        if not line.startswith("PILOT_RUNTIME_META=") or len(line) > 700:
            continue
        try:
            value = json.loads(line.partition("=")[2])
            if set(value) != {"daemon_id","descriptor","os","arch","family","attempt","stage","rc","detail"}:
                continue
            meta = {k:value[k] for k in ("daemon_id","descriptor","os","arch")}
            if (valid_metadata(meta) and value["family"] in ("mathlib","base","official")
                    and value["attempt"] in ("cache","after_pull","pull","execute")
                    and value["stage"] in ("native","pull","smoke")
                    and type(value["rc"]) is int and -255 <= value["rc"] <= 255
                    and value["detail"] in details):
                return value
        except (TypeError, ValueError):
            pass
    return {}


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
    ref = envelope.get("image_ref")
    require(ref in IMAGE_PINS and envelope.get("native_host") == HOST and
            envelope.get("platform") == "linux/amd64" and type(envelope.get("image_pulled")) is bool,
            "PILOT_RUNTIME_BINDING")
    official = ref.startswith("docker.io/")
    require(envelope["launch_binding"] == ("registry_manifest_digest" if official else "local_image_id")
            and envelope["expected_manifest"] == (ref.split("@")[1] if official else None)
            and envelope["published_config"] == (IMAGE_PINS[ref] if official else None)
            and (not envelope["image_pulled"] or official)
            and valid_metadata(envelope.get("metadata")), "PILOT_RUNTIME_BINDING")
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
              "runtime_image":ref, "runtime_image_id":envelope["metadata"]["daemon_id"],
              "runtime_image_metadata":envelope["metadata"], "runtime_launch_binding":envelope["launch_binding"],
              "runtime_platform":envelope["platform"], "expected_manifest_digest":envelope["expected_manifest"],
              "published_config_digest":envelope["published_config"], "runtime_image_pulled":envelope["image_pulled"]}
    (folder/"ci-receipt.json").write_text(json.dumps(public,sort_keys=True)+"\n",encoding="ascii")
    print("BITCOIN_PILOT_REPORT_SHA256=" + digest)
    print("BITCOIN_PILOT_REPORT_B64=" + base64.b64encode(files["report.json"]).decode("ascii"))
    return public

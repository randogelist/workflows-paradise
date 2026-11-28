"""Relay the fixed Bitcoin response V2 holdout and verify its native result."""
import base64
import hashlib
import json
import math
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
JOB = "NETCUP-BITCOIN-RESPONSE-V2-1M-20261130-01"
TEMPLATES, SEED = 1000000, 20261130

# Executed by the native queue inside the digest-pinned, network-isolated container.
WORKER = r"""
import base64, hashlib, json, os, pathlib, platform, resource, socket, subprocess, sys, tempfile, time, zlib
def check(ok, code):
    if not ok: raise SystemExit(code)
def sha(raw): return hashlib.sha256(raw).hexdigest()
check(socket.gethostname().split('.')[0] == 'v2202607376101477840', 'V2_HOST')
check(os.geteuid() == 65534 and os.getegid() == 65534 and set(os.getgroups()) <= {65534}, 'V2_UID')
check(platform.system() == 'Linux' and platform.machine() == 'x86_64', 'V2_PLATFORM')
source = zlib.decompress(base64.b64decode(sys.argv[1],validate=True))
check(len(source) <= 100000 and sha(source) == sys.argv[2], 'V2_SOURCE')
os.umask(0o077)
resource.setrlimit(resource.RLIMIT_CORE, (0,0))
with tempfile.TemporaryDirectory(dir='/tmp') as work:
    os.chdir(work)
    pathlib.Path('pilot.c').write_bytes(source)
    def invoke(argv, seconds, error):
        result = subprocess.run(argv, capture_output=True, timeout=seconds)
        check(result.returncode == 0, error)
        return result.stdout
    version = invoke(['cc','--version'],5,'V2_COMPILER').decode().splitlines()[0]
    compile_args = ['cc','-std=c11','-O3','-Wall','-Wextra','-Wpedantic','pilot.c','-o','pilot','-lcrypto','-lm']
    invoke(compile_args,60,'V2_BUILD')
    checks = invoke(['./pilot','check'],20,'V2_CHECK')
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    start = time.monotonic()
    raw = invoke(['./pilot','run','--templates','1000000','--seed','20261130'],450,'V2_RUN')
    seconds = time.monotonic()-start
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    check(0 < len(raw) <= 32768, 'V2_REPORT_SIZE')
    benchmark = invoke(['./pilot','bench'],75,'V2_BENCH')
    check(0 < len(benchmark) < 4096, 'V2_BENCH_SIZE')
    binary = pathlib.Path('pilot').read_bytes()
    check(binary.startswith(b'\x7fELF') and 0 < len(checks) < 4096, 'V2_EXECUTABLE')
    print(json.dumps({'schema':'netcup-bitcoin-response-v2','host':socket.gethostname().split('.')[0],
        'uid':os.geteuid(),'source_sha256':sha(source),'binary_sha256':sha(binary),
        'compiler':version,'compile_argv':compile_args,'check_sha256':sha(checks),
        'check':checks.decode('utf-8').strip(),'report_sha256':sha(raw),
        'report_b64':base64.b64encode(raw).decode('ascii'),'elapsed_seconds':seconds,
        'benchmark_b64':base64.b64encode(benchmark).decode('ascii'),'benchmark_sha256':sha(benchmark),
        'user_cpu_seconds':after.ru_utime-before.ru_utime,'system_cpu_seconds':after.ru_stime-before.ru_stime,
        'peak_kib_all_child_processes':after.ru_maxrss},separators=(',',':')))
"""


def require(ok, code):
    if not ok:
        raise ValueError(code)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def make_body(source, checksum):
    require(len(source) <= 100000 and digest(source) == checksum, "V2_SOURCE_MISMATCH")
    encoded = base64.b64encode(zlib.compress(source, 9)).decode("ascii")
    argv = ["/usr/bin/docker", "--host", "unix:///var/run/docker.sock", "run", "--rm", "--pull=never",
            "--platform=linux/amd64", "--network=none", "--uts=host", "--user=65534:65534",
            "--security-opt=no-new-privileges", "--cap-drop=ALL", "--read-only", "--cpus=2", "--memory=512m",
            "--pids-limit=64", "--tmpfs=/tmp:rw,exec,nosuid,nodev,mode=1777,size=256m", "--workdir=/tmp",
            "--entrypoint=/usr/bin/env", IMAGE, "-i", "PATH=/usr/local/bin:/usr/bin:/bin", "HOME=/tmp",
            "LANG=C", "TZ=UTC", "/usr/local/bin/python3", "-I", "-c", WORKER, encoded, checksum]
    body = {"request_id": JOB, "argv": argv, "cwd": "/tmp", "timeout_seconds": 560}
    require(len(json.dumps(body,separators=(",",":")).encode()) <= 32768, "V2_REQUEST_SIZE")
    return body

SOURCE_SHA = "537d75350f3b234ece3bb0b584f17ff93c483f3a384635c2f1cd470d81e94db2"
SELF_CHECK = ("PASS: prefix-cached SHA256d equals one-shot; CPython sampling, V1/V2 gates, "
              "tie order and threshold checks.")
GROUPS = ("primary_v2_vs_v1_all", "v2_vs_uniform_from_scratch_all", "on_v1_gate_ranked_vs_uniform_root",
          "on_additive_gate_ranked_vs_uniform_two_bit", "on_additive_gate_ranked_vs_uniform_fresh",
          "on_changed_decisions_v2_vs_uniform_fresh", "on_v1_gate_ranked_vs_other_root")


def same(actual, calculated):
    if calculated is None:
        return actual is None
    return type(actual) in (float,int) and math.isclose(actual, calculated, rel_tol=2e-14, abs_tol=1e-15)


def verify_report(r):
    require(r["templates"] == TEMPLATES and r["seed"] == SEED and r["protocol"] == "bitcoin-ranked-additive-v2"
            and r["target_hex"] == "00"+"ff"*31 and r["v1_root_class"] == [65,130], "V2_PROTOCOL")
    ns = [r[k] for k in ("nine_misses","additive_gates","v1_gates","changed_tenth_nonce","v1_logical_queries",
                         "v2_logical_queries","uniform_logical_queries","physical_hashes_for_all_comparisons")]
    require(all(type(n) is int for n in ns), "V2_COUNTS")
    misses, gates, old, changed, v1, v2, uniform, physical = ns
    require(0 <= old <= gates <= misses <= TEMPLATES and 0 <= changed <= gates
            and v1 == v2 and TEMPLATES <= min(v2,uniform) <= max(v2,uniform) <= 10*TEMPLATES
            and max(v2,uniform) <= physical <= 24*TEMPLATES and int(r["uncached_sha256_compressions"]) == 3*physical
            and int(r["prefix_cached_sha256_compressions"]) == 2*physical+TEMPLATES, "V2_QUERY_BUDGET")
    groups = r["matched_comparisons"]
    require(set(groups) == set(GROUPS), "V2_GROUPS")
    for key,n in zip(GROUPS,(TEMPLATES,TEMPLATES,old,gates,gates,changed,old)):
        group = groups[key]
        w,l,both,neither = (group[k] for k in ("rule_only","control_only","both","neither"))
        require(all(type(k) is int and k >= 0 for k in (w,l,both,neither))
                and w+l+both+neither == group["n"] == n, "V2_PAIRED_COUNTS")
        expected = {"rule_hit_rate": (w+both)/n if n else None, "control_hit_rate":(l+both)/n if n else None,
                    "absolute_lift": (w-l)/n if n else None, "relative_lift":(w-l)/(l+both) if l+both else None,
                    "one_sided_p_upper_bound": (math.exp(-max(0,w-l)**2/(2*(w+l))) if w+l else 1) if n else None}
        require(all(same(group[k],v) for k,v in expected.items()), "V2_METRICS")
    first,base,alt = (groups[k] for k in (GROUPS[0],GROUPS[1],GROUPS[6]))
    require(first["rule_only"] + first["control_only"] <= changed and
            first["rule_only"]+first["both"] == base["rule_only"]+base["both"] and
            same(r["v1_gate_coin_averaged_absolute_lift"],
                 (alt["rule_only"]-alt["control_only"])/(2*old) if old else None), "V2_CROSS_CHECK")


def verify_native(envelope):
    require(envelope["schema"] == "netcup-bitcoin-response-v2" and envelope["host"] == HOST and
            envelope["uid"] == 65534 and envelope["source_sha256"] == SOURCE_SHA and
            re.fullmatch(r"[0-9a-f]{64}",envelope["binary_sha256"]) and envelope["check"] == SELF_CHECK and
            envelope["check_sha256"] == digest((SELF_CHECK+"\n").encode()) and
            re.fullmatch(r"[ -~]{1,256}",envelope["compiler"]) and
            envelope["compile_argv"] == ["cc","-std=c11","-O3","-Wall","-Wextra","-Wpedantic","pilot.c",
                                         "-o","pilot","-lcrypto","-lm"], "V2_NATIVE_BINDING")
    for key in ("elapsed_seconds","user_cpu_seconds","system_cpu_seconds","peak_kib_all_child_processes"):
        x = envelope[key]
        require(type(x) in (int,float) and math.isfinite(x) and x >= 0, "V2_RESOURCE")
    require(0 < envelope["elapsed_seconds"] <= 451, "V2_DURATION")
    raw = base64.b64decode(envelope["report_b64"], validate=True)
    require(len(raw) <= 32768 and digest(raw) == envelope["report_sha256"], "V2_REPORT_HASH")
    verify_report(json.loads(raw))
    benchmark_raw = base64.b64decode(envelope['benchmark_b64'], validate=True)
    require(len(benchmark_raw) <= 4096 and digest(benchmark_raw) == envelope['benchmark_sha256'], 'V2_BENCH_HASH')
    verify_benchmark(json.loads(benchmark_raw))
    return raw


def verify_benchmark(b):
    require(b['protocol'] == 'sha256d-prefix-crossover-v1' and b['templates_per_repeat'] == 10000 and
            b['nonces_per_template'] == 10 and b['repeats'] == 8 and b['hashes_per_arm'] == 800000
            and b['checksum_match'] is True and re.fullmatch(r'[a-f0-9]+', b['digest_checksum']), 'V2_BENCH_SCHEMA')
    for mode in ('full','cached'):
        times = b[mode + '_ns']
        require(isinstance(times,list) and len(times) == 8 and all(type(t) is int and t > 0 for t in times)
                and sum(times) == b[mode + '_total_ns'], 'V2_BENCH_TIMES')
    require(same(b['speedup'], b['full_total_ns'] / b['cached_total_ns']), 'V2_BENCH_SPEEDUP')


def main():
    sys.path.insert(0, str(HERE.parent))
    import relay
    require(socket.gethostname().split('.')[0] == HOST and os.geteuid() != 0 and
            pwd.getpwuid(os.geteuid()).pw_name == 'spinal-runner' and os.environ["GITHUB_REF"] == "refs/heads/main"
            and os.environ["GITHUB_REPOSITORY"] == "randogelist/workflows-paradise" and
            os.environ["GITHUB_EVENT_NAME"] == "push", "V2_RUNNER")
    commit = os.environ["GITHUB_SHA"]
    require(re.fullmatch("[0-9a-f]{40}", commit), "V2_COMMIT")
    request = json.loads((HERE/"request.json").read_bytes())
    require(set(request) == {"enabled","source_sha256"} and type(request["enabled"]) is bool and
            request["source_sha256"] == SOURCE_SHA, "V2_REQUEST")
    if not request["enabled"]:
        print("RESPONSE_V2_STATE=DISABLED")
        return
    body = make_body((HERE/"BitcoinResponseV2.c").read_bytes(), SOURCE_SHA)
    client = relay.Client(relay.read_token(),relay.read_port())
    job = client.submit(body)  # Exact resubmissions reuse the server's original job record.
    result = client.observe(job, 610)
    require(result["state"] == "SUCCEEDED" and result["exit_code"] == 0 and not result["timed_out"]
            and not result["output_truncated"], failure_code(result))
    require(not result["stderr"].strip() and len(result["stdout"]) <= 60000, "V2_NATIVE_OUTPUT")
    native = json.loads(result["stdout"])
    verify_native(native)
    receipt = {k:v for k,v in native.items() if k not in {"report_b64","benchmark_b64"}}
    receipt.update(request_id=JOB,request_sha256=job["request_sha256"],source_commit=commit,
                   native_service_revision=result["source_revision"],image=IMAGE,
                   ci_run_id=os.environ["GITHUB_RUN_ID"],ci_run_attempt=os.environ["GITHUB_RUN_ATTEMPT"])
    print("RESPONSE_V2_RECEIPT=" + json.dumps(receipt,sort_keys=True,separators=(",",":")))
    print("RESPONSE_V2_REPORT_B64=" + native["report_b64"])
    print("RESPONSE_V2_BENCH_B64=" + native["benchmark_b64"])


def failure_code(result):
    for line in result["stderr"].splitlines():
        if line in {"V2_HOST","V2_UID","V2_PLATFORM","V2_SOURCE","V2_COMPILER","V2_BUILD",
                    "V2_CHECK","V2_RUN","V2_REPORT_SIZE","V2_EXECUTABLE","V2_BENCH","V2_BENCH_SIZE"}:
            return line
    return "V2_NATIVE_" + result["state"]


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        text = str(error)
        print("RESPONSE_V2_ERROR=" + (text if re.fullmatch("[A-Z0-9_]{1,100}",text) else type(error).__name__),
              file=sys.stderr)
        sys.exit(1)

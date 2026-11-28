"""Relay and verify the fixed four-shard ranked-nonce replication."""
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
JOB = "NETCUP-RANKED-REPLICATION-67M-CROSS-01"
SOURCE_SHA = "5e3ba6dc4acd6b9a8745a6d0895c8b09d8733fd13da5021565f6d993fe5289e4"
SELF_CHECK = "PASS: frozen V2 gate, SHA256d prefix, nonce controls, crossed pairs and moments."
PAIR_COUNT = 1 << 23
SEED_BASE = 0x52504c0000000000
TOTAL_FIELDS = ("pairs", "eligible", "total_headers", "nine_misses", "probe_hashes", "single_policy_queries_including_screening", "physical_hashes", "own_hits",
                "donor_hits", "control_hits", "both_own_donor", "x_sum", "x_sq_sum", "y_sum",
                "y_sq_sum", "xy_sum", "same_mask_pairs")
COMPILE = ["cc","-std=c11","-O3","-Wall","-Wextra","-Wpedantic","trial.c","-o","trial","-lcrypto","-lm"]

# These exact bytes are submitted as one job to the native Netcup queue.
WORKER = r"""
import base64, concurrent.futures, hashlib, json, os, pathlib, platform, resource, socket, subprocess, sys, tempfile, time, zlib
def check(ok, code):
    if not ok: raise SystemExit(code)
def sha(raw): return hashlib.sha256(raw).hexdigest()
def call(args, seconds, stage):
    try:
        proc = subprocess.run(args, capture_output=True, timeout=seconds)
    except subprocess.TimeoutExpired:
        raise SystemExit('REPLICATION_TIMEOUT_' + stage)
    check(proc.returncode == 0, 'REPLICATION_' + stage)
    return proc.stdout
check(socket.gethostname().split('.')[0] == 'v2202607376101477840', 'REPLICATION_HOST')
check(os.geteuid() == 65534 and os.getegid() == 65534 and set(os.getgroups()) <= {65534}, 'REPLICATION_UID')
check(platform.system() == 'Linux' and platform.machine() == 'x86_64', 'REPLICATION_PLATFORM')
os.umask(0o077)
resource.setrlimit(resource.RLIMIT_CORE,(0,0))
source = zlib.decompress(base64.b64decode(sys.argv[1],validate=True))
check(0 < len(source) <= 100000 and sha(source) == sys.argv[2], 'REPLICATION_SOURCE')
with tempfile.TemporaryDirectory(dir='/tmp') as work:
    os.chdir(work)
    pathlib.Path('trial.c').write_bytes(source)
    compiler = call(['cc','--version'],5,'COMPILER').decode('ascii').splitlines()[0]
    args = ['cc','-std=c11','-O3','-Wall','-Wextra','-Wpedantic','trial.c','-o','trial','-lcrypto','-lm']
    call(args,40,'BUILD')
    checks = call(['./trial','check'],10,'CHECK')
    binary = pathlib.Path('trial').read_bytes()
    check(binary.startswith(b'\x7fELF') and 0 < len(checks) < 4096,'REPLICATION_EXECUTABLE')
    def shard(i):
        raw = call(['./trial','shard',str(i)],510,'SHARD_'+str(i))
        check(0 < len(raw) < 8192,'REPLICATION_SHARD_SIZE')
        return raw
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    start = time.monotonic()
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        shard_bytes = list(pool.map(shard,range(4)))
    elapsed = time.monotonic() - start
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    report = {'protocol':'ranked-replication-v1', 'shards':[json.loads(raw) for raw in shard_bytes]}
    raw = json.dumps(report,separators=(',',':'),sort_keys=True).encode('ascii')
    envelope = {'schema':'netcup-ranked-replication-v1','host':socket.gethostname().split('.')[0],
        'uid':os.geteuid(),'source_sha256':sha(source),'binary_sha256':sha(binary),'compiler':compiler,
        'compile_argv':args,'self_check':checks.decode('ascii').strip(),'check_sha256':sha(checks),
        'report_sha256':sha(raw),'report_b64':base64.b64encode(raw).decode('ascii'),
        'elapsed_seconds':elapsed,'user_cpu_seconds':after.ru_utime-before.ru_utime,
        'system_cpu_seconds':after.ru_stime-before.ru_stime,'peak_kib_max_child':after.ru_maxrss}
    print(json.dumps(envelope,separators=(',',':')))
"""


def require(ok, code):
    if not ok:
        raise ValueError(code)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def body_for(source):
    require(0 < len(source) <= 100000 and digest(source) == SOURCE_SHA, "REPLICATION_SOURCE_PIN")
    encoded = base64.b64encode(zlib.compress(source,9)).decode("ascii")
    argv = ["/usr/bin/docker","--host","unix:///var/run/docker.sock","run","--rm","--pull=never",
            "--platform=linux/amd64","--network=none","--uts=host","--user=65534:65534",
            "--security-opt=no-new-privileges","--cap-drop=ALL","--read-only","--cpus=4","--memory=512m",
            "--pids-limit=64","--tmpfs=/tmp:rw,exec,nosuid,nodev,mode=1777,size=256m","--workdir=/tmp",
            "--entrypoint=/usr/bin/env",IMAGE,"-i","PATH=/usr/local/bin:/usr/bin:/bin","HOME=/tmp",
            "LANG=C","TZ=UTC","/usr/local/bin/python3","-I","-c",WORKER,encoded,SOURCE_SHA]
    body = {"request_id":JOB,"argv":argv,"cwd":"/tmp","timeout_seconds":580}
    require(len(json.dumps(body,separators=(",",":")).encode()) <= 32768, "REPLICATION_BODY_SIZE")
    return body


def verify_shard(s, i):
    require(s['protocol'] == 'ranked-replication-v1' and s['shard'] == i and
            s['header_seed'] == SEED_BASE + 2*i and s['control_seed'] == SEED_BASE + 2*i+1 and
            s['header_seed_hex'] == format(s['header_seed'], '016x') and
            s['control_seed_hex'] == format(s['control_seed'], '016x'),
            'REPLICATION_SHARD_BINDING')
    require(all(type(s[k]) is int for k in TOTAL_FIELDS), 'REPLICATION_INTEGER')
    n,e,headers,misses = (s[k] for k in ('pairs','eligible','total_headers','nine_misses'))
    require(n == PAIR_COUNT and e == 2*n and e <= misses <= headers and
            headers + 8*misses <= s['probe_hashes'] <= 9*headers and
            s['probe_hashes']+8*e <= s['physical_hashes'] <= s['probe_hashes']+10*e and
            s['single_policy_queries_including_screening'] == s['probe_hashes']+e,
            'REPLICATION_EXPOSURE')
    own,donor,control,both = (s[k] for k in ('own_hits','donor_hits','control_hits','both_own_donor'))
    require(0 <= both <= min(own,donor) and own+donor-both <= e and 0 <= control <= 8*e and
            0 <= s['same_mask_pairs'] <= n and own+donor-2*both <= e-2*s['same_mask_pairs'],
            'REPLICATION_HITS')
    require(s['xy_sum']**2 <= s['x_sq_sum']*s['y_sq_sum'], 'REPLICATION_CROSS_MOMENT')
    for name, limit, expected in [('x',16,8*own-control),('y',2,own-donor)]:
        total, square = s[name+'_sum'],s[name+'_sq_sum']
        require(total == expected and abs(total) <= n*limit and 0 <= square <= n*limit*limit and
                total*total <= n*square and (square-total)%2 == 0, 'REPLICATION_CLUSTER_MOMENTS')


def verify_native(env):
    require(env['schema']=='netcup-ranked-replication-v1' and env['host']==HOST and env['uid']==65534 and
            env['source_sha256']==SOURCE_SHA and re.fullmatch('[0-9a-f]{64}',env['binary_sha256']) and
            env['self_check']==SELF_CHECK and env['check_sha256']==digest((SELF_CHECK+'\n').encode()) and
            env['compile_argv']==COMPILE and re.fullmatch(r'[ -~]{1,256}',env['compiler']),
            'REPLICATION_NATIVE_BINDING')
    for k in ('elapsed_seconds','user_cpu_seconds','system_cpu_seconds','peak_kib_max_child'):
        require(type(env[k]) in (int,float) and math.isfinite(env[k]) and env[k]>=0,'REPLICATION_RESOURCE')
    require(0 < env['elapsed_seconds'] < 540,'REPLICATION_DURATION')
    raw=base64.b64decode(env['report_b64'],validate=True)
    require(len(raw)<=40000 and digest(raw)==env['report_sha256'],'REPLICATION_REPORT_HASH')
    r=json.loads(raw)
    require(r['protocol']=='ranked-replication-v1' and len(r['shards'])==4,'REPLICATION_REPORT')
    for idx,s in enumerate(r['shards']):
        verify_shard(s,idx)
    return {key:sum(s[key] for s in r['shards']) for key in TOTAL_FIELDS}


def main():
    sys.path.insert(0, str(HERE.parent))
    import relay
    require(socket.gethostname().split('.')[0]==HOST and os.geteuid()!=0 and
            pwd.getpwuid(os.geteuid()).pw_name=='spinal-runner' and
            os.environ['GITHUB_REF']=='refs/heads/main' and
            os.environ['GITHUB_REPOSITORY']=='randogelist/workflows-paradise' and
            os.environ['GITHUB_EVENT_NAME']=='push','REPLICATION_CONTEXT')
    commit=os.environ['GITHUB_SHA']
    require(re.fullmatch('[0-9a-f]{40}',commit),'REPLICATION_COMMIT')
    request=json.loads((HERE/'request.json').read_bytes())
    require(set(request)=={'enabled','source_sha256'} and type(request['enabled']) is bool and
            request['source_sha256']==SOURCE_SHA,'REPLICATION_REQUEST')
    if not request['enabled']:
        print('RANKED_REPLICATION_STATE=DISABLED')
        return
    body=body_for((HERE/'BitcoinRankedReplication.c').read_bytes())
    client=relay.Client(relay.read_token(),relay.read_port())
    accepted=client.submit(body)
    result=client.observe(accepted,615)
    if result['state']!='SUCCEEDED' or result['exit_code']!=0 or result['timed_out'] or result['output_truncated']:
        reason=result['stderr'].strip()
        require(False,reason if re.fullmatch(r'REPLICATION_[A-Z0-9_]{1,65}',reason) else 'REPLICATION_NATIVE_FAILURE')
    require(not result['stderr'].strip() and len(result['stdout']) < 65000,'REPLICATION_OUTPUT')
    env=json.loads(result['stdout'])
    totals=verify_native(env)
    receipt={k:v for k,v in env.items() if k!='report_b64'}
    receipt.update(request_id=JOB,request_sha256=accepted['request_sha256'],source_commit=commit,
                   native_service_revision=result['source_revision'],image=IMAGE,totals=totals,
                   ci_run_id=os.environ['GITHUB_RUN_ID'],ci_run_attempt=os.environ['GITHUB_RUN_ATTEMPT'])
    print('RANKED_REPLICATION_RECEIPT='+json.dumps(receipt,sort_keys=True,separators=(',',':')))
    print('RANKED_REPLICATION_REPORT_B64='+env['report_b64'])


if __name__=='__main__':
    try:
        main()
    except Exception as exc:
        code=str(exc)
        print('RANKED_REPLICATION_ERROR='+(code if re.fullmatch(r'[A-Z0-9_]{1,100}',code) else type(exc).__name__),
              file=sys.stderr)
        sys.exit(1)

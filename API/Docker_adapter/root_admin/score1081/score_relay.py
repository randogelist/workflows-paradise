"""Authenticated, fixed-source Netcup submission and read-only status for the score test."""
import base64
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import socket
import stat
import subprocess
import sys
import urllib.request


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import primeroot_ci as v1
import relay
import score_receipt


REPO = 'randogelist/workflows-paradise'
V1_PIN = 'c1cca1aba148d2c22ae458e1b9d031d89540cfea'
OP = 'RUN_PRIMEROOT1081_SCORE'
JOB = 'ROOT-ADMIN-DEPLOY-20261128-06'
REQUEST = 'score1081_request.json'
NAMES = ('main.c', 'pr_rng.c', 'pr_rng.h', 'pr_sha.c', 'pr_sha.h')
SCOPE = 'API/Docker_adapter/root_admin/'
require = relay.require


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode('ascii')


def request_file():
    fd = os.open(HERE.parent / REQUEST, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, 'rb') as stream:
        require(stat.S_ISREG(os.fstat(stream.fileno()).st_mode), 'REQUEST_NOT_REGULAR')
        raw = stream.read(4097)
    require(len(raw) <= 4096, 'REQUEST_TOO_LARGE')
    r = json.loads(raw, object_pairs_hook=relay.unique_object)
    keys = {'schema','operation','request_id','enabled','source_revision','source_sha256','protocol_sha256'}
    require(isinstance(r,dict) and set(r) in (keys,keys|{'observe_only'}) and
            r['schema']=='user-root-admin-request-v1' and r['operation']==OP and r['request_id']==JOB and
            type(r['enabled']) is bool and type(r.get('observe_only',False)) is bool,'INVALID_SCORE_REQUEST')
    values = [r['source_revision'],r['source_sha256'],r['protocol_sha256']]
    require((not r['enabled'] and values==[None,None,None]) or
            all(isinstance(v,str) and p.fullmatch(v) for v,p in zip(values,[relay.HEX40,relay.HEX64,relay.HEX64])),
            'INVALID_SCORE_PINS')
    return r,raw


def context():
    head = os.environ.get('GITHUB_SHA','')
    run = os.environ.get('GITHUB_RUN_ID','')
    attempt = os.environ.get('GITHUB_RUN_ATTEMPT','')
    event = os.environ.get('GITHUB_EVENT_NAME','')
    mode = os.environ.get('SCORE_OPERATION','') or ('status' if event=='workflow_dispatch' else '')
    require(os.environ.get('GITHUB_REPOSITORY')==REPO and os.environ.get('GITHUB_REF')=='refs/heads/main' and
            relay.HEX40.fullmatch(head) and re.fullmatch('[0-9]{1,24}',run) and
            re.fullmatch('[0-9]{1,12}',attempt) and ((event=='push' and mode=='') or
            (event=='workflow_dispatch' and mode in ('status','start'))),'INVALID_CI_CONTEXT')
    require(socket.gethostname().split('.')[0]==v1.HOST and os.getuid()==os.geteuid()!=0 and
            pwd.getpwuid(os.getuid()).pw_name=='spinal-runner','DESIGNATED_NETCUP_RUNNER_REQUIRED')
    git = ['git','-C',str(HERE)]
    actual = subprocess.check_output(git+['rev-parse','HEAD'],stderr=subprocess.DEVNULL,timeout=10)
    require(actual.strip()==head.encode('ascii'),'HEAD_MISMATCH')
    return {'run_id':run,'attempt':attempt,'relay_commit':head},event,mode


def check_live_request(raw):
    # An old queued start must not reinstate an activation the owner has disabled.
    url = 'https://api.github.com/repos/'+REPO+'/contents/'+SCOPE+REQUEST+'?ref=main'
    headers = {'User-Agent':'Netcup-Score-Relay','Accept':'application/vnd.github.raw+json',
               'Authorization':'Bearer '+os.environ['SCORE_READ_TOKEN']}
    op = urllib.request.build_opener(relay.NoRedirect())
    with op.open(urllib.request.Request(url,headers=headers),timeout=15) as response:
        require(response.read(4097)==raw,'ACTIVATION_SUPERSEDED')


def job_body(request, info):
    revision = request['source_revision']
    ancestor = subprocess.run(['git','-C',str(HERE),'merge-base','--is-ancestor',revision,info['relay_commit']],
                              stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10)
    require(ancestor.returncode==0,'SOURCE_NOT_ON_BRANCH')
    v1.pinned(V1_PIN,'primeroot_ci.py')
    v1.pinned(info['relay_commit'],'relay.py')
    for path in ('score_relay.py','score_receipt.py'):
        v1.pinned(revision,'score1081/'+path)
    worker = v1.pinned(revision,'score1081/score_worker.py')
    sources = {n:v1.pinned(revision,'score1081/'+n).decode('utf-8') for n in NAMES}
    require(sha(canonical(sources))==request['source_sha256'],'SOURCE_DIGEST')
    protocol = v1.pinned(revision,'score1081/protocol.md')
    require(sha(protocol)==request['protocol_sha256'],'PROTOCOL_DIGEST')
    sources['protocol.md'] = protocol.decode('utf-8')
    require(v1.DOCKER_LAUNCH.count('--cpus=1')==1,'LAUNCHER_CPU_BINDING')
    script = v1.DOCKER_LAUNCH.replace('--cpus=1','--cpus=2')
    reader = ("import base64,sys,zlib;"
              "exec(compile(zlib.decompress(base64.b64decode(sys.argv.pop(1))),"
              "'score_worker.py','exec'))")
    args = ['/bin/bash','-c',script,'score1081',v1.COMPILER_IMAGE,v1.CACHED_IMAGE,reader,
            v1.encoded(worker),v1.encoded(canonical(sources))]
    body = {'request_id':JOB,'argv':args,'cwd':'/tmp','timeout_seconds':590}
    require(len(relay.canonical(body))<=32768,'JOB_SIZE')
    return body


def saved(client, binding):
    # saved_job supplies the shared authenticated response/binding validation.
    try:
        return client.saved_job(binding)
    except relay.Obstruction as exc:
        if str(exc)!='ADMIN_JOB_STATUS_UNAVAILABLE':
            raise
        code,_ = client.http('GET','/admin/v1/jobs/'+JOB)
        if code==404:
            return None
        raise


def submit(client, body):
    code,_ = client.http('GET','/admin/v1/jobs/'+JOB,authenticated=False)
    require(code==401,'ADMIN_AUTHENTICATION_GATE_FAILED')
    accepted = client.submit(body)
    return client.observe(accepted,660)


def verify(result, r, info):
    require(result['state']=='SUCCEEDED' and result['exit_code']==0 and not result['timed_out'] and
            not result['output_truncated'],'JOB_DID_NOT_SUCCEED')
    lines = result['stdout'].splitlines()
    images = [l.partition('=')[2] for l in lines if l.startswith('PRIMEROOT_IMAGE=')]
    marks = [l.partition('=')[2] for l in lines if l.startswith('SCORE1081=')]
    require(len(marks)==1 and len(images)==1 and images[0] in (v1.COMPILER_IMAGE,v1.CACHED_IMAGE),'WORKER_MARKERS')
    obj = json.loads(marks[0],object_pairs_hook=relay.unique_object)
    fields={'schema','uid','hostname','compiler','source_sha256','protocol_sha256','binary_sha256','binary_b64','output'}
    require(isinstance(obj,dict) and set(obj)==fields and obj['schema']=='primeroot1081.score.worker.v1' and
            type(obj['uid']) is int and obj['uid']==65534 and obj['hostname']=='primeroot1081' and
            obj['source_sha256']==r['source_sha256'] and obj['protocol_sha256']==r['protocol_sha256'],'WORKER_BINDING')
    require(isinstance(obj['compiler'],str) and re.fullmatch(r'[a-zA-Z0-9 +,.:_()/~-]{1,256}',obj['compiler']) and
            isinstance(obj['output'],str) and len(obj['output'])<=32768 and isinstance(obj['binary_b64'],str) and
            len(obj['binary_b64'])<=174764,'WORKER_SIZE')
    elf = base64.b64decode(obj['binary_b64'],validate=True)
    require(64<=len(elf)<=131072 and elf.startswith(b'\x7fELF') and sha(elf)==obj['binary_sha256'],'ELF_DIGEST')
    stats = score_receipt.verify_output(obj['output'])
    require(isinstance(stats,dict) and len(canonical(stats))<=32768,'SCORE_RESULT_SHAPE')
    receipt = dict(info,schema='primeroot1081.score.ci.v1',host=v1.HOST,uid=obj['uid'],compiler=obj['compiler'],
                   compiler_image=images[0],source_revision=r['source_revision'],source_sha256=r['source_sha256'],
                   protocol_sha256=r['protocol_sha256'],binary_sha256=sha(elf),request_id=JOB,
                   request_sha256=result['request_sha256'],result=stats)
    return elf,receipt


def stage_files(elf,raw,receipt):
    directory=Path(os.environ['RUNNER_TEMP'])/('score1081-'+receipt['run_id']+'-'+receipt['attempt'])
    directory.mkdir(mode=0o700,exist_ok=True)
    require(stat.S_ISDIR(directory.lstat().st_mode) and directory.stat().st_uid==os.getuid(),'STAGING_DIRECTORY')
    sums=(sha(elf)+'  score1081\n'+sha(raw)+'  receipt.json\n').encode('ascii')
    for name,content in [('score1081',elf),('receipt.json',raw),('SHA256SUMS',sums)]:
        path=directory/name
        try:
            with path.open('xb') as stream:
                stream.write(content)
        except FileExistsError:
            require(stat.S_ISREG(path.lstat().st_mode) and path.stat().st_size==len(content) and
                    path.read_bytes()==content,'STAGING_CONFLICT')
        path.chmod(0o755 if name=='score1081' else 0o600)


def run():
    info,event,mode=context()
    r,request_bytes=request_file()
    publication=sys.argv[1:]==['--recover-for-publication']
    require(not sys.argv[1:] or (publication and event=='push' and info['attempt']=='1' and
            os.environ.get('GITHUB_JOB')=='publish'),'INVALID_INVOCATION')
    status=publication or mode=='status' or (r.get('observe_only',False) and event=='push' and r['enabled'])
    if not status and not r['enabled']:
        return {'state':'DISABLED'}
    if publication:
        require(r['enabled'] and not r.get('observe_only',False),'PUBLICATION_NOT_ENABLED')
    if not r['source_revision']:
        return {'state':'UNCONFIGURED'}
    body=job_body(r,info)
    binding={'request_id':JOB,'request_sha256':sha(relay.canonical(body)),'state':'QUEUED'}
    if not status:
        require(r['enabled'] and not r.get('observe_only',False),'START_NOT_ENABLED')
        check_live_request(request_bytes)
    client=relay.Client(relay.read_token(),relay.read_port())
    result=saved(client,binding)
    fresh=result is None
    if not status:
        result=submit(client,body) if fresh else client.observe(binding,660)
    if result is None:
        require(not publication,'NO_SAVED_JOB')
        return {'state':'NOT_FOUND','request_id':JOB}
    if result['state'] in ('QUEUED','RUNNING'):
        require(not publication,'SAVED_JOB_INCOMPLETE')
        return {'state':result['state'],'request_id':JOB}
    if result['state']!='SUCCEEDED':
        print('SCORE_DIAGNOSTIC='+json.dumps(relay.failure_projection(result),sort_keys=True))
        raise relay.Obstruction('SAVED_JOB_FAILED')
    elf,receipt=verify(result,r,info)
    raw=(json.dumps(receipt,sort_keys=True,indent=2)+'\n').encode('utf-8')
    hashes={'binary_sha256':sha(elf),'receipt_sha256':sha(raw)}
    ready=not status and fresh and event=='push' and info['attempt']=='1'
    if publication:
        require(hashes['binary_sha256']==os.environ['SCORE_BINARY_SHA256'] and
                hashes['receipt_sha256']==os.environ['SCORE_RECEIPT_SHA256'],'PUBLICATION_HASH_MISMATCH')
    if ready or publication:
        stage_files(elf,raw,receipt)
    if ready:
        with open(os.environ['GITHUB_OUTPUT'],'a',encoding='utf-8') as stream:
            print('score_ready=true',file=stream)
            for name,value in hashes.items():
                print(name+'='+value,file=stream)
    print('SCORE_RESULT='+canonical(receipt['result']).decode('ascii'))
    return dict(hashes,state='SUCCEEDED',request_id=JOB,request_sha256=binding['request_sha256'],
                source_sha256=r['source_sha256'],protocol_sha256=r['protocol_sha256'],read_only=status)


if __name__=='__main__':
    try:
        print('SCORE_RELAY='+json.dumps(run(),sort_keys=True))
    except Exception as exc:
        code=str(exc) if isinstance(exc,relay.Obstruction) else ''
        print('SCORE_RELAY='+json.dumps({'state':'OBSTRUCTED','error':code if re.fullmatch('[A-Z][A-Z0-9_]{1,80}',code)
                                        else 'SCORE_RELAY_FAILED'}))
        raise SystemExit(1)

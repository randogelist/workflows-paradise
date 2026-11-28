#!/usr/bin/env python3
"""Relay one explicit deployment to the authorized localhost root administration API."""
import hashlib
import ipaddress
import json
import os
import pwd
import re
import socket
import stat
import time
import urllib.error
import urllib.request
from pathlib import Path

TOKEN_FILE = Path('/etc/spinal-lab-admin/token')
PORT_FILE = Path('/etc/spinal-lab-admin/port')
MAX_RESPONSE = 2 * 1024 * 1024
MAX_OUTPUT = 262144
STATES = {'QUEUED', 'RUNNING', 'SUCCEEDED', 'FAILED', 'UNKNOWN'}
PILOT_OPERATION = 'RUN_BITCOIN_PRIME_ROOT_PILOT'
HEX40 = re.compile(r'[0-9a-f]{40}\Z')
HEX64 = re.compile(r'[0-9a-f]{64}\Z')
DEPLOY_SCRIPT = '''set -euo pipefail
export GIT_TERMINAL_PROMPT=0
revision=$1
[[ "$revision" =~ ^[0-9a-f]{40}$ ]]
test "$(hostname -s)" = v2202607376101477840
test "$(id -u)" = 0
source_dir=$(mktemp -d /root/spinal-api-deploy.XXXXXX)
git -C "$source_dir" init -q
git -C "$source_dir" -c core.hooksPath=/dev/null fetch -q --depth=1 https://github.com/randogelist/workflows-paradise.git "$revision"
test "$(git -C "$source_dir" rev-parse FETCH_HEAD)" = "$revision"
git -C "$source_dir" -c core.hooksPath=/dev/null checkout -q --detach FETCH_HEAD
bash "$source_dir/API/Docker_adapter/dummy_lab/deploy.sh"
'''
TESTBOKE_SCRIPT = '''set -euo pipefail
export GIT_TERMINAL_PROMPT=0
revision=$1
testboke_revision=$2
[[ "$revision" =~ ^[0-9a-f]{40}$ ]]
[[ "$testboke_revision" =~ ^[0-9a-f]{40}$ ]]
test "$(hostname -s)" = v2202607376101477840
test "$(id -u)" = 0
source_dir=$(mktemp -d /root/spinal-testboke-provider.XXXXXX)
git -C "$source_dir" init -q
git -C "$source_dir" -c core.hooksPath=/dev/null fetch -q --depth=1 https://github.com/randogelist/workflows-paradise.git "$revision"
test "$(git -C "$source_dir" rev-parse FETCH_HEAD)" = "$revision"
git -C "$source_dir" -c core.hooksPath=/dev/null checkout -q --detach FETCH_HEAD
testboke_dir=$(mktemp -d /root/spinal-testboke-client.XXXXXX)
git -C "$testboke_dir" init -q
git -C "$testboke_dir" -c core.hooksPath=/dev/null fetch -q --depth=1 https://github.com/randogelist/Testboke.git "$testboke_revision"
test "$(git -C "$testboke_dir" rev-parse FETCH_HEAD)" = "$testboke_revision"
git -C "$testboke_dir" -c core.hooksPath=/dev/null checkout -q --detach FETCH_HEAD
python3 - "$testboke_dir/testcase.json" "$revision" <<'PY_TESTBOKE_PIN'
import json,pathlib,sys
value=json.loads(pathlib.Path(sys.argv[1]).read_text())
if value.get('provider_commit')!=sys.argv[2]:
 raise SystemExit('TESTBOKE_PROVIDER_PIN_MISMATCH')
PY_TESTBOKE_PIN
export TESTBOKE_BASE_COMMIT="$testboke_revision"
export TESTBOKE_PROVIDER_COMMIT="$revision"
bash "$source_dir/API/Docker_adapter/dummy_lab/deploy.sh"
export API_TOKEN_FILE=/opt/spinal-dummy-lab/secrets/api_token
export TESTBOKE_REPORT_PATH="/opt/spinal-dummy-lab/reports/$revision.testboke.json"
python3 "$testboke_dir/client/leaner.py"
'''


PROBE_API_DOCS_SCRIPT = '''set -euo pipefail
export GIT_TERMINAL_PROMPT=0
revision=$1
[[ "$revision" =~ ^[0-9a-f]{40}$ ]]
test "$(hostname -s)" = v2202607376101477840
test "$(id -u)" = 0
source_dir=$(mktemp -d /root/spinal-api-docs-probe.XXXXXX)
git -C "$source_dir" init -q
git -C "$source_dir" -c core.hooksPath=/dev/null fetch -q --depth=1 https://github.com/randogelist/workflows-paradise.git "$revision"
test "$(git -C "$source_dir" rev-parse FETCH_HEAD)" = "$revision"
git -C "$source_dir" -c core.hooksPath=/dev/null checkout -q --detach FETCH_HEAD
python3 "$source_dir/API/Docker_adapter/root_admin/probe_api_docs.py" "$revision"
'''


DEPLOY_API_DOCS_SCRIPT = '''set -euo pipefail
export GIT_TERMINAL_PROMPT=0
revision=$1
[[ "$revision" =~ ^[0-9a-f]{40}$ ]]
test "$(hostname -s)" = v2202607376101477840
test "$(id -u)" = 0
source_dir=$(mktemp -d /root/spinal-api-docs-deploy.XXXXXX)
git -C "$source_dir" init -q
git -C "$source_dir" -c core.hooksPath=/dev/null fetch -q --depth=1 https://github.com/randogelist/workflows-paradise.git "$revision"
test "$(git -C "$source_dir" rev-parse FETCH_HEAD)" = "$revision"
git -C "$source_dir" -c core.hooksPath=/dev/null checkout -q --detach FETCH_HEAD
python3 "$source_dir/API/docs/deploy.py" "$revision"
'''


PROBE_TEST02_SCRIPT = '''set -euo pipefail
export GIT_TERMINAL_PROMPT=0
revision=$1
[[ "$revision" =~ ^[0-9a-f]{40}$ ]]
test "$(hostname -s)" = v2202607376101477840
test "$(id -u)" = 0
source_dir=$(mktemp -d /root/spinal-test02-probe.XXXXXX)
git -C "$source_dir" init -q
git -C "$source_dir" -c core.hooksPath=/dev/null fetch -q --depth=1 https://github.com/randogelist/workflows-paradise.git "$revision"
test "$(git -C "$source_dir" rev-parse FETCH_HEAD)" = "$revision"
git -C "$source_dir" -c core.hooksPath=/dev/null checkout -q --detach FETCH_HEAD
python3 "$source_dir/API/Docker_adapter/root_admin/probe_lean.py" "$revision"
'''


TEST02_DIAGNOSE_SCRIPT = r'''set -euo pipefail
test "$(hostname -s)" = v2202607376101477840
test "$(id -u)" = 0
python3 - "$1" <<'PY_TEST02_DIAGNOSE'
import hashlib,json,pathlib,re,subprocess,sys
revision=sys.argv[1]
if not re.fullmatch(r'[0-9a-f]{40}',revision):raise SystemExit('TEST02_DIAGNOSTIC_PIN_INVALID')
docker=['docker','--host','unix:///var/run/docker.sock']
def run(args):
 return subprocess.run(docker+args,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=15,check=False)
def diagnostics(raw):
 lines=raw.decode('utf-8','replace').splitlines()[-80:]
 result=[]
 for line in lines:
  if line.startswith('TEST02_COMPILER_FAILURE='):
   try:
    value=json.loads(line.split('=',1)[1])
    if (value.get('status')=='FAIL' and value.get('stage') in {'preflight','reuse','serve','startup'} and
        re.fullmatch(r'[A-Z0-9_]{1,80}',value.get('error_code','')) and
        re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,60}',value.get('operation',''))):
     item={key:value[key] for key in ('status','stage','error_code','operation')}
     if type(value.get('errno')) is int:item['errno']=value['errno']
     if item not in result:result.append(item)
   except (ValueError,TypeError):pass
  match=re.fullmatch(r'  File "(/app/(?:compiler|api|shared)\.py)", line ([0-9]{1,6}), in ([A-Za-z_][A-Za-z0-9_]{0,60}|<module>)',line)
  if match:
   item={'path':match[1],'line':int(match[2]),'function':match[3]}
   if item not in result:result.append(item)
  match=re.fullmatch(r'([A-Za-z_][A-Za-z0-9_]*(?:Error|Exception))(?:: (.*))?',line)
  if match:
   item={'exception_type':match[1]}
   message=match[2] or ''
   if re.fullmatch(r'[A-Z0-9_]{1,100}',message):item['error_code']=message
   errno=re.match(r'\[Errno ([0-9]{1,4})\]',message)
   if errno:item['errno']=int(errno[1])
   for path in ['/app/compiler.py','/app/api.py','/app/shared.py','/environment/environment.json','/environment/dependency-lock.json','/run/secrets/compiler_token','/run/secrets/api_token','/data/api.sqlite']:
    if repr(path) in message:item['path']=path
   module=re.fullmatch(r"No module named '([A-Za-z_][A-Za-z0-9_.]{0,80})'",message)
   if module:item['module']=module[1]
   if item not in result:result.append(item)
 return result[-30:]
containers=[]
for service in ('api','compiler'):
 name='spinal-test02-real-v1-'+service+'-1'
 observed=run(['inspect',name])
 item={'service':service,'container':name,'inspect_exit_code':observed.returncode}
 if observed.returncode==0:
  data=json.loads(observed.stdout)[0]
  state=data['State'];labels=data['Config'].get('Labels') or {}
  item.update(state=state['Status'],health=state.get('Health',{}).get('Status','absent'),
   exit_code=state.get('ExitCode'),restart_count=data.get('RestartCount'),image=data.get('Image'),
   state_started_at=state.get('StartedAt'),state_finished_at=state.get('FinishedAt'),
   source_revision=labels.get('io.spinal.source_revision'),user=data['Config'].get('User'),
   read_only=data['HostConfig'].get('ReadonlyRootfs'))
  item['health_checks']=[{'exit_code':check.get('ExitCode'),
   'output_sha256':hashlib.sha256(check.get('Output','').encode()).hexdigest(),
   'diagnostics':diagnostics(check.get('Output','').encode())} for check in state.get('Health',{}).get('Log',[])[-3:]]
  logs=run(['logs','--tail','80',name])
  combined=logs.stdout+logs.stderr
  item.update(logs_exit_code=logs.returncode,log_bytes=len(combined),
   log_sha256=hashlib.sha256(combined).hexdigest(),diagnostics=diagnostics(combined))
 containers.append(item)
value={'schema':'test02-service-diagnostic-v1','status':'PASS','source_revision':revision,
 'read_only':True,'lean_executed':False,'containers':containers,
 'matching_source':all(x.get('source_revision')==revision for x in containers)}
for key,name in [('environment_manifest_bytes','environment.json'),('dependency_lock_bytes','dependency-lock.json')]:
 try:value[key]=(pathlib.Path('/opt/spinal-test02/environments')/revision/name).stat().st_size
 except OSError:pass
print('TEST02_SERVICE_DIAGNOSTIC='+json.dumps(value,sort_keys=True))
PY_TEST02_DIAGNOSE
'''


TEST02_TIMING_SCRIPT = r'''set -euo pipefail
test "$(hostname -s)" = v2202607376101477840
test "$(id -u)" = 0
python3 - "$1" <<'PY_TEST02_TIMINGS'
import datetime,hashlib,json,pathlib,sqlite3,subprocess,sys
provider='410c42874f5190621c570fe61872ce01f97b6afa'
registration='e2b788eb-8f07-4827-8720-0215613c8c03'
attempt='f10958ec-ea54-45d1-8555-33e669b17e10'
if sys.argv[1]!=provider:raise SystemExit('TEST02_TIMING_PIN_MISMATCH')
root=pathlib.Path('/opt/spinal-test02')
def database(path):
 connection=sqlite3.connect('file:'+str(path)+'?mode=ro',uri=True,timeout=10)
 connection.row_factory=sqlite3.Row
 connection.execute('PRAGMA query_only=ON')
 return connection
def rows(connection,query,args=()):return [dict(row) for row in connection.execute(query,args).fetchall()]
def sha(path):
 digest=hashlib.sha256()
 with path.open('rb') as stream:
  for block in iter(lambda:stream.read(1024*1024),b''):digest.update(block)
 return digest.hexdigest()
with database(root/'api-data/api.sqlite') as db:
 db.execute('BEGIN')
 run=db.execute('SELECT registration_id,state,created_at,data_json FROM runs WHERE registration_id=?',(registration,)).fetchone()
 if not run:raise SystemExit('TEST02_TIMING_REGISTRATION_MISSING')
 data=json.loads(run['data_json'])
 if data.get('publication',{}).get('provider_commit')!=provider:raise SystemExit('TEST02_TIMING_REGISTRATION_PIN_MISMATCH')
 attempts=rows(db,'SELECT source_revision,attempt_id,created_at,state,outcome FROM attempts WHERE registration_id=? ORDER BY source_revision LIMIT 100',(registration,))
 if len(attempts)!=12 or attempts[-1]['attempt_id']!=attempt or attempts[-1]['outcome']!='PASS':raise SystemExit('TEST02_TIMING_ATTEMPTS_MISMATCH')
 events=rows(db,'SELECT sequence,event,attempt_id,request_id,observed_at FROM events WHERE registration_id=? ORDER BY sequence LIMIT 4097',(registration,))
 if len(events)>4096:raise SystemExit('TEST02_TIMING_EVENTS_LIMIT')
 registration_row={key:run[key] for key in ('registration_id','state','created_at')}
 db.rollback()
reports=[]
transcript=[]
for suffix,kind in [('.test02.json','happy'),('.faults.json','faults'),('.test02.json.history.json','history')]:
 path=root/'reports'/(provider+suffix)
 if path.stat().st_size>10*1024*1024:raise SystemExit('TEST02_TIMING_REPORT_LIMIT')
 report=json.loads(path.read_text())
 if report.get('source_revision')!=provider:raise SystemExit('TEST02_TIMING_REPORT_PIN_MISMATCH')
 if kind in {'happy','history'} and report.get('registration_id')!=registration:raise SystemExit('TEST02_TIMING_REPORT_REGISTRATION_MISMATCH')
 reports.append({'kind':kind,'status':report.get('status'),'started_at':report.get('started_at'),
  'finished_at':report.get('finished_at'),'file_sha256':sha(path)})
 if kind=='happy':
  transcript=[{key:item[key] for key in ('sequence','phase','observed_at') if key in item}
   for item in report.get('transcript',[])[:256] if isinstance(item,dict)]
with database(pathlib.Path('/var/lib/spinal-lab-admin/jobs.sqlite')) as db:
 jobs=rows(db,'SELECT request_id,submitted_at,started_at,finished_at,state,exit_code FROM jobs WHERE request_id IN (?,?) ORDER BY request_id',
  ('ROOT-ADMIN-DEPLOY-20261126-11','ROOT-ADMIN-DEPLOY-20261126-12'))
containers=[]
for service,name in [('api','spinal-test02-real-v1-api-1'),('compiler','spinal-test02-real-v1-compiler-1'),
 ('binary-store','spinal-system-dummy-v1-binary-store-1')]:
 result=subprocess.run(['docker','--host','unix:///var/run/docker.sock','inspect',name],
  stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=10,check=True)
 value=json.loads(result.stdout)[0]
 label=value['Config'].get('Labels',{}).get('io.spinal.source_revision')
 containers.append({'service':service,'image':value['Image'],'source_revision':label,
  'state':value['State']['Status'],'health':value['State'].get('Health',{}).get('Status')})
files=[]
for kind,path in [('policy',root/'secrets/test02_policy'),('environment',root/'environments'/provider/'environment.json'),
 ('dependency_lock',root/'environments'/provider/'dependency-lock.json'),('compose',root/'releases'/provider/'compose.yaml')]:
 files.append({'kind':kind,'file_sha256':sha(path),'size_bytes':path.stat().st_size})
print('TEST02_TIMING_OBSERVATION='+json.dumps({'schema':'test02-timing-observation-v1','status':'PASS',
 'source_revision':provider,'registration_id':registration,'final_attempt_id':attempt,
 'observed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'read_only':True,'lean_executed':False,
 'api_requests_sent':False,'runtime_mutated':False,'registration':registration_row,'attempts':attempts,
 'events':events,'reports':reports,'transcript':transcript,'root_jobs':jobs,'containers':containers,'files':files},sort_keys=True))
PY_TEST02_TIMINGS
'''


TEST02_DEPLOY_SCRIPT = '''set -euo pipefail
export GIT_TERMINAL_PROMPT=0
revision=$1
testboke_revision=$2
[[ "$revision" =~ ^[0-9a-f]{40}$ ]]
[[ "$testboke_revision" =~ ^[0-9a-f]{40}$ ]]
test "$(hostname -s)" = v2202607376101477840
test "$(id -u)" = 0
source_dir=$(mktemp -d /root/spinal-test02-provider.XXXXXX)
git -C "$source_dir" init -q
git -C "$source_dir" -c core.hooksPath=/dev/null fetch -q --depth=1 https://github.com/randogelist/workflows-paradise.git "$revision"
test "$(git -C "$source_dir" rev-parse FETCH_HEAD)" = "$revision"
git -C "$source_dir" -c core.hooksPath=/dev/null checkout -q --detach FETCH_HEAD
testboke_dir=$(mktemp -d /root/spinal-test02-client.XXXXXX)
git -C "$testboke_dir" init -q
git -C "$testboke_dir" -c core.hooksPath=/dev/null fetch -q --depth=1 https://github.com/randogelist/Testboke.git "$testboke_revision"
test "$(git -C "$testboke_dir" rev-parse FETCH_HEAD)" = "$testboke_revision"
git -C "$testboke_dir" -c core.hooksPath=/dev/null checkout -q --detach FETCH_HEAD
python3 - "$testboke_dir/testcase02.json" "$revision" <<'PY_TEST02_PIN'
import json,pathlib,sys
value=json.loads(pathlib.Path(sys.argv[1]).read_text())
if value.get('provider_commit')!=sys.argv[2] or value.get('execution_enabled') is not True:
 raise SystemExit('TEST02_PROVIDER_PIN_OR_EXECUTION_POLICY_MISMATCH')
PY_TEST02_PIN
export TEST02_BASE_COMMIT="$testboke_revision"
export TEST02_PROVIDER_COMMIT="$revision"
export TEST02_CLIENT_DIR="$testboke_dir"
bash "$source_dir/API/Docker_adapter/lean_lab/deploy.sh"
'''

TEST02_RUN_SCRIPT = '''set -euo pipefail
export GIT_TERMINAL_PROMPT=0
revision=$1
testboke_revision=$2
[[ "$revision" =~ ^[0-9a-f]{40}$ ]]
[[ "$testboke_revision" =~ ^[0-9a-f]{40}$ ]]
test "$(hostname -s)" = v2202607376101477840
test "$(id -u)" = 0
source_dir=$(mktemp -d /root/spinal-test02-provider.XXXXXX)
git -C "$source_dir" init -q
git -C "$source_dir" -c core.hooksPath=/dev/null fetch -q --depth=1 https://github.com/randogelist/workflows-paradise.git "$revision"
test "$(git -C "$source_dir" rev-parse FETCH_HEAD)" = "$revision"
git -C "$source_dir" -c core.hooksPath=/dev/null checkout -q --detach FETCH_HEAD
testboke_dir=$(mktemp -d /root/spinal-test02-client.XXXXXX)
git -C "$testboke_dir" init -q
git -C "$testboke_dir" -c core.hooksPath=/dev/null fetch -q --depth=1 https://github.com/randogelist/Testboke.git "$testboke_revision"
test "$(git -C "$testboke_dir" rev-parse FETCH_HEAD)" = "$testboke_revision"
git -C "$testboke_dir" -c core.hooksPath=/dev/null checkout -q --detach FETCH_HEAD
python3 - "$testboke_dir/testcase02.json" "$revision" <<'PY_TEST02_PIN'
import json,pathlib,sys
value=json.loads(pathlib.Path(sys.argv[1]).read_text())
if value.get('provider_commit')!=sys.argv[2] or value.get('execution_enabled') is not True:
 raise SystemExit('TEST02_PROVIDER_PIN_OR_EXECUTION_POLICY_MISMATCH')
PY_TEST02_PIN
export TEST02_BASE_COMMIT="$testboke_revision"
export TEST02_PROVIDER_COMMIT="$revision"
export TEST02_CLIENT_DIR="$testboke_dir"
export API_TOKEN_FILE=/opt/spinal-test02/secrets/api_token
export TEST02_REPORT_PATH="/opt/spinal-test02/reports/$revision.test02.json"
python3 "$testboke_dir/client/test02.py"
export TEST02_FAULT_REPORT_PATH="/opt/spinal-test02/reports/$revision.faults.json"
python3 - "$TEST02_REPORT_PATH" "$source_dir/API/Docker_adapter/lean_lab/test_faults.py" <<'PY_TEST02_FAULTS'
import json,os,pathlib,re,subprocess,sys
value=json.loads(pathlib.Path(sys.argv[1]).read_text())
lock=value.get('success_lock', {})
attempt=(lock.get('binding') or lock.get('common_binding') or {}).get('attempt_id','')
if value.get('status')!='PASS' or not re.fullmatch(r'[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}',attempt):
 raise SystemExit('TEST02_HAPPY_SEED_NOT_VERIFIED')
seed=pathlib.Path('/opt/spinal-test02/delivery')/attempt
raise SystemExit(subprocess.call(['/usr/bin/python3',sys.argv[2],'--seed-job',str(seed/'job.json'),'--reuse-receipt',str(seed/'reuse.json'),'--negative-audits',str(pathlib.Path('/opt/spinal-test02/reports')/os.environ['TEST02_PROVIDER_COMMIT']/'preflight/negative-audits.json')]))
PY_TEST02_FAULTS
docker --host unix:///var/run/docker.sock restart spinal-test02-real-v1-api-1 >/dev/null
systemctl restart spinal-test02-delivery.service
python3 - <<'PY_TEST02_RESTART'
import datetime,json,os,pathlib,subprocess,time,urllib.request
opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
for attempt in range(120):
 try:
  with opener.open('http://127.0.0.1:19450/healthz',timeout=2) as response:
   health=json.loads(response.read(8192))
  status=subprocess.check_output(['docker','--host','unix:///var/run/docker.sock','inspect','--format','{{.State.Health.Status}}','spinal-test02-real-v1-api-1'],text=True).strip()
  delivery=json.loads(pathlib.Path('/opt/spinal-test02/delivery/health.json').read_text())
  pid=int(subprocess.check_output(['systemctl','show','spinal-test02-delivery.service','-p','MainPID','--value'],text=True).strip())
  active=subprocess.run(['systemctl','is-active','--quiet','spinal-test02-delivery.service'],check=False).returncode==0
  age=(datetime.datetime.now(datetime.timezone.utc)-datetime.datetime.fromisoformat(delivery['observed_at'])).total_seconds()
  if (health.get('status')=='ok' and health.get('service')=='test02-api' and status=='healthy' and
      health.get('provider_commit')==os.environ['TEST02_PROVIDER_COMMIT'] and
      delivery.get('status')=='ok' and delivery.get('service')=='test02-delivery' and
      delivery.get('provider_commit')==os.environ['TEST02_PROVIDER_COMMIT'] and
      delivery.get('api_authenticated') is True and active and pid>0 and delivery.get('pid')==pid and 0<=age<10):
   break
 except Exception:
  pass
 time.sleep(0.25)
else:raise SystemExit('TEST02_RESTART_HEALTH_NOT_ESTABLISHED')
print('TEST02_RESTART_VERIFICATION='+json.dumps({'status':'PASS','source_revision':os.environ['TEST02_PROVIDER_COMMIT'],
 'testboke_base_commit':os.environ['TEST02_BASE_COMMIT'],'api_healthy':True,'delivery_healthy':True,'api_authenticated':True}))
PY_TEST02_RESTART
python3 "$testboke_dir/client/test02.py" --verify-history "$TEST02_REPORT_PATH"
'''


TEST03_SETUP_SCRIPT = r'''set -euo pipefail
export GIT_TERMINAL_PROMPT=0
revision=$1
testboke_revision=$2
[[ "$revision" =~ ^[0-9a-f]{40}$ ]]
[[ "$testboke_revision" =~ ^[0-9a-f]{40}$ ]]
test "$(hostname -s)" = v2202607376101477840
test "$(id -u)" = 0
source_dir=$(mktemp -d /root/spinal-test03-provider.XXXXXX)
git -C "$source_dir" init -q
git -C "$source_dir" -c core.hooksPath=/dev/null fetch -q --depth=1 https://github.com/randogelist/workflows-paradise.git "$revision"
test "$(git -C "$source_dir" rev-parse FETCH_HEAD)" = "$revision"
git -C "$source_dir" -c core.hooksPath=/dev/null checkout -q --detach FETCH_HEAD
testboke_dir=$(mktemp -d /root/spinal-test03-client.XXXXXX)
git -C "$testboke_dir" init -q
git -C "$testboke_dir" -c core.hooksPath=/dev/null fetch -q --depth=1 https://github.com/randogelist/Testboke.git "$testboke_revision"
test "$(git -C "$testboke_dir" rev-parse FETCH_HEAD)" = "$testboke_revision"
git -C "$testboke_dir" -c core.hooksPath=/dev/null checkout -q --detach FETCH_HEAD
python3 - "$testboke_dir/testcase03.json" "$revision" <<'PY_TEST03_PIN'
import json,pathlib,sys
value=json.loads(pathlib.Path(sys.argv[1]).read_text())
if value.get('provider_commit')!=sys.argv[2] or value.get('execution_enabled') is not False:
 raise SystemExit('TEST03_PROVIDER_PIN_OR_SETUP_POLICY_MISMATCH')
PY_TEST03_PIN
export TEST03_PROVIDER_COMMIT="$revision"
export TEST03_CLIENT_DIR="$testboke_dir"
export TEST03_CONSUMER_COMMIT="$testboke_revision"
export TEST03_REPORT_PATH="/opt/spinal-test03/reports/$revision.registration.json"
bash "$source_dir/API/Docker_adapter/parallel_lab/deploy.sh"
python3 "$testboke_dir/client/test03_setup.py"
'''


TEST03_EXECUTION_PROBE_SCRIPT = r'''set -euo pipefail
export GIT_TERMINAL_PROMPT=0
revision=$1
testboke_revision=$2
[[ "$revision" =~ ^[0-9a-f]{40}$ ]]
[[ "$testboke_revision" =~ ^[0-9a-f]{40}$ ]]
test "$(hostname -s)" = v2202607376101477840
test "$(id -u)" = 0
source_dir=$(mktemp -d /root/spinal-test03-execution-provider.XXXXXX)
git -C "$source_dir" init -q
git -C "$source_dir" -c core.hooksPath=/dev/null fetch -q --depth=1 https://github.com/randogelist/workflows-paradise.git "$revision"
test "$(git -C "$source_dir" rev-parse FETCH_HEAD)" = "$revision"
git -C "$source_dir" -c core.hooksPath=/dev/null checkout -q --detach FETCH_HEAD
testboke_dir=$(mktemp -d /root/spinal-test03-execution-client.XXXXXX)
git -C "$testboke_dir" init -q
git -C "$testboke_dir" -c core.hooksPath=/dev/null fetch -q --depth=1 https://github.com/randogelist/Testboke.git "$testboke_revision"
test "$(git -C "$testboke_dir" rev-parse FETCH_HEAD)" = "$testboke_revision"
git -C "$testboke_dir" -c core.hooksPath=/dev/null checkout -q --detach FETCH_HEAD
python3 - "$testboke_dir/testcase03-execution.json" "$revision" <<'PY_TEST03_EXECUTION_PIN'
import json,pathlib,sys
value=json.loads(pathlib.Path(sys.argv[1]).read_text())
if (value.get('provider_commit')!=sys.argv[2] or value.get('execution_enabled') is not True or
 value.get('profile')!='TEST03_PARALLEL_EXECUTION_V1' or value.get('run_id')!='TEST03-RUN-20261126-01'):
 raise SystemExit('TEST03_EXECUTION_PIN_OR_POLICY_MISMATCH')
PY_TEST03_EXECUTION_PIN
export TEST03_PROVIDER_COMMIT="$revision"
export TEST03_CLIENT_DIR="$testboke_dir"
export TEST03_CONSUMER_COMMIT="$testboke_revision"
export TEST03_RUN_ID=TEST03-RUN-20261126-01
export TEST03_REPORT_PATH="/opt/spinal-test03/executions/$TEST03_RUN_ID/reports/e2e.json"
export TEST03_PHASE=probe
bash "$source_dir/API/Docker_adapter/parallel_run/deploy.sh"
'''

TEST03_EXECUTION_DEPLOY_SCRIPT = r'''set -euo pipefail
export GIT_TERMINAL_PROMPT=0
revision=$1
testboke_revision=$2
[[ "$revision" =~ ^[0-9a-f]{40}$ ]]
[[ "$testboke_revision" =~ ^[0-9a-f]{40}$ ]]
test "$(hostname -s)" = v2202607376101477840
test "$(id -u)" = 0
source_dir=$(mktemp -d /root/spinal-test03-execution-provider.XXXXXX)
git -C "$source_dir" init -q
git -C "$source_dir" -c core.hooksPath=/dev/null fetch -q --depth=1 https://github.com/randogelist/workflows-paradise.git "$revision"
test "$(git -C "$source_dir" rev-parse FETCH_HEAD)" = "$revision"
git -C "$source_dir" -c core.hooksPath=/dev/null checkout -q --detach FETCH_HEAD
testboke_dir=$(mktemp -d /root/spinal-test03-execution-client.XXXXXX)
git -C "$testboke_dir" init -q
git -C "$testboke_dir" -c core.hooksPath=/dev/null fetch -q --depth=1 https://github.com/randogelist/Testboke.git "$testboke_revision"
test "$(git -C "$testboke_dir" rev-parse FETCH_HEAD)" = "$testboke_revision"
git -C "$testboke_dir" -c core.hooksPath=/dev/null checkout -q --detach FETCH_HEAD
python3 - "$testboke_dir/testcase03-execution.json" "$revision" <<'PY_TEST03_EXECUTION_PIN'
import json,pathlib,sys
value=json.loads(pathlib.Path(sys.argv[1]).read_text())
if (value.get('provider_commit')!=sys.argv[2] or value.get('execution_enabled') is not True or
 value.get('profile')!='TEST03_PARALLEL_EXECUTION_V1' or value.get('run_id')!='TEST03-RUN-20261126-01'):
 raise SystemExit('TEST03_EXECUTION_PIN_OR_POLICY_MISMATCH')
PY_TEST03_EXECUTION_PIN
export TEST03_PROVIDER_COMMIT="$revision"
export TEST03_CLIENT_DIR="$testboke_dir"
export TEST03_CONSUMER_COMMIT="$testboke_revision"
export TEST03_RUN_ID=TEST03-RUN-20261126-01
export TEST03_REPORT_PATH="/opt/spinal-test03/executions/$TEST03_RUN_ID/reports/e2e.json"
export TEST03_PHASE=deploy
bash "$source_dir/API/Docker_adapter/parallel_run/deploy.sh"
'''

TEST03_E2E_SCRIPT = r'''set -euo pipefail
export GIT_TERMINAL_PROMPT=0
revision=$1
testboke_revision=$2
[[ "$revision" =~ ^[0-9a-f]{40}$ ]]
[[ "$testboke_revision" =~ ^[0-9a-f]{40}$ ]]
test "$(hostname -s)" = v2202607376101477840
test "$(id -u)" = 0
source_dir=$(mktemp -d /root/spinal-test03-execution-provider.XXXXXX)
git -C "$source_dir" init -q
git -C "$source_dir" -c core.hooksPath=/dev/null fetch -q --depth=1 https://github.com/randogelist/workflows-paradise.git "$revision"
test "$(git -C "$source_dir" rev-parse FETCH_HEAD)" = "$revision"
git -C "$source_dir" -c core.hooksPath=/dev/null checkout -q --detach FETCH_HEAD
testboke_dir=$(mktemp -d /root/spinal-test03-execution-client.XXXXXX)
git -C "$testboke_dir" init -q
git -C "$testboke_dir" -c core.hooksPath=/dev/null fetch -q --depth=1 https://github.com/randogelist/Testboke.git "$testboke_revision"
test "$(git -C "$testboke_dir" rev-parse FETCH_HEAD)" = "$testboke_revision"
git -C "$testboke_dir" -c core.hooksPath=/dev/null checkout -q --detach FETCH_HEAD
python3 - "$testboke_dir/testcase03-execution.json" "$revision" <<'PY_TEST03_EXECUTION_PIN'
import json,pathlib,sys
value=json.loads(pathlib.Path(sys.argv[1]).read_text())
if (value.get('provider_commit')!=sys.argv[2] or value.get('execution_enabled') is not True or
 value.get('profile')!='TEST03_PARALLEL_EXECUTION_V1' or value.get('run_id')!='TEST03-RUN-20261126-01'):
 raise SystemExit('TEST03_EXECUTION_PIN_OR_POLICY_MISMATCH')
PY_TEST03_EXECUTION_PIN
export TEST03_PROVIDER_COMMIT="$revision"
export TEST03_CLIENT_DIR="$testboke_dir"
export TEST03_CONSUMER_COMMIT="$testboke_revision"
export TEST03_RUN_ID=TEST03-RUN-20261126-01
export TEST03_REPORT_PATH="/opt/spinal-test03/executions/$TEST03_RUN_ID/reports/e2e.json"
memory_observation=$(mktemp /root/spinal-test03-memory.XXXXXX)
python3 - "$memory_observation" <<'PY_TEST03_MEMORY_BEFORE'
import datetime,json,pathlib,re,subprocess,sys
path=subprocess.check_output(['systemctl','show','spinal-test03.slice','--property=ControlGroup','--value'],text=True).strip()
if not re.fullmatch(r'/(?:[A-Za-z0-9_.-]+/)*spinal-test03\.slice',path) or '..' in path.split('/'):
 raise SystemExit('TEST03_MEMORY_CONTROL_GROUP_INVALID')
group=pathlib.Path('/sys/fs/cgroup'+path)
limit=int((group/'memory.max').read_text().strip())
if limit!=12884901888:raise SystemExit('TEST03_MEMORY_PARENT_LIMIT_MISMATCH')
events=dict(line.split() for line in (group/'memory.events').read_text().splitlines())
if not {'oom','oom_kill','oom_group_kill'}<=set(events):raise SystemExit('TEST03_MEMORY_COUNTERS_MISSING')
value={'control_group':path,'parent_memory_limit_bytes':limit,
 'observed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),
 'memory_events':{key:int(events[key]) for key in ['oom','oom_kill','oom_group_kill']}}
pathlib.Path(sys.argv[1]).write_text(json.dumps(value,sort_keys=True))
PY_TEST03_MEMORY_BEFORE
function test03_memory_finish() {
 original_exit=$?
 trap - EXIT
 set +e
 python3 - "$memory_observation" "$original_exit" <<'PY_TEST03_MEMORY_AFTER'
import datetime,json,os,pathlib,re,subprocess,sys
value={'schema':'test03-execution-memory-v1','test_id':'TEST03-SIX-WORKER-BINARY-E2E',
 'status':'FAIL','source_revision':os.environ['TEST03_PROVIDER_COMMIT'],
 'testboke_revision':os.environ['TEST03_CONSUMER_COMMIT'],'run_id':os.environ['TEST03_RUN_ID'],
 'resource_slice':'spinal-test03.slice','client_exit_code':int(sys.argv[2]),
 'scope':'Observed hierarchical parent cgroup memory events across the E2E client execution'}
try:
 before=json.loads(pathlib.Path(sys.argv[1]).read_text())
 path=subprocess.check_output(['systemctl','show','spinal-test03.slice','--property=ControlGroup','--value'],text=True).strip()
 if path!=before['control_group']:raise ValueError('CONTROL_GROUP_CHANGED')
 group=pathlib.Path('/sys/fs/cgroup'+path)
 limit=int((group/'memory.max').read_text().strip())
 if limit!=12884901888 or limit!=before['parent_memory_limit_bytes']:raise ValueError('PARENT_LIMIT_CHANGED')
 events=dict(line.split() for line in (group/'memory.events').read_text().splitlines())
 if not {'oom','oom_kill','oom_group_kill'}<=set(events):raise ValueError('MEMORY_COUNTERS_MISSING')
 after={key:int(events[key]) for key in ['oom','oom_kill','oom_group_kill']}
 delta={key:after[key]-before['memory_events'][key] for key in after}
 value.update(control_group=path,parent_memory_limit_bytes=limit,started_at=before['observed_at'],
  finished_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),before=before['memory_events'],after=after,delta=delta,
  no_oom_delta=all(number==0 for number in delta.values()))
 if any(number<0 for number in delta.values()):raise ValueError('MEMORY_COUNTER_RESET')
 value['status']='PASS'
except Exception as error:
 value['failure_code']=type(error).__name__.upper()
print('TEST03_EXECUTION_MEMORY='+json.dumps(value,sort_keys=True),flush=True)
PY_TEST03_MEMORY_AFTER
 observer_exit=$?
 rm -f -- "$memory_observation"
 if [ "$observer_exit" -ne 0 ]; then
  printf '%s\n' 'TEST03_MEMORY_OBSERVER_FAILED'
 fi
 exit "$original_exit"
}
trap test03_memory_finish EXIT
python3 "$testboke_dir/client/test03.py"
'''


TEST03_DIAGNOSTIC_SCRIPT = r'''set -euo pipefail
test "$(hostname -s)" = v2202607376101477840
test "$(id -u)" = 0
python3 - "$1" "$2" <<'PY_TEST03_DIAGNOSTIC'
import hashlib,json,os,pathlib,re,stat,sys
provider,consumer=sys.argv[1:]
if not all(re.fullmatch(r'[0-9a-f]{40}',item) for item in (provider,consumer)):
 raise SystemExit('TEST03_DIAGNOSTIC_PINS_REQUIRED')
run_id='TEST03-RUN-20261126-01'
root=pathlib.Path('/opt/spinal-test03/executions')/run_id/'reports/resource-probe'
if root.is_symlink() or root.resolve()!=root:raise SystemExit('TEST03_DIAGNOSTIC_PATH_INVALID')
def read(path,limit=262144):
 descriptor=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
 with os.fdopen(descriptor,'rb') as stream:
  info=os.fstat(stream.fileno())
  if not stat.S_ISREG(info.st_mode) or info.st_size>limit:raise SystemExit('TEST03_DIAGNOSTIC_FILE_INVALID')
  return stream.read(limit+1)
def document(path,limit=262144):return json.loads(read(path,limit))
def bounded(lines):
 lines=[str(line).replace('\r','') for line in lines][-15:]
 lines=[line.encode('utf-8')[-4096:].decode('utf-8','ignore') for line in lines]
 while len('\n'.join(lines).encode('utf-8'))>4096:lines.pop(0)
 return lines
def tail(path):
 if not path.exists():return {'present':False,'tail':[]}
 descriptor=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
 with os.fdopen(descriptor,'rb') as stream:
  info=os.fstat(stream.fileno())
  if not stat.S_ISREG(info.st_mode):raise SystemExit('TEST03_DIAGNOSTIC_LOG_INVALID')
  stream.seek(max(0,info.st_size-4096));raw=stream.read(4096)
 return {'present':True,'size_bytes':info.st_size,'tail':bounded(raw.decode('utf-8','replace').splitlines())}
report=document(root/'resource-probe.json')
if report.get('schema')!='test03-resource-probe-v1' or report.get('source_revision')!=provider:
 raise SystemExit('TEST03_DIAGNOSTIC_REPORT_PIN_MISMATCH')
image=report.get('image_digest')
if not isinstance(image,str) or not re.fullmatch(r'sha256:[0-9a-f]{64}',image):
 raise SystemExit('TEST03_DIAGNOSTIC_IMAGE_INVALID')
candidates=[]
for path in root.iterdir():
 if not re.fullmatch(r'attempt-[0-9a-f]{32}',path.name) or path.is_symlink() or not path.is_dir():continue
 environment=document(path/'environment/environment.json',2097152)
 if environment.get('image_digest')==image:candidates.append((path.stat().st_mtime_ns,path))
if not candidates or len(candidates)>100:raise SystemExit('TEST03_DIAGNOSTIC_ATTEMPT_MISSING_OR_LIMIT')
attempt=max(candidates,key=lambda item:item[0])[1]
receipt_path=attempt/'preflight/reference-probe.json'
reference={'present':False}
if receipt_path.exists():
 receipt=document(receipt_path,1048576)
 payload={key:item for key,item in receipt.items() if key!='receipt_sha256'}
 expected='sha256:'+hashlib.sha256(json.dumps(payload,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
 reference={'present':True,'receipt_hash_verified':receipt.get('receipt_sha256')==expected,
  'receipt_sha256':receipt.get('receipt_sha256'),'compiler_id':receipt.get('compiler_id'),
  'exit_code':receipt.get('exit_code'),'outcome':receipt.get('outcome'),'audit_status':(receipt.get('audit') or {}).get('status'),
  'timed_out':receipt.get('timed_out'),'lean_executed':receipt.get('lean_executed'),
  'tail':bounded(receipt.get('tail') or [])}
selected={key:report[key] for key in ['status','image_digest','container_exit_code','oom_killed',
 'memory_limit_bytes','memory_swap_limit_bytes','tmpfs_limit_bytes','lean_heap_limit_mib','parent_memory_limit_bytes',
 'container_limits_verified','resource_peak','failure_code','elapsed_ms','container_elapsed_ms','lean_executed'] if key in report}
host_memory={}
for line in pathlib.Path('/proc/meminfo').read_text().splitlines():
 key,_,value=line.partition(':')
 if key in {'MemTotal','MemAvailable','SwapTotal','SwapFree'}:host_memory[key+'_kib']=int(value.split()[0])
cgroup={}
group=pathlib.Path('/sys/fs/cgroup/spinal-test03.slice')
if group.is_dir():
 for name in ['memory.current','memory.stat','memory.events']:
  try:
   content=(group/name).read_text()
   if name=='memory.current':cgroup['current_bytes']=int(content.strip())
   else:
    wanted={'anon','file','inactive_file'} if name=='memory.stat' else {'oom','oom_kill','oom_group_kill'}
    cgroup['memory_stat' if name=='memory.stat' else 'memory_events']={key:int(value) for key,value in
     (line.split() for line in content.splitlines()) if key in wanted}
  except OSError:pass
print('TEST03_EXECUTION_DIAGNOSTIC='+json.dumps({'schema':'test03-execution-diagnostic-v1','status':'PASS',
 'source_revision':provider,'testboke_revision':consumer,'run_id':run_id,'read_only':True,
 'new_lean_execution':False,'runtime_mutated':False,'attempt_name':attempt.name,'report':selected,'reference':reference,
 'host_memory':host_memory,'cgroup':cgroup,
 'stdout':tail(attempt/'container.stdout.log'),'stderr':tail(attempt/'container.stderr.log')},sort_keys=True))
PY_TEST03_DIAGNOSTIC
'''


FEED_CONTRACT_SCRIPT = r'''set -euo pipefail
export GIT_TERMINAL_PROMPT=0
revision=$1
[[ "$revision" =~ ^[0-9a-f]{40}$ ]]
test "$(hostname -s)" = v2202607376101477840
test "$(id -u)" = 0
source_dir=$(mktemp -d /root/spinal-feed-contract.XXXXXX)
git -C "$source_dir" init -q
git -C "$source_dir" -c core.hooksPath=/dev/null fetch -q --depth=1 https://github.com/randogelist/workflows-paradise.git "$revision"
test "$(git -C "$source_dir" rev-parse FETCH_HEAD)" = "$revision"
git -C "$source_dir" -c core.hooksPath=/dev/null checkout -q --detach FETCH_HEAD
python3 "$source_dir/API/Docker_adapter/parallel_run/test_feed_contract.py" --provider "$revision"
'''


class Obstruction(Exception):
    """Fixed public diagnostic code, never raw server or subprocess text."""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')


def unique_object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise Obstruction('DUPLICATE_JSON_FIELD')
        value[key] = item
    return value


def require(condition, code):
    if not condition:
        raise Obstruction(code)


def request_file():
    path = Path(__file__).with_name('request.json')
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(descriptor, 'rb') as stream:
        require(stat.S_ISREG(os.fstat(stream.fileno()).st_mode), 'REQUEST_NOT_REGULAR')
        raw = stream.read(4097)
    require(len(raw) <= 4096, 'REQUEST_TOO_LARGE')
    value = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_object)
    required = {'schema', 'request_id', 'enabled', 'operation', 'source_revision'}
    require(isinstance(value, dict) and required <= set(value) and
            not set(value) - required - {'observe_only', 'testboke_revision'}, 'REQUEST_SHAPE')
    require(value['schema'] == 'user-root-admin-request-v1' and
            value['operation'] in {'DEPLOY_DUMMY_LAB', 'RUN_TESTBOKE_E2E', 'PROBE_TEST02_ENVIRONMENT', 'DIAGNOSE_TEST02_LAB', 'OBSERVE_TEST02_TIMINGS', 'DEPLOY_TEST02_LAB', 'RUN_TEST02_E2E', 'DEPLOY_TEST03_SETUP', 'PROBE_TEST03_EXECUTION', 'DEPLOY_TEST03_EXECUTION', 'RUN_TEST03_E2E', 'DIAGNOSE_TEST03_EXECUTION', 'CHECK_FEED_CONTRACT', 'PROBE_API_DOCS', 'DEPLOY_API_DOCS', PILOT_OPERATION} and type(value['enabled']) is bool,
            'REQUEST_PROFILE')
    require(type(value.get('observe_only', False)) is bool, 'REQUEST_OBSERVATION_FLAG')
    require(isinstance(value['request_id'], str) and
            re.fullmatch(r'ROOT-ADMIN-DEPLOY-[0-9]{8}-[0-9]{2}', value['request_id']), 'REQUEST_ID')
    revision = value['source_revision']
    require((revision is None and not value['enabled']) or
            (isinstance(revision, str) and HEX40.fullmatch(revision)), 'EXACT_SOURCE_REVISION_REQUIRED')
    if value['operation'] in {'RUN_TESTBOKE_E2E', 'DEPLOY_TEST02_LAB', 'RUN_TEST02_E2E', 'DEPLOY_TEST03_SETUP', 'PROBE_TEST03_EXECUTION', 'DEPLOY_TEST03_EXECUTION', 'RUN_TEST03_E2E', 'DIAGNOSE_TEST03_EXECUTION'}:
        require(isinstance(value.get('testboke_revision'), str) and
                HEX40.fullmatch(value['testboke_revision']), 'EXACT_TESTBOKE_REVISION_REQUIRED')
    else:
        require('testboke_revision' not in value, 'UNEXPECTED_TESTBOKE_REVISION')
    return value, hashlib.sha256(raw).hexdigest()


def read_token():
    parent = TOKEN_FILE.parent.lstat()
    expected_group = pwd.getpwnam('spinal-runner').pw_gid
    require(stat.S_ISDIR(parent.st_mode) and parent.st_uid == 0 and
            parent.st_gid == expected_group and not parent.st_mode & 0o027,
            'UNSAFE_ADMIN_CREDENTIAL_DIRECTORY')
    descriptor = os.open(TOKEN_FILE, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(descriptor, 'rb') as stream:
        info = os.fstat(stream.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and
                info.st_gid == expected_group and not info.st_mode & 0o027,
                'UNSAFE_ADMIN_CREDENTIAL_FILE')
        raw = stream.read(4097)
    require(len(raw) <= 4096, 'INVALID_ADMIN_CREDENTIAL')
    raw = raw.strip()
    require(32 <= len(raw) <= 4096 and all(33 <= byte <= 126 for byte in raw),
            'INVALID_ADMIN_CREDENTIAL')
    return raw.decode('ascii')


def read_port():
    parent = PORT_FILE.parent.lstat()
    expected_group = pwd.getpwnam('spinal-runner').pw_gid
    require(stat.S_ISDIR(parent.st_mode) and parent.st_uid == 0 and
            parent.st_gid == expected_group and not parent.st_mode & 0o027,
            'UNSAFE_ADMIN_PORT_DIRECTORY')
    descriptor = os.open(PORT_FILE, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(descriptor, 'rb') as stream:
        info = os.fstat(stream.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and
                info.st_gid == expected_group and not info.st_mode & 0o027,
                'UNSAFE_ADMIN_PORT_FILE')
        raw = stream.read(17)
    require(len(raw) <= 16 and re.fullmatch(rb'[0-9]{5}\n?', raw), 'INVALID_ADMIN_PORT')
    port = int(raw)
    require(19438 <= port <= 19447, 'INVALID_ADMIN_PORT')
    return port


class Client:
    def __init__(self, token, port):
        require(type(port) is int and 19438 <= port <= 19447, 'INVALID_ADMIN_PORT')
        self.token = token
        self.origin = 'http://127.0.0.1:' + str(port)
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())

    def http(self, method, path, body=None, authenticated=True):
        headers = {'Accept': 'application/json'}
        if authenticated:
            headers['Authorization'] = 'Bearer ' + self.token
        raw = None if body is None else canonical(body)
        if raw is not None:
            headers['Content-Type'] = 'application/json'
        request = urllib.request.Request(self.origin + path, data=raw, headers=headers, method=method)
        try:
            response = self.opener.open(request, timeout=5)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            code, raw = response.status, response.read(MAX_RESPONSE + 1)
        require(len(raw) <= MAX_RESPONSE, 'ADMIN_RESPONSE_TOO_LARGE')
        value = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_object)
        require(isinstance(value, dict), 'ADMIN_RESPONSE_SHAPE')
        return code, value

    def submit(self, body):
        expected = {'request_id': body['request_id'],
                    'request_sha256': hashlib.sha256(canonical(body)).hexdigest(), 'state': 'QUEUED'}
        for attempt in range(5):
            try:
                code, value = self.http('POST', '/admin/v1/jobs', body)
                if code == 503 and attempt < 4:
                    time.sleep(1)
                    continue
                require(code == 202, 'ADMIN_SUBMISSION_REJECTED')
                require(value == expected, 'ADMIN_ACCEPTANCE_BINDING_MISMATCH')
                return expected
            except (OSError, urllib.error.URLError):
                if attempt == 4:
                    raise Obstruction('ADMIN_SUBMISSION_UNAVAILABLE') from None
                time.sleep(1)
        raise Obstruction('ADMIN_SUBMISSION_UNAVAILABLE')

    def observe(self, accepted, seconds):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            try:
                code, value = self.http('GET', '/admin/v1/jobs/' + accepted['request_id'])
                if code == 503:
                    time.sleep(1)
                    continue
                require(code == 200, 'ADMIN_JOB_STATUS_UNAVAILABLE')
                require(value.get('request_id') == accepted['request_id'] and
                        value.get('request_sha256') == accepted['request_sha256'] and
                        value.get('state') in STATES, 'ADMIN_JOB_STATUS_BINDING_MISMATCH')
                if value['state'] in {'SUCCEEDED', 'FAILED', 'UNKNOWN'}:
                    require(type(value.get('timed_out')) is bool and
                            type(value.get('output_truncated')) is bool and
                            isinstance(value.get('stdout'), str) and isinstance(value.get('stderr'), str),
                            'ADMIN_JOB_OUTPUT_SHAPE')
                    require(len(value['stdout'].encode('utf-8')) + len(value['stderr'].encode('utf-8')) <=
                            MAX_OUTPUT * 3, 'ADMIN_JOB_OUTPUT_LIMIT')
                    # UTF-8 replacement characters may expand a bounded byte capture.
                    require(value.get('exit_code') is None or type(value['exit_code']) is int,
                            'ADMIN_JOB_EXIT_SHAPE')
                    require(isinstance(value.get('source_revision'), str) and
                            HEX40.fullmatch(value['source_revision']), 'ADMIN_SERVER_REVISION_MISSING')
                    return value
            except (OSError, urllib.error.URLError):
                pass  # Observation retries never submit a second command identity.
            time.sleep(1)
        raise Obstruction('ADMIN_OBSERVATION_DEADLINE_JOB_MAY_STILL_RUN')

    def saved_job(self, accepted):
        """One authenticated read; never submit, resume or replay an execution."""
        code, value = self.http('GET', '/admin/v1/jobs/' + accepted['request_id'])
        require(code == 200, 'ADMIN_JOB_STATUS_UNAVAILABLE')
        require(value.get('request_id') == accepted['request_id'] and
                value.get('request_sha256') == accepted['request_sha256'] and
                value.get('state') in STATES, 'ADMIN_JOB_STATUS_BINDING_MISMATCH')
        require(type(value.get('timed_out')) is bool and type(value.get('output_truncated')) is bool and
                isinstance(value.get('stdout'), str) and isinstance(value.get('stderr'), str),
                'ADMIN_JOB_OUTPUT_SHAPE')
        require(len(value['stdout'].encode('utf-8')) + len(value['stderr'].encode('utf-8')) <= MAX_OUTPUT * 3,
                'ADMIN_JOB_OUTPUT_LIMIT')
        require(value.get('exit_code') is None or type(value['exit_code']) is int, 'ADMIN_JOB_EXIT_SHAPE')
        require(isinstance(value.get('source_revision'), str) and HEX40.fullmatch(value['source_revision']),
                'ADMIN_SERVER_REVISION_MISSING')
        return value


def prime_root_pilot_body(request):
    # Bind the installed handler, bundle and producer to the immutable source commit.
    import subprocess
    root = Path(__file__).resolve().parents[3]
    base = 'API/Docker_adapter/root_admin/'
    pin = request['source_revision']
    artifacts = [base + name for name in ('bitcoin_pilot.py', 'bitcoin_pilot_bundle.b64')]
    # A saved observation authenticates the original native request. Only the transport
    # may have changed since execution; the two files determining its body stay pinned.
    governed = [*artifacts, base + 'relay.py', '.github/workflows/netcup-root-admin.yml']
    if request.get('observe_only', False):
        governed = artifacts
    def git_ok(*args):
        return subprocess.run(['git', '-C', str(root), *args], stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, check=False).returncode == 0
    require(HEX40.fullmatch(pin) and git_ok('merge-base', '--is-ancestor', pin, 'HEAD') and
            all(git_ok('cat-file', '-e', pin + ':' + path) for path in artifacts) and
            git_ok('diff', '--quiet', '--no-ext-diff', pin, 'HEAD', '--', *governed) and
            git_ok('diff', '--quiet', '--no-ext-diff', 'HEAD', '--', *governed),
            'PILOT_SOURCE_BINDING')
    import bitcoin_pilot
    return bitcoin_pilot.body(request)


def accept_prime_root_pilot(result, request, receipt):
    # Preserve only fixed public codes from failures. Backend stdout may hold binary data.
    ok = (result['state'] == 'SUCCEEDED' and result['exit_code'] == 0 and
          result['timed_out'] is False and result['output_truncated'] is False)
    if not ok:
        codes = {'PILOT_BUNDLE_HASH', 'PILOT_HOST', 'PILOT_ID', 'PILOT_INPUT_MEMBER',
                 'PILOT_RESULT_DIRECTORY', 'PILOT_RESULT_FILE', 'PILOT_RESULT_LIMIT',
                 'PILOT_NATIVE_FAILURE_missing_openssl_header', 'PILOT_NATIVE_FAILURE_missing_crypto_link',
                 'PILOT_NATIVE_FAILURE_missing_compiler', 'PILOT_NATIVE_FAILURE_sentinel_or_report_check',
                 'PILOT_NATIVE_FAILURE_subprocess', 'PILOT_RUNTIME_DOCKER_UNAVAILABLE', 'PILOT_RUNTIME_PULL_FAILED',
                 'PILOT_RUNTIME_PULL_TIMEOUT', 'PILOT_RUNTIME_IMAGE_BINDING', 'PILOT_RUNTIME_MISSING_TOOLS',
                 'PILOT_RUNTIME_CONTAINER_FAILED', 'PILOT_RUNTIME_CONTAINER_TIMEOUT', 'PILOT_RUNTIME_HOST',
                 'PILOT_RUNTIME_RECEIPT', 'PILOT_NATIVE_PLATFORM'}
        receipt['diagnostic'] = sorted(codes.intersection(result['stderr'].splitlines()))
        import bitcoin_pilot
        details = bitcoin_pilot.runtime_diagnostic(result)
        if details:
            receipt['runtime_diagnostic'] = details
        raise Obstruction('PILOT_NATIVE_JOB_FAILED')
    import bitcoin_pilot
    try:
        receipt['pilot_receipt'] = bitcoin_pilot.accept(result, request)
    except ValueError as error:
        # The module's validation errors use fixed uppercase tokens.
        code = str(error)
        raise Obstruction(code if re.fullmatch(r'PILOT_[A-Z0-9_]{1,64}', code)
                          else 'PILOT_RECEIPT_INVALID') from None
    receipt['pilot_verified'] = True
    # The artifact step can only run after this exact job and its complete report pass validation.
    if 'GITHUB_OUTPUT' in os.environ:
        with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as stream:
            if request.get('observe_only', False):
                import pack_pilot_release
                if pack_pilot_release.exact_saved_request(request):
                    pack_pilot_release.write_outputs(request, receipt['pilot_receipt'], stream)
                    return
            print('pilot_verified=true', file=stream)


def deployment_body(request):
    if request['operation'] == PILOT_OPERATION:
        return prime_root_pilot_body(request)
    if request['operation'] == 'DEPLOY_API_DOCS':
        return {'request_id': request['request_id'], 'argv': ['/bin/bash', '-c', DEPLOY_API_DOCS_SCRIPT,
                'root-api-docs-deploy', request['source_revision']], 'cwd': '/root', 'timeout_seconds': 300}
    if request['operation'] == 'PROBE_API_DOCS':
        return {'request_id': request['request_id'], 'argv': ['/bin/bash', '-c', PROBE_API_DOCS_SCRIPT,
                'root-api-docs-probe', request['source_revision']], 'cwd': '/root', 'timeout_seconds': 120}
    if request['operation'] == 'CHECK_FEED_CONTRACT':
        return {'request_id': request['request_id'], 'argv': ['/bin/bash', '-c', FEED_CONTRACT_SCRIPT,
                'root-feed-contract', request['source_revision']], 'cwd': '/root', 'timeout_seconds': 120}
    if request['operation'] == 'DIAGNOSE_TEST03_EXECUTION':
        return {'request_id': request['request_id'], 'argv': ['/bin/bash', '-c', TEST03_DIAGNOSTIC_SCRIPT,
                'root-test03-diagnostic', request['source_revision'], request['testboke_revision']],
                'cwd': '/root', 'timeout_seconds': 120}
    if request['operation'] in {'PROBE_TEST03_EXECUTION', 'DEPLOY_TEST03_EXECUTION', 'RUN_TEST03_E2E'}:
        script = {'PROBE_TEST03_EXECUTION': TEST03_EXECUTION_PROBE_SCRIPT,
                  'DEPLOY_TEST03_EXECUTION': TEST03_EXECUTION_DEPLOY_SCRIPT,
                  'RUN_TEST03_E2E': TEST03_E2E_SCRIPT}[request['operation']]
        return {'request_id': request['request_id'], 'argv': ['/bin/bash', '-c', script,
                'root-test03-execution', request['source_revision'], request['testboke_revision']],
                'cwd': '/root', 'timeout_seconds': 600}
    if request['operation'] == 'DEPLOY_TEST03_SETUP':
        return {'request_id': request['request_id'], 'argv': ['/bin/bash', '-c', TEST03_SETUP_SCRIPT,
                'root-test03-setup', request['source_revision'], request['testboke_revision']],
                'cwd': '/root', 'timeout_seconds': 600}
    if request['operation'] == 'OBSERVE_TEST02_TIMINGS':
        require(request['source_revision'] == '410c42874f5190621c570fe61872ce01f97b6afa', 'TEST02_TIMING_PIN_MISMATCH')
        return {'request_id': request['request_id'], 'argv': ['/bin/bash', '-c', TEST02_TIMING_SCRIPT,
                'root-test02-timings', request['source_revision']], 'cwd': '/root', 'timeout_seconds': 120}
    if request['operation'] == 'DIAGNOSE_TEST02_LAB':
        return {'request_id': request['request_id'], 'argv': ['/bin/bash', '-c', TEST02_DIAGNOSE_SCRIPT,
                'root-test02-diagnose', request['source_revision']], 'cwd': '/root', 'timeout_seconds': 120}
    if request['operation'] in {'DEPLOY_TEST02_LAB', 'RUN_TEST02_E2E'}:
        script = TEST02_DEPLOY_SCRIPT if request['operation'] == 'DEPLOY_TEST02_LAB' else TEST02_RUN_SCRIPT
        return {'request_id': request['request_id'], 'argv': ['/bin/bash', '-c', script,
                'root-test02-run', request['source_revision'], request['testboke_revision']],
                'cwd': '/root', 'timeout_seconds': 600}
    if request['operation'] == 'PROBE_TEST02_ENVIRONMENT':
        return {'request_id': request['request_id'], 'argv': ['/bin/bash', '-c', PROBE_TEST02_SCRIPT,
                'root-test02-probe', request['source_revision']], 'cwd': '/root', 'timeout_seconds': 180}
    if request['operation'] == 'RUN_TESTBOKE_E2E':
        return {'request_id': request['request_id'], 'argv': ['/bin/bash', '-c', TESTBOKE_SCRIPT,
                'root-testboke-run', request['source_revision'], request['testboke_revision']],
                'cwd': '/root', 'timeout_seconds': 600}
    return {'request_id': request['request_id'], 'argv': ['/bin/bash', '-c', DEPLOY_SCRIPT,
            'root-lab-deploy', request['source_revision']], 'cwd': '/root', 'timeout_seconds': 600}


def failure_projection(result):
    """Classify fixed errors; reveal only enumerated application paths and errno."""
    stderr = result['stderr'].lower()
    patterns = {
        'GIT_AUTHENTICATION_REQUIRED': ['could not read username', 'could not read password',
            'terminal prompts disabled', 'authentication failed', 'invalid username or password',
            'invalid username or token', 'password authentication is not supported'],
        'GIT_REPOSITORY_NOT_FOUND_OR_NOT_AUTHORIZED': ['repository not found'],
        'GIT_DUBIOUS_OWNERSHIP': ['detected dubious ownership'],
        'GIT_REVISION_UNAVAILABLE': ['not our ref', "couldn't find remote ref", 'reference is not a tree'],
        'NETWORK_DNS_FAILURE': ['could not resolve host', 'could not resolve proxy',
            'temporary failure in name resolution'],
        'NETWORK_CONNECTION_FAILURE': ['failed to connect', 'connection timed out',
            'connection refused', 'network is unreachable'],
        'TLS_CERTIFICATE_FAILURE': ['ssl certificate problem', 'server certificate verification failed',
            'certificate verify failed'],
        'FILESYSTEM_ACCESS_FAILURE': ['permission denied', 'unable to create directory',
            'could not create work tree dir', 'read-only file system'],
        'GIT_NOT_AVAILABLE': ['git: command not found', '/usr/bin/git: no such file or directory'],
        'DOCKER_SERVICE_UNHEALTHY': ['unhealthy', 'dependency failed to start'],
    }
    classes = sorted(name for name, choices in patterns.items() if any(pattern in stderr for pattern in choices))
    if result['state'] in {'FAILED', 'UNKNOWN'} and not classes:
        classes = ['UNCLASSIFIED_FAILURE']
    value = {'classifiers': classes}
    file_errors = []
    # Match the complete interpreter diagnostic, never arbitrary stderr fragments.
    # These application paths are public source destinations, not host secrets.
    for line in result['stderr'].splitlines():
        match = re.fullmatch(
            r"(?:/usr/bin/|/usr/local/bin/)?python3?: can't open file "
            r"'(/app/(?:compiler|api|shared)\.py)': \[Errno (2|13)\] "
            r"(No such file or directory|Permission denied)", line)
        if match and ((match[2], match[3]) in {
                ('2', 'No such file or directory'), ('13', 'Permission denied')}):
            item = {'error_code': 'APPLICATION_SOURCE_UNREADABLE' if match[2] == '13'
                    else 'APPLICATION_SOURCE_MISSING', 'path': match[1], 'errno': int(match[2])}
            if item not in file_errors:
                file_errors.append(item)
    if file_errors:
        value['application_file_errors'] = file_errors
    for name in ['stdout', 'stderr']:
        raw = result[name].encode('utf-8')
        value[name + '_utf8_bytes'] = len(raw)
        value[name + '_utf8_sha256'] = hashlib.sha256(raw).hexdigest()
    if result.get('obstruction') in {'SERVICE_RESTARTED_DURING_JOB', 'EXECUTION_OR_RECORDING_FAILED'}:
        value['job_obstruction'] = result['obstruction']
    return value


def digest_fields(value, fields):
    if not isinstance(value, dict):
        return {}
    return {name: value[name] for name in fields if isinstance(value.get(name), str) and
            HEX64.fullmatch(value[name])}


def test_summary(value):
    if not isinstance(value, dict):
        return {}
    summary = {}
    if value.get('status') in {'PASS', 'FAIL'}:
        summary['status'] = value['status']
    checks = value.get('checks')
    if isinstance(checks, list):
        summary['checks'] = len(checks)
        summary['checks_passed'] = sum(isinstance(c, dict) and c.get('passed') is True for c in checks)
    elif type(checks) is int and 0 <= checks <= 100000:
        summary['checks'] = checks
        if type(value.get('checks_passed')) is int and 0 <= value['checks_passed'] <= checks:
            summary['checks_passed'] = value['checks_passed']
    history = value.get('history_verification')
    history = history.get('status') if isinstance(history, dict) else history
    if history in {'PASS', 'FAIL'}:
        summary['history_verification'] = history
    binding = digest_fields(value.get('artifact_binding'), ['artifact_id', 'object_sha256'])
    if binding:
        summary['artifact_binding'] = binding
    if value.get('terminal_event') == 'DUMMY_SUCCESS_SNAP_SIMULATED':
        summary['terminal_event'] = value['terminal_event']
    outcomes = value.get('outcomes')
    if isinstance(outcomes, list) and len(outcomes) == 12 and all(x in {'PASS', 'FAIL'} for x in outcomes):
        summary['outcomes'] = outcomes
    lock = success_lock_summary(value.get('success_lock'))
    if lock:
        summary['success_lock'] = lock
    return summary


def success_lock_summary(value):
    if not isinstance(value, dict) or value.get('state') != 'SNAPPED' or value.get('simulation') is not True:
        return {}
    for name in ['registration_id', 'attempt_id']:
        if not isinstance(value.get(name), str) or not re.fullmatch(r'[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}', value[name]):
            return {}
    for name in ['workspace_epoch', 'source_revision']:
        if type(value.get(name)) is not int or not 0 <= value[name] <= 1000000000:
            return {}
    if not isinstance(value.get('source_sha256'), str) or not re.fullmatch(r'sha256:[0-9a-f]{64}', value['source_sha256']):
        return {}
    checks = value.get('compiler_results')
    if not isinstance(checks, dict) or set(checks) != {'compiler_1', 'compiler_2'}:
        return {}
    for item in checks.values():
        if (not isinstance(item, dict) or set(item) != {'attempt_id', 'source_sha256', 'outcome'} or
                item['attempt_id'] != value['attempt_id'] or item['source_sha256'] != value['source_sha256'] or
                item['outcome'] != 'PASS'):
            return {}
    return {name: value[name] for name in ['state', 'simulation', 'registration_id', 'attempt_id',
            'workspace_epoch', 'source_revision', 'source_sha256', 'compiler_results']}


LOCK_CASES = {'both_fail', 'first_only', 'second_only', 'missing_second', 'stale_second_source',
              'stale_second_attempt', 'unknown_second', 'inconsistent_aggregate_pass',
              'inconsistent_aggregate_fail', 'early_dual_pass', 'both_pass'}


def matrix_summary(value):
    summary = test_summary(value)
    if not isinstance(value, dict):
        return summary
    cases = value.get('cases')
    if isinstance(cases, list) and len(cases) <= len(LOCK_CASES):
        projected = []
        for item in cases:
            if not isinstance(item, dict) or item.get('case') not in LOCK_CASES:
                continue
            clean = {'case': item['case']}
            if type(item.get('passed')) is bool:
                clean['passed'] = item['passed']
            for name, choices in [('attempt_state', {'FINISHED', 'BLOCKED'}),
                                  ('outcome', {'PASS', 'FAIL', 'UNKNOWN'}),
                                  ('success_lock', {'OPEN', 'SNAPPED', 'UNKNOWN'})]:
                if item.get(name) in choices:
                    clean[name] = item[name]
            for name in ['durable_lock_count', 'outbox_count']:
                if type(item.get(name)) is int and 0 <= item[name] <= 1:
                    clean[name] = item[name]
            projected.append(clean)
        summary['cases'] = projected
    failure = value.get('failure')
    if isinstance(failure, dict) and failure.get('kind') in {'CHECK_FAILED', 'HARNESS_OBSTRUCTION', 'REPORT_WRITE_FAILED'}:
        summary['failure'] = {'kind': failure['kind']}
        check = failure.get('check')
        if isinstance(check, str) and re.fullmatch(r'[a-z0-9_]{1,160}', check):
            summary['failure']['check'] = check
        if failure.get('exception_type') in {'ValueError', 'TypeError', 'KeyError', 'OSError', 'URLError', 'TimeoutError'}:
            summary['failure']['exception_type'] = failure['exception_type']
    return summary


def archive_summary(value):
    summary = digest_fields(value, ['artifact_id', 'object_sha256'])
    if not isinstance(value, dict):
        return summary
    if value.get('status') in {'PASS', 'FAIL'}:
        summary['status'] = value['status']
    if type(value.get('size_bytes')) is int and 0 <= value['size_bytes'] <= 536870912:
        summary['size_bytes'] = value['size_bytes']
    for name in ['certified', 'eligible_for_supply', 'readback_verified']:
        if type(value.get(name)) is bool:
            summary[name] = value[name]
    if value.get('classification') == 'DUMMY':
        summary['classification'] = 'DUMMY'
    return summary


def uuid_value(value):
    return isinstance(value, str) and re.fullmatch(r'[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}', value) is not None


def source_digest(value):
    return isinstance(value, str) and re.fullmatch(r'sha256:[0-9a-f]{64}', value) is not None


def safe_failure(value):
    failure = value.get('failure') if isinstance(value, dict) else None
    if not isinstance(failure, dict) or failure.get('kind') not in {
            'CHECK_FAILED', 'HARNESS_OBSTRUCTION', 'REPORT_WRITE_FAILED', 'CLIENT_OBSTRUCTION'}:
        return {}
    result = {'kind': failure['kind']}
    if isinstance(failure.get('check'), str) and re.fullmatch(r'[a-z0-9_]{1,160}', failure['check']):
        result['check'] = failure['check']
    if failure.get('exception_type') in {'ValueError', 'TypeError', 'KeyError', 'OSError', 'URLError', 'TimeoutError'}:
        result['exception_type'] = failure['exception_type']
    return result


def testboke_summary(value):
    summary = test_summary(value)
    if not isinstance(value, dict):
        return summary
    if isinstance(value.get('testboke_base_commit'), str) and HEX40.fullmatch(value['testboke_base_commit']):
        summary['testboke_base_commit'] = value['testboke_base_commit']
    if uuid_value(value.get('registration_id')):
        summary['registration_id'] = value['registration_id']
    if isinstance(value.get('prompt_id'), str) and re.fullmatch(r'gpt-testboke-[A-Za-z0-9_.:-]{1,100}', value['prompt_id']):
        summary['prompt_id'] = value['prompt_id']
    if source_digest(value.get('registration_binding_sha256')):
        summary['registration_binding_sha256'] = value['registration_binding_sha256']
    for name in ['simulation', 'lean_executed', 'proof_verified', 'real_success_snap',
                 'github_published', 'binary_published', 'e2e_pass',
                 'client_github_access', 'publisher_trigger_requested']:
        if type(value.get(name)) is bool:
            summary[name] = value[name]
    artifact = value.get('artifact')
    if isinstance(artifact, dict):
        clean = digest_fields(artifact, ['artifact_id', 'object_sha256'])
        if artifact.get('state') in {'PENDING', 'STORING', 'STORED'}:
            clean['state'] = artifact['state']
        if uuid_value(artifact.get('attempt_id')):
            clean['attempt_id'] = artifact['attempt_id']
        if type(artifact.get('size_bytes')) is int and 0 < artifact['size_bytes'] <= 1048576:
            clean['size_bytes'] = artifact['size_bytes']
        if artifact.get('classification') == 'DUMMY':
            clean['classification'] = 'DUMMY'
        for name in ['certified', 'eligible_for_supply']:
            if type(artifact.get(name)) is bool:
                clean[name] = artifact[name]
        summary['artifact'] = clean
    publication = value.get('publication')
    if isinstance(publication, dict):
        clean = {}
        if publication.get('repository') == 'randogelist/Testboke':
            clean['repository'] = publication['repository']
        if publication.get('base_branch') == 'main':
            clean['base_branch'] = 'main'
        for name in ['base_commit', 'provider_commit']:
            if isinstance(publication.get(name), str) and HEX40.fullmatch(publication[name]):
                clean[name] = publication[name]
        if isinstance(publication.get('branch'), str) and publication['branch'].startswith('test/case016-') and uuid_value(publication['branch'][13:]):
            clean['branch'] = publication['branch']
        if uuid_value(publication.get('publication_id')):
            clean['publication_id'] = publication['publication_id']
        if source_digest(publication.get('payload_sha256')):
            clean['payload_sha256'] = publication['payload_sha256']
        if publication.get('state') in {'WAITING_LOCK', 'WAITING_ARTIFACT', 'PENDING', 'BLOCKED', 'PUBLISHED'}:
            clean['state'] = publication['state']
        if type(publication.get('retry_count')) is int and 0 <= publication['retry_count'] <= 100000:
            clean['retry_count'] = publication['retry_count']
        receipt = publication.get('receipt')
        if isinstance(receipt, dict):
            retained = {}
            for name in ['repository', 'branch', 'base_commit']:
                if receipt.get(name) == clean.get(name) and name in clean:
                    retained[name] = receipt[name]
            for name in ['commit_sha', 'tree_sha']:
                if isinstance(receipt.get(name), str) and HEX40.fullmatch(receipt[name]):
                    retained[name] = receipt[name]
            retained.update(digest_fields(receipt, ['artifact_id']))
            if source_digest(receipt.get('source_sha256')):
                retained['source_sha256'] = receipt['source_sha256']
            if type(receipt.get('readback_verified')) is bool:
                retained['readback_verified'] = receipt['readback_verified']
            clean['receipt'] = retained
        summary['publication'] = clean
    attempts = value.get('observed_attempts')
    if isinstance(attempts, list) and len(attempts) <= 12:
        retained = []
        for item in attempts:
            if not isinstance(item, dict) or type(item.get('submission_index')) is not int or not 1 <= item['submission_index'] <= 12:
                continue
            clean = {'submission_index': item['submission_index']}
            if item.get('outcome') in {'PASS', 'FAIL', 'UNKNOWN'}:
                clean['outcome'] = item['outcome']
            if uuid_value(item.get('attempt_id')):
                clean['attempt_id'] = item['attempt_id']
            if source_digest(item.get('source_sha256')):
                clean['source_sha256'] = item['source_sha256']
            for name in ['compiler_1_tail', 'compiler_2_tail']:
                if isinstance(item.get(name), list) and len(item[name]) <= 15:
                    clean[name + '_lines'] = len(item[name])
            retained.append(clean)
        summary['observed_attempts'] = retained
    chronology = value.get('chronology')
    if isinstance(chronology, dict):
        clean = {name: chronology[name] for name in ['success_lock_sequence', 'terminal_sequence',
                 'artifact_stored_sequence', 'publication_queued_sequence', 'published_sequence']
                 if type(chronology.get(name)) is int and 0 < chronology[name] <= 1000000000000}
        if uuid_value(chronology.get('ordering_domain')):
            clean['ordering_domain'] = chronology['ordering_domain']
        summary['chronology'] = clean
    failure = safe_failure(value)
    if failure:
        summary['failure'] = failure
    return summary


def api_docs_deployment_summary(value, revision):
    """Emit fixed documentation deployment evidence, never raw server output."""
    if (not isinstance(value, dict) or value.get('schema') != 'api-docs-deployment-v1' or
            value.get('source_revision') != revision or value.get('host') != 'v2202607376101477840' or
            value.get('status') not in {'PASS', 'FAIL'}):
        return None
    result = {key: value[key] for key in ['schema', 'status', 'host', 'source_revision']}
    result['relay_projection'] = True
    for key in ['lean_executed', 'existing_api_services_modified', 'credentials_read',
                'api_mutations_enabled', 'new_unit_owned', 'existing_caddy_config_preserved', 'report_retained']:
        if type(value.get(key)) is bool:
            result[key] = value[key]
    if value.get('mode') in {'FIRST_INSTALL', 'IDEMPOTENT_OBSERVATION'}:
        result['mode'] = value['mode']
    if isinstance(value.get('obstruction'), str) and re.fullmatch(r'[A-Z0-9_]{1,100}', value['obstruction']):
        result['obstruction'] = value['obstruction']
    if type(value.get('elapsed_seconds')) in {int, float} and 0 <= value['elapsed_seconds'] <= 600:
        result['elapsed_seconds'] = value['elapsed_seconds']
    hashes = value.get('hashes')
    if isinstance(hashes, dict):
        result['hashes'] = {key: hashes[key] for key in
            ['html_sha256', 'openapi_sha256', 'config_sha256', 'unit_sha256']
            if isinstance(hashes.get(key), str) and HEX64.fullmatch(hashes[key])}
    dns = value.get('dns')
    if isinstance(dns, dict) and type(dns.get('matches_authorized_host')) is bool:
        result['dns'] = {'matches_authorized_host': dns['matches_authorized_host']}

    def service_state(source):
        if not isinstance(source, dict):
            return {}
        allowed = {
            'load': {'stub', 'loaded', 'not-found', 'bad-setting', 'error', 'merged', 'masked', 'unknown'},
            'active': {'active', 'reloading', 'inactive', 'failed', 'activating', 'deactivating', 'maintenance', 'refreshing', 'unknown'},
            'enabled': {'', 'enabled', 'enabled-runtime', 'disabled', 'static', 'indirect', 'linked', 'linked-runtime',
                        'alias', 'masked', 'masked-runtime', 'generated', 'transient', 'bad', 'not-found', 'unknown'},
        }
        return {key: source[key] for key, permitted in allowed.items()
                if isinstance(source.get(key), str) and source[key] in permitted}

    for key in ['initial_service', 'service']:
        if isinstance(value.get(key), dict):
            result[key] = service_state(value[key])
    checks = value.get('checks')
    if isinstance(checks, dict):
        clean = {}
        for key in ['docs', 'openapi', 'root_redirect', 'tls_verified']:
            if type(checks.get(key)) is bool:
                clean[key] = checks[key]
        for key in ['docs_status', 'openapi_status', 'root_status']:
            if type(checks.get(key)) is int and 100 <= checks[key] <= 599:
                clean[key] = checks[key]
        for key in ['served_html_sha256', 'served_openapi_sha256']:
            if isinstance(checks.get(key), str) and HEX64.fullmatch(checks[key]):
                clean[key] = checks[key]
        if checks.get('root_location') == '/docs':
            clean['root_location'] = '/docs'
        result['checks'] = clean
    rollback = value.get('rollback')
    if isinstance(rollback, dict):
        result['rollback'] = {key: rollback[key] for key in
            ['attempted', 'stopped', 'disabled', 'ports_80_443_closed', 'verification_unavailable']
            if type(rollback.get(key)) is bool}
        if isinstance(rollback.get('service_state'), dict):
            result['rollback']['service_state'] = service_state(rollback['service_state'])
    return result


def api_docs_deployment_verified(markers, request):
    value = markers.get('API_DOCS_DEPLOYMENT', {})
    checks = value.get('checks', {})
    hashes = value.get('hashes', {})
    return bool(
        value.get('schema') == 'api-docs-deployment-v1' and value.get('status') == 'PASS' and
        value.get('source_revision') == request['source_revision'] and value.get('host') == 'v2202607376101477840' and
        all(value.get(key) is False for key in
            ['lean_executed', 'existing_api_services_modified', 'credentials_read', 'api_mutations_enabled']) and
        value.get('mode') in {'FIRST_INSTALL', 'IDEMPOTENT_OBSERVATION'} and
        (value.get('mode') != 'FIRST_INSTALL' or value.get('new_unit_owned') is True) and
        value.get('dns', {}).get('matches_authorized_host') is True and
        value.get('service') == {'load': 'loaded', 'active': 'active', 'enabled': 'enabled'} and
        value.get('existing_caddy_config_preserved') is True and value.get('report_retained') is True and
        value.get('rollback', {}).get('attempted') is False and not value.get('obstruction') and
        set(hashes) == {'html_sha256', 'openapi_sha256', 'config_sha256', 'unit_sha256'} and
        all(isinstance(digest, str) and HEX64.fullmatch(digest) for digest in hashes.values()) and
        all(checks.get(key) is True for key in ['docs', 'openapi', 'root_redirect', 'tls_verified']) and
        checks.get('docs_status') == 200 and checks.get('openapi_status') == 200 and checks.get('root_status') == 302 and
        checks.get('root_location') == '/docs' and
        checks.get('served_html_sha256') == hashes.get('html_sha256') and
        checks.get('served_openapi_sha256') == hashes.get('openapi_sha256'))


def api_docs_preflight_summary(value, revision):
    """Strict projection: never emit raw config, commands, headers or unknown strings."""
    required = {'schema', 'status', 'host', 'source_revision', 'observed_at_utc', 'read_only',
                'runtime_mutated', 'lean_executed', 'credentials_read', 'api_requests_sent',
                'dns', 'tcp_local', 'services', 'configs', 'caddy'}
    v2 = isinstance(value, dict) and value.get('schema') == 'api-docs-preflight-v2'
    if v2:
        required |= {'docs_requests_sent', 'worker_operations_sent', 'backend8100'}
        if 'docs_diagnostic' in value:
            required.add('docs_diagnostic')
    if (not isinstance(value, dict) or set(value) != required or
            value.get('schema') not in {'api-docs-preflight-v1', 'api-docs-preflight-v2'} or value.get('status') != 'PASS' or
            value.get('source_revision') != revision or value.get('host') != 'v2202607376101477840' or
            value.get('read_only') is not True or
            any(value.get(key) is not False for key in
                ['runtime_mutated', 'lean_executed', 'credentials_read']) or
            value.get('api_requests_sent') is not v2 or
            (v2 and (value.get('docs_requests_sent') is not True or value.get('worker_operations_sent') is not False)) or
            not isinstance(value.get('observed_at_utc'), str) or
            not re.fullmatch(r'[0-9T:.+Z-]{1,40}', value['observed_at_utc'])):
        return None
    if v2 and 'docs_diagnostic' in value:
        diagnostic = value['docs_diagnostic']
        base = {'schema', 'unit_sha256_matches', 'journal_status'}
        if (not isinstance(diagnostic, dict) or diagnostic.get('schema') != 'api-docs-diagnostic-v1' or
                type(diagnostic.get('unit_sha256_matches')) is not bool):
            return None
        if diagnostic['unit_sha256_matches'] is False:
            if set(diagnostic) != base or diagnostic.get('journal_status') != 'NOT_READ':
                return None
        else:
            fields = base | {'service_status'}
            if diagnostic.get('service_status') == 'OBSERVED':
                fields |= {'service_load', 'service_active', 'service_main_pid'}
                if (diagnostic.get('service_load') not in {'stub', 'loaded', 'not-found', 'bad-setting', 'error', 'merged', 'masked'} or
                        diagnostic.get('service_active') not in {'active', 'reloading', 'inactive', 'failed', 'activating', 'deactivating', 'maintenance', 'refreshing'} or
                        type(diagnostic.get('service_main_pid')) is not int or not 0 <= diagnostic['service_main_pid'] <= 4294967295):
                    return None
            elif diagnostic.get('service_status') != 'UNAVAILABLE':
                return None
            if diagnostic.get('journal_status') == 'OBSERVED':
                fields.add('categories')
                categories = diagnostic.get('categories')
                flags = {'permission_denied', 'startup_error', 'bind_conflict', 'acme_error',
                         'connection_timeout_or_unreachable', 'certificate_obtained'}
                if (not isinstance(categories, dict) or set(categories) != flags | {'mentioned_paths'} or
                        any(type(categories.get(key)) is not bool for key in flags) or
                        not isinstance(categories.get('mentioned_paths'), list) or len(categories['mentioned_paths']) > 6 or
                        any(path not in {'docs_config', 'html_file', 'openapi_file', 'data_directory',
                                         'config_directory', 'caddy_binary'} for path in categories['mentioned_paths'])):
                    return None
            elif diagnostic.get('journal_status') != 'UNAVAILABLE':
                return None
            if set(diagnostic) != fields:
                return None
    if v2:
        backend = value['backend8100']
        if (not isinstance(backend, dict) or set(backend) != {'origin', 'responses'} or
                backend.get('origin') != 'http://127.0.0.1:8100' or
                not isinstance(backend.get('responses'), list) or len(backend['responses']) != 3):
            return None
        for row, path in zip(backend['responses'], ['/openapi.json', '/docs', '/redoc']):
            base = {'path', 'status', 'http_status', 'content_type', 'size_bytes', 'sha256'}
            if not isinstance(row, dict) or row.get('path') != path:
                return None
            if row.get('status') == 'UNAVAILABLE':
                if (set(row) != base or row.get('http_status') is not None or row.get('content_type') is not None or
                        row.get('size_bytes') != 0 or row.get('sha256') is not None):
                    return None
                continue
            if (row.get('status') not in {'OBSERVED', 'REJECTED'} or
                    type(row.get('http_status')) is not int or not 100 <= row['http_status'] <= 599 or
                    row.get('content_type') not in {'application/json', 'text/html', 'text/plain', 'OTHER'} or
                    type(row.get('size_bytes')) is not int or not 0 <= row['size_bytes'] <= 2097153):
                return None
            if row['status'] == 'REJECTED':
                if set(row) != base or row['size_bytes'] != 2097153 or row.get('sha256') is not None:
                    return None
                continue
            if (row['size_bytes'] > 2097152 or not isinstance(row.get('sha256'), str) or
                    not HEX64.fullmatch(row['sha256'])):
                return None
            if path != '/openapi.json' or not 200 <= row['http_status'] < 300:
                if set(row) != base:
                    return None
                continue
            if row.get('openapi_detected') is False and set(row) == base | {'openapi_detected'}:
                continue
            extra = {'openapi_detected', 'openapi_version', 'paths_count', 'routes', 'routes_truncated'}
            if (set(row) != base | extra or row.get('openapi_detected') is not True or
                    not isinstance(row.get('openapi_version'), str) or
                    not re.fullmatch(r'3\.[0-9]{1,2}\.[0-9]{1,2}', row['openapi_version']) or
                    type(row.get('paths_count')) is not int or not 0 <= row['paths_count'] <= 100000 or
                    type(row.get('routes_truncated')) is not bool or
                    not isinstance(row.get('routes'), list) or len(row['routes']) > 32):
                return None
            for route in row['routes']:
                if (not isinstance(route, dict) or set(route) != {'path', 'methods'} or
                        not isinstance(route.get('path'), str) or
                        not re.fullmatch(r'/[A-Za-z0-9_./{}:-]{0,199}', route['path']) or
                        not isinstance(route.get('methods'), list) or len(route['methods']) > 8 or
                        any(method not in {'GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'OPTIONS', 'HEAD', 'TRACE'}
                            for method in route['methods'])):
                    return None
    dns = value['dns']
    if (not isinstance(dns, dict) or set(dns) != {'hostname', 'status', 'ipv4', 'ipv6', 'truncated'} or
            dns.get('hostname') != 'randogelion.xyz' or dns.get('status') not in {'OBSERVED', 'UNAVAILABLE'} or
            type(dns.get('truncated')) is not bool):
        return None
    for version in [4, 6]:
        addresses = dns.get('ipv' + str(version))
        if not isinstance(addresses, list) or len(addresses) > 16:
            return None
        for address in addresses:
            try:
                parsed = ipaddress.ip_address(address) if isinstance(address, str) else None
            except ValueError:
                return None
            if parsed is None or parsed.version != version or str(parsed) != address or '%' in address:
                return None
    if dns['status'] == 'UNAVAILABLE' and (dns['ipv4'] or dns['ipv6'] or dns['truncated']):
        return None
    tcp = value['tcp_local']
    if not isinstance(tcp, list) or len(tcp) != 4:
        return None
    for row, port in zip(tcp, [80, 443, 19435, 19436]):
        if (not isinstance(row, dict) or set(row) != {'port', 'reachable'} or
                type(row.get('port')) is not int or row['port'] != port or type(row.get('reachable')) is not bool):
            return None
    names = ['spinal-native-https.service', 'spinal-native-api.service', 'caddy.service', 'nginx.service']
    services = value['services']
    if not isinstance(services, list) or len(services) != len(names):
        return None
    for row, name in zip(services, names):
        if not isinstance(row, dict) or row.get('name') != name:
            return None
        if row.get('status') == 'UNAVAILABLE' and set(row) == {'name', 'status'}:
            continue
        fragments = {'', 'OTHER', '/etc/systemd/system/' + name, '/lib/systemd/system/' + name,
                     '/usr/lib/systemd/system/' + name, '/run/systemd/system/' + name}
        if (set(row) != {'name', 'status', 'load_state', 'active_state', 'main_pid', 'fragment_path'} or
                row.get('status') != 'OBSERVED' or
                row.get('load_state') not in {'stub', 'loaded', 'not-found', 'bad-setting', 'error', 'merged', 'masked'} or
                row.get('active_state') not in {'active', 'reloading', 'inactive', 'failed', 'activating', 'deactivating', 'maintenance', 'refreshing'} or
                type(row.get('main_pid')) is not int or not 0 <= row['main_pid'] <= 4294967295 or
                row.get('fragment_path') not in fragments):
            return None
    configs = value['configs']
    paths = ['/etc/spinal-native-https/Caddyfile', '/etc/caddy/Caddyfile']
    if not isinstance(configs, list) or len(configs) != len(paths):
        return None
    hints = {'hostname_mentioned', 'admin_off_mentioned', 'tls_directive_present',
             'import_directive_present', 'basic_auth_directive_present', 'syntax_validated'}
    routes = {'/', '/docs', '/docs/*', '/redoc', '/openapi.json', '/api/v1/feed',
              '/api/v1/status', '/api/v1/status/*', '/api/v1/reset_target',
              '/api/v1/reset_local', '/api/v1/supply_identity'}
    for row, path in zip(configs, paths):
        if not isinstance(row, dict) or row.get('path') != path:
            return None
        if row.get('status') in {'ABSENT', 'REJECTED', 'UNAVAILABLE'} and set(row) == {'path', 'status'}:
            continue
        if (set(row) != {'path', 'status', 'size_bytes', 'sha256', 'route_paths', 'local_upstream_ports'} | hints or
                row.get('status') != 'OBSERVED' or type(row.get('size_bytes')) is not int or
                not 0 <= row['size_bytes'] <= 65536 or
                not isinstance(row.get('sha256'), str) or not HEX64.fullmatch(row['sha256']) or
                any(type(row.get(key)) is not bool for key in hints) or row.get('syntax_validated') is not False):
            return None
        if (not isinstance(row.get('route_paths'), list) or len(row['route_paths']) > len(routes) or
                any(not isinstance(route, str) or route not in routes for route in row['route_paths']) or
                not isinstance(row.get('local_upstream_ports'), list) or len(row['local_upstream_ports']) > 32 or
                any(type(port) is not int or not 1 <= port <= 65535 for port in row['local_upstream_ports'])):
            return None
    caddy = value['caddy']
    if (not isinstance(caddy, dict) or set(caddy) != {'path', 'status', 'version'} or
            caddy.get('path') != '/usr/bin/caddy' or caddy.get('status') not in {'OBSERVED', 'ABSENT', 'REJECTED', 'UNAVAILABLE'}):
        return None
    if caddy['status'] == 'OBSERVED':
        if not isinstance(caddy['version'], str) or not re.fullmatch(r'v[0-9]+\.[0-9]+\.[0-9]+(?:-[A-Za-z0-9.-]{1,64})?', caddy['version']):
            return None
    elif caddy['version'] is not None:
        return None
    return {**value, 'relay_projection': True}


def environment_summary(value, revision):
    if value.get('schema') != 'test02-netcup-environment-v1' or value.get('source_revision') != revision:
        return None
    if value.get('status') != 'PASS' or value.get('host') != 'v2202607376101477840':
        return None
    clean = {'schema': value['schema'], 'status': 'PASS', 'host': value['host'],
             'source_revision': revision, 'relay_projection': True}
    for key in ['read_only', 'lean_executed', 'runtime_ready', 'scan_truncated']:
        if type(value.get(key)) is bool:
            clean[key] = value[key]
    if type(value.get('directories_inspected')) is int and 0 <= value['directories_inspected'] <= 50000:
        clean['directories_inspected'] = value['directories_inspected']
    if isinstance(value.get('observed_at_utc'), str) and re.fullmatch(r'[0-9T:.+Z-]{1,40}', value['observed_at_utc']):
        clean['observed_at_utc'] = value['observed_at_utc']
    path_pattern = r'/(?:opt|srv|root|home/spinal-runner)(?:/[A-Za-z0-9._+@=:-]+)*'
    for group in ['projects', 'toolchains', 'disks']:
        entries = []
        for item in value.get(group, [])[:80]:
            if not isinstance(item, dict):
                continue
            row = {}
            for key in ['path', 'cache_path', 'lean_binary']:
                if isinstance(item.get(key), str) and len(item[key]) <= 512 and re.fullmatch(path_pattern, item[key]):
                    row[key] = item[key]
            if 'path' not in row:
                continue
            if isinstance(item.get('git_commit'), str) and HEX40.fullmatch(item['git_commit']):
                row['git_commit'] = item['git_commit']
            if isinstance(item.get('lean_toolchain'), str) and re.fullmatch(r'[A-Za-z0-9._:/+-]{1,256}', item['lean_toolchain']):
                row['lean_toolchain'] = item['lean_toolchain']
            for key in ['mathlib_tree', 'cache_present', 'lake_present', 'lean_library_present']:
                if type(item.get(key)) is bool:
                    row[key] = item[key]
            for key in ['olean_count', 'total_bytes', 'free_bytes']:
                if type(item.get(key)) is int and 0 <= item[key] <= 10**15:
                    row[key] = item[key]
            entries.append(row)
        clean[group] = entries
    clean['docker_images'] = []
    for item in value.get('docker_images', [])[:80]:
        if isinstance(item, dict):
            clean['docker_images'].append({key: item[key] for key in ['ID', 'Repository', 'Tag', 'Size']
                if isinstance(item.get(key), str) and re.fullmatch(r'[A-Za-z0-9._/:<>+ -]{1,256}', item[key])})
    image_ids = {'docker_environment': 'sha256:e26ea40a60ac33aa560df302b1d2c23f2eefdd275bca49354ee61244a0d4eb38',
                 'lean_base_environment': 'sha256:3fc233b25c67dfe398deec1a216578207735a5c4dbb0b218a53cfe4beb6b0159'}
    for environment_name, image_id in image_ids.items():
        docker = value.get(environment_name)
        if not isinstance(docker, dict) or docker.get('image_id') != image_id:
            continue
        item = {'image_id': docker['image_id']}
        for key in ['inspection_complete', 'read_only', 'network_disabled', 'lean_executed']:
            if type(docker.get(key)) is bool:
                item[key] = docker[key]
        inside_path = r'/[A-Za-z0-9._/+@=:-]{1,511}'
        for path_name in ['working_directory', 'python3_binary']:
            if isinstance(docker.get(path_name), str) and re.fullmatch(inside_path, docker[path_name]):
                item[path_name] = docker[path_name]
        for os_name in ['os_id', 'os_version_id']:
            if isinstance(docker.get(os_name), str) and re.fullmatch(r'[A-Za-z0-9._-]{1,64}', docker[os_name]):
                item[os_name] = docker[os_name]
        item['lean_binaries'] = [path for path in docker.get('lean_binaries', [])[:40]
            if isinstance(path, str) and re.fullmatch(inside_path, path)]
        item['projects'] = []
        for project in docker.get('projects', [])[:80]:
            if not isinstance(project, dict):
                continue
            row = {key: project[key] for key in ['path', 'cache_path'] if isinstance(project.get(key), str)
                   and re.fullmatch(inside_path, project[key])}
            if 'path' not in row:
                continue
            for key in ['mathlib_tree', 'cache_present']:
                if type(project.get(key)) is bool:
                    row[key] = project[key]
            if type(project.get('olean_count')) is int and 0 <= project['olean_count'] <= 1000000:
                row['olean_count'] = project['olean_count']
            if isinstance(project.get('git_commit'), str) and HEX40.fullmatch(project['git_commit']):
                row['git_commit'] = project['git_commit']
            if isinstance(project.get('lean_toolchain'), str) and re.fullmatch(r'[A-Za-z0-9._:/+-]{1,256}', project['lean_toolchain']):
                row['lean_toolchain'] = project['lean_toolchain']
            item['projects'].append(row)
        clean[environment_name] = item
    memory = value.get('memory', {})
    clean['memory'] = {key: memory[key] for key in ['MemTotal_kib', 'MemAvailable_kib', 'SwapTotal_kib', 'SwapFree_kib']
                       if type(memory.get(key)) is int and 0 <= memory[key] <= 10**12}
    return clean


TEST02_BOOLEAN_FIELDS = {
    'simulation', 'lean_executed', 'proof_verified', 'real_success_snap', 'certified_admission',
    'binary_published', 'github_published', 'e2e_pass', 'client_github_access',
    'publisher_trigger_requested', 'compiled_binary_observed', 'certified', 'eligible_for_supply',
    'readback_verified', 'binary_readback_verified', 'import_pass', 'target_recompiled',
    'target_is_theorem', 'origins_verified', 'passed', 'mocked', 'uses_mock_callbacks',
    'actual_github_publication', 'read_only', 'api_authenticated', 'runtime_ready',
    'target_cache_absent', 'network_disabled', 'healthy', 'real_lean_seed', 'real_seed_verified', 'live_github_mutated',
    'api_healthy', 'delivery_healthy', 'history_verified', 'mutation_sent', 'target_rebuilt', 'original_target_source_visible',
    'rebound_receipts_are_transport_fixtures', 'live_verified_results_modified',
}
TEST02_INTEGER_FIELDS = {
    'source_revision', 'workspace_epoch', 'lease_generation', 'size_bytes', 'binary_size_bytes',
    'exit_code', 'consumer_exit_code', 'checks', 'checks_passed', 'retry_count', 'submission_index',
    'compiler_1_tail_lines', 'compiler_2_tail_lines', 'lock_sequence', 'stored_sequence',
    'reuse_sequence', 'published_sequence', 'snapped_sequence', 'final_feed_accepted_sequence',
    'first_status_arrival_after_final_feed_sequence', 'no_poll_seconds', 'deadline_seconds',
    'service_pid', 'olean_count', 'member_count', 'cases', 'compile_exit_code',
}
TEST02_STRING_FIELDS = {
    'schema', 'test_id', 'status', 'state', 'outcome', 'verdict', 'classification', 'completion_signal', 'audit_status',
    'registration_id', 'attempt_id', 'lease_id', 'worker_instance_id', 'container_identity',
    'workspace_id', 'compiler_id', 'job_id', 'prompt_id', 'ordering_domain', 'publication_id', 'operation_id',
    'source_revision', 'provider_commit', 'testboke_base_commit', 'base_commit', 'commit_sha',
    'tree_sha', 'manifest_blob_sha', 'repository', 'branch', 'base_branch', 'target_name',
    'target_id', 'module', 'id', 'case', 'scope', 'name', 'kind', 'service', 'user', 'health',
    'media_type', 'mode', 'stage', 'image', 'api_url', 'source_sha256', 'sha256', 'actual_git_scope',
    'artifact_id', 'object_sha256', 'archive_sha256', 'receipt_sha256', 'payload_sha256',
    'success_lock_sha256', 'selected_output_inventory_sha256', 'selected_inventory_sha256',
    'imported_inventory_sha256', 'environment_sha256', 'dependency_lock_sha256',
    'target_type_sha256', 'compiler_image_sha256', 'compiler_sha256', 'package_manifest_sha256', 'toolchain', 'image_digest', 'container_id',
    'compiler_1_receipt_sha256', 'compiler_2_receipt_sha256', 'registration_binding_sha256',
    'observed_at_utc', 'created_at', 'snapped_at', 'path', 'check', 'exception_type', 'error_code',
}
TEST02_OBJECT_FIELDS = {
    'binding', 'common_binding', 'compiler_results', 'compiler_1', 'compiler_2', 'audit',
    'success_lock', 'artifact', 'reuse_receipt', 'publication', 'receipt', 'manifest', 'metadata',
    'chronology', 'autonomy', 'preflight', 'regression', 'delivery', 'failure', 'environment',
}
TEST02_LIST_FIELDS = {
    'output_inventory', 'selected_output_inventory', 'imported_inventory', 'observed_attempts',
    'scenarios', 'containers', 'checks', 'axioms', 'allowed_axioms', 'negative_audit_cases',
}


def test02_project(value, depth=0):
    """Bounded allowlist; no raw source, binary bytes, commands, headers or compiler logs."""
    if not isinstance(value, dict) or depth > 8:
        return {}
    clean = {}
    for name, item in value.items():
        if name in TEST02_BOOLEAN_FIELDS and type(item) is bool:
            clean[name] = item
        elif name in TEST02_INTEGER_FIELDS and type(item) is int and -1000 <= item <= 10**15:
            clean[name] = item
        elif name in TEST02_STRING_FIELDS and isinstance(item, str):
            if len(item) <= 512 and re.fullmatch(r'[A-Za-z0-9_./:+@= -]{1,512}', item):
                clean[name] = item
        elif name in TEST02_OBJECT_FIELDS and isinstance(item, dict):
            clean[name] = test02_project(item, depth + 1)
        elif name in TEST02_LIST_FIELDS and isinstance(item, list) and len(item) <= 256:
            if name == 'checks':
                clean['checks'] = len(item)
                clean['checks_passed'] = sum(isinstance(x, dict) and x.get('passed') is True for x in item)
            elif name in {'axioms', 'allowed_axioms'}:
                clean[name] = [x for x in item if x in {'propext', 'Classical.choice', 'Quot.sound', 'sorryAx'}]
            else:
                clean[name] = [test02_project(x, depth + 1) for x in item if isinstance(x, dict)]
    return clean


def test02_marker(marker, value, revision):
    if value.get('source_revision') != revision:
        return None
    clean = test02_project(value)
    clean['source_revision'] = revision
    clean['relay_projection'] = True
    return clean


def test02_checks_pass(value):
    return (isinstance(value, dict) and value.get('status') == 'PASS' and
            type(value.get('checks')) is int and value['checks'] > 0 and
            value.get('checks_passed') == value['checks'])


def test02_deployment_verified(markers, request):
    value = markers.get('TEST02_DEPLOYMENT', {})
    preflight, delivery = value.get('preflight', {}), value.get('delivery', {})
    containers = value.get('containers', [])
    return (value.get('status') == 'PASS' and value.get('source_revision') == request['source_revision'] and
            value.get('testboke_base_commit') == request['testboke_revision'] and
            value.get('api_url') == 'http://127.0.0.1:19450' and
            value.get('simulation') is False and value.get('certified_admission') is False and
            all(source_digest(value.get(key)) for key in ['environment_sha256', 'dependency_lock_sha256',
                'target_type_sha256', 'compiler_image_sha256']) and
            preflight.get('status') == 'PASS' and preflight.get('lean_executed') is True and
            preflight.get('simulation') is False and
            delivery.get('state') == 'healthy' and delivery.get('api_authenticated') is True and
            len(containers) == 2 and {x.get('service') for x in containers} == {'api', 'compiler'} and
            all(x.get('state') == 'running' and x.get('health') == 'healthy' for x in containers))


def test02_faults_verified(markers, request):
    value = markers.get('TEST02_FAULT_REPORT', {})
    cases = value.get('scenarios', [])
    return (test02_checks_pass(value) and value.get('source_revision') == request['source_revision'] and
            value.get('real_seed_verified') is True and value.get('actual_git_scope') == 'ISOLATED_BARE_REMOTES' and
            value.get('github_published') is False and value.get('proof_verified') is False and
            value.get('certified_admission') is False and len(cases) == 14 and {x.get('id') for x in cases} == {'F%02d' % x for x in range(1, 15)} and
            all(x.get('status') == 'PASS' and isinstance(x.get('scope'), str) and x['scope'] and
                type(x.get('mocked')) is bool for x in cases))


def test02_history_verified(markers, request):
    value = markers.get('TEST02_HISTORY_REPORT', {})
    restart = markers.get('TEST02_RESTART_VERIFICATION', {})
    happy = markers.get('TEST02_E2E_REPORT', {})
    lock, artifact = happy.get('success_lock', {}), happy.get('artifact', {})
    receipt = happy.get('publication', {}).get('receipt', {})
    return (test02_checks_pass(value) and value.get('history_verified') is True and
            value.get('mutation_sent') is False and restart.get('status') == 'PASS' and
            restart.get('api_healthy') is True and restart.get('delivery_healthy') is True and
            restart.get('api_authenticated') is True and
            all(item.get('source_revision') == request['source_revision'] and
                item.get('testboke_base_commit') == request['testboke_revision'] for item in [value, restart]) and
            uuid_value(value.get('registration_id')) and value.get('registration_id') == happy.get('registration_id') and
            source_digest(value.get('success_lock_sha256')) and
            value.get('success_lock_sha256') == lock.get('success_lock_sha256') and
            HEX64.fullmatch(value.get('artifact_id', '')) is not None and
            HEX64.fullmatch(value.get('object_sha256', '')) is not None and
            value.get('artifact_id') == artifact.get('artifact_id') and
            value.get('object_sha256') == artifact.get('object_sha256') and
            HEX40.fullmatch(value.get('commit_sha', '')) is not None and
            value.get('commit_sha') == receipt.get('commit_sha'))


def test02_e2e_verified(markers, request, publication_branch=None):
    value = markers.get('TEST02_E2E_REPORT', {})
    lock, artifact = value.get('success_lock', {}), value.get('artifact', {})
    binding = lock.get('binding') or lock.get('common_binding') or {}
    reuse, publication = value.get('reuse_receipt', {}), value.get('publication', {})
    receipt = publication.get('receipt', {})
    chronology, autonomy = value.get('chronology', {}), value.get('autonomy', {})
    sequences = [chronology.get(x) for x in ['lock_sequence', 'stored_sequence', 'reuse_sequence', 'published_sequence']]
    attempts = value.get('observed_attempts', [])
    if not all(type(x) is int for x in sequences) or not all(a < b for a, b in zip(sequences, sequences[1:])):
        return False
    if not uuid_value(binding.get('attempt_id')) or not uuid_value(value.get('registration_id')):
        return False
    return (test02_checks_pass(value) and value.get('source_revision') == request['source_revision'] and
            value.get('testboke_base_commit') == request['testboke_revision'] and
            value.get('simulation') is False and value.get('lean_executed') is True and
            value.get('proof_verified') is False and value.get('real_success_snap') is False and
            value.get('certified_admission') is False and value.get('compiled_binary_observed') is True and
            value.get('binary_published') is True and value.get('github_published') is True and
            value.get('e2e_pass') is True and value.get('client_github_access') is False and
            value.get('publisher_trigger_requested') is False and
            lock.get('state') == 'SNAPPED' and source_digest(lock.get('success_lock_sha256')) and
            binding.get('registration_id') == value['registration_id'] and
            all(source_digest(binding.get(x)) for x in ['source_sha256', 'environment_sha256',
                'dependency_lock_sha256', 'target_type_sha256']) and
            all(source_digest(lock.get(x)) for x in ['compiler_1_receipt_sha256', 'compiler_2_receipt_sha256',
                'selected_output_inventory_sha256']) and
            artifact.get('state') == 'STORED' and artifact.get('classification') == 'UNVERIFIED' and
            artifact.get('certified') is False and artifact.get('eligible_for_supply') is False and
            HEX64.fullmatch(artifact.get('artifact_id', '')) is not None and
            HEX64.fullmatch(artifact.get('object_sha256', '')) is not None and
            type(artifact.get('size_bytes')) is int and 0 < artifact['size_bytes'] <= 20971520 and
            artifact.get('success_lock_sha256') == lock['success_lock_sha256'] and
            artifact.get('source_sha256') == binding['source_sha256'] and
            artifact.get('selected_output_inventory_sha256') == lock['selected_output_inventory_sha256'] and
            artifact.get('readback_verified') is True and
            reuse.get('import_pass') is True and reuse.get('lean_executed') is True and
            reuse.get('simulation') is False and reuse.get('exit_code') == 0 and
            reuse.get('target_recompiled') is False and reuse.get('target_cache_absent') is True and
            reuse.get('original_target_source_visible') is False and
            reuse.get('binding') == binding and reuse.get('success_lock_sha256') == lock['success_lock_sha256'] and
            reuse.get('archive_sha256') == 'sha256:' + artifact['object_sha256'] and
            reuse.get('imported_inventory_sha256') == lock['selected_output_inventory_sha256'] and
            all(reuse.get(x) == binding[x] for x in ['environment_sha256', 'dependency_lock_sha256', 'target_type_sha256']) and
            publication.get('state') == 'PUBLISHED' and publication.get('repository') == 'randogelist/Testboke' and
            publication.get('base_commit') == request['testboke_revision'] and
            publication.get('provider_commit') == request['source_revision'] and
            publication.get('branch') == (publication_branch or 'test/binary-case016-' + value['registration_id']) and
            all(receipt.get(x) == publication[x] for x in ['repository', 'branch', 'base_commit']) and
            all(receipt.get(x) == artifact[x] for x in ['artifact_id', 'object_sha256']) and
            receipt.get('success_lock_sha256') == lock['success_lock_sha256'] and
            receipt.get('source_sha256') == binding['source_sha256'] and
            receipt.get('readback_verified') is True and receipt.get('binary_readback_verified') is True and
            HEX40.fullmatch(receipt.get('commit_sha', '')) is not None and
            HEX40.fullmatch(receipt.get('tree_sha', '')) is not None and
            autonomy.get('verdict') == 'ESTABLISHED' and
            type(autonomy.get('first_status_arrival_after_final_feed_sequence')) is int and
            autonomy.get('published_sequence') == sequences[-1] and
            sequences[-1] < autonomy['first_status_arrival_after_final_feed_sequence'] and
            uuid_value(chronology.get('ordering_domain')) and
            autonomy.get('ordering_domain') == chronology['ordering_domain'] and len(attempts) == 12 and
            [x.get('submission_index') for x in attempts] == list(range(1, 13)) and
            [x.get('outcome') for x in attempts] == ['FAIL'] * 11 + ['PASS'] and
            attempts[-1].get('attempt_id') == binding['attempt_id'] and
            attempts[-1].get('source_sha256') == binding['source_sha256'])


def service_diagnostic_summary(value, revision):
    if (value.get('source_revision') != revision or value.get('status') != 'PASS' or
            value.get('read_only') is not True or value.get('lean_executed') is not False):
        return None
    integers = {'inspect_exit_code', 'exit_code', 'restart_count', 'logs_exit_code', 'log_bytes', 'errno', 'line'}
    strings = {'service', 'container', 'state', 'health', 'image', 'source_revision', 'user',
               'output_sha256', 'log_sha256', 'status', 'stage', 'error_code', 'operation',
               'path', 'function', 'exception_type', 'module', 'state_started_at', 'state_finished_at'}
    booleans = {'read_only'}
    def clean(item, depth=0):
        if not isinstance(item, dict) or depth > 4:
            return {}
        result = {}
        for key, val in item.items():
            if key in integers and type(val) is int and -1000 <= val <= 10**9:
                result[key] = val
            elif key in strings and isinstance(val, str) and re.fullmatch(r'[A-Za-z0-9_./:+<>-]{1,200}', val):
                result[key] = val
            elif key in booleans and type(val) is bool:
                result[key] = val
            elif key in {'diagnostics', 'health_checks'} and isinstance(val, list):
                result[key] = [clean(x, depth + 1) for x in val[:30]]
        return result
    containers = value.get('containers')
    if not isinstance(containers, list) or len(containers) != 2:
        return None
    if {x.get('service') for x in containers if isinstance(x, dict)} != {'api', 'compiler'}:
        return None
    result = {'schema': 'test02-service-diagnostic-v1', 'relay_projection': True, 'status': 'PASS',
            'source_revision': revision, 'read_only': True, 'lean_executed': False,
            'matching_source': value.get('matching_source') is True,
            'containers': [clean(x) for x in containers]}
    for name in ['environment_manifest_bytes', 'dependency_lock_bytes']:
        if type(value.get(name)) is int and 0 <= value[name] <= 10**9:
            result[name] = value[name]
    return result


def timing_observation_summary(value, revision):
    registration = 'e2b788eb-8f07-4827-8720-0215613c8c03'
    attempt = 'f10958ec-ea54-45d1-8555-33e669b17e10'
    if (revision != '410c42874f5190621c570fe61872ce01f97b6afa' or
            value.get('source_revision') != revision or value.get('status') != 'PASS' or
            value.get('registration_id') != registration or value.get('final_attempt_id') != attempt or
            value.get('read_only') is not True or value.get('lean_executed') is not False or
            value.get('api_requests_sent') is not False or value.get('runtime_mutated') is not False):
        return None
    string_fields = {'observed_at', 'created_at', 'started_at', 'finished_at', 'submitted_at',
                     'event', 'attempt_id', 'request_id', 'registration_id', 'state', 'outcome',
                     'kind', 'status', 'file_sha256', 'service', 'image', 'source_revision', 'health', 'phase'}
    integer_fields = {'sequence', 'source_revision', 'exit_code', 'size_bytes'}
    def clean(item):
        if not isinstance(item, dict):
            return {}
        result = {}
        for key, val in item.items():
            if key in integer_fields and type(val) is int and -1000 <= val <= 10**12:
                result[key] = val
            elif key in string_fields and isinstance(val, str) and re.fullmatch(r'[A-Za-z0-9_./:+-]{1,200}', val):
                result[key] = val
            elif key in string_fields and val is None:
                result[key] = None
        return result
    result = {'schema': 'test02-timing-observation-v1', 'relay_projection': True, 'status': 'PASS',
              'source_revision': revision, 'registration_id': registration, 'final_attempt_id': attempt,
              'read_only': True, 'lean_executed': False, 'api_requests_sent': False, 'runtime_mutated': False}
    result.update(clean({'observed_at': value.get('observed_at')}))
    result['registration'] = clean(value.get('registration'))
    for key, bound in [('attempts', 12), ('events', 4096), ('reports', 3), ('root_jobs', 2),
                       ('containers', 3), ('files', 4), ('transcript', 256)]:
        items = value.get(key)
        if not isinstance(items, list) or len(items) > bound:
            return None
        result[key] = [clean(item) for item in items]
    if len(result['attempts']) != 12 or len(result['reports']) != 3 or len(result['root_jobs']) != 2:
        return None
    return result



def test03_project(value, depth=0):
    if not isinstance(value, dict) or depth > 5:
        return {}
    strings = {'schema', 'status', 'source_revision', 'provider_commit', 'testboke_revision',
               'consumer_commit', 'slot', 'api_url', 'api_origin', 'state', 'api_image', 'compiler_image',
               'admission_branch', 'admission_commit', 'registration_id', 'worker_id', 'worker_instance_id',
               'lease_id', 'prompt_id', 'registration_binding_sha256', 'environment_sha256',
               'dependency_lock_sha256', 'target_type_sha256', 'compiler_image_sha256', 'container_identity',
               'branch', 'base_branch', 'base_commit', 'repository', 'ordering_domain', 'started_at',
               'finished_at', 'armed_at', 'observed_at', 'stage', 'error_code', 'exception_type', 'check', 'kind'}
    booleans = {'execution_enabled', 'lean_executed', 'feed_sent', 'binary_published', 'github_published',
                'proof_verified', 'certified_admission', 'real_success_snap', 'passed', 'identities_unique',
                'zero_attempts', 'zero_locks', 'zero_binaries', 'readback_verified', 'api_authenticated',
                'compiler_ready', 'registration_windows_overlap'}
    integers = {'checks', 'checks_passed', 'worker_checks', 'worker_checks_passed', 'attempt_count',
                'feed_request_count', 'finalization_count', 'success_lock_count', 'binary_count', 'worker_count', 'armed_count',
                'exit_code', 'workspace_epoch', 'lease_generation'}
    durations = {'acceptance_elapsed_seconds', 'armed_elapsed_seconds', 'elapsed_seconds', 'registration_start_span_seconds'}
    objects = {'identity', 'registration', 'publication', 'environment', 'failure', 'counts', 'readiness', 'timings'}
    result = {}
    for key, item in value.items():
        if key in strings and isinstance(item, str) and re.fullmatch(r'[A-Za-z0-9_./:+@= -]{1,512}', item):
            result[key] = item
        elif key in booleans and type(item) is bool:
            result[key] = item
        elif key in integers and type(item) is int and -1000 <= item <= 10**9:
            result[key] = item
        elif key in durations and type(item) in {float, int} and 0 <= item <= 86400:
            result[key] = item
        elif key in objects and isinstance(item, dict):
            result[key] = test03_project(item, depth + 1)
        elif key == 'workers' and isinstance(item, list) and len(item) <= 6:
            result[key] = [test03_project(row, depth + 1) for row in item]
        elif key == 'states_observed' and isinstance(item, list) and len(item) <= 20:
            result[key] = [state for state in item if state in {'REGISTERING', 'ARMED', 'REGISTRATION_BLOCKED'}]
        elif key == 'checks' and isinstance(item, list) and len(item) <= 1000:
            result['checks'] = len(item)
            result['checks_passed'] = sum(isinstance(row, dict) and row.get('passed') is True for row in item)
    return result



def test03_execution_project(value, depth=0):
    """Combine the existing binary evidence allowlist with parallel-run metadata."""
    if not isinstance(value, dict) or depth > 9:
        return {}
    clean = test02_project(value)
    clean.update(test03_project(value))
    strings = {'run_id', 'shared_ordering_clock', 'evidence', 'api_origin', 'admission_branch',
               'admission_commit', 'worker_id', 'slot', 'started_at', 'finished_at',
               'process_started_at', 'process_finished_at', 'frozen_environment_sha256',
               'resource_slice', 'measurement', 'started_at_utc', 'finished_at_utc', 'clock_domain', 'failure_code',
               'event', 'request_id', 'control_group', 'device', 'inode', 'lock_mode'}
    booleans = {'execution_enabled', 'all_six_overlap', 'concurrent_compilation_tested',
                'protocol_feeds_sent', 'preflight_only', 'oom_killed', 'includes_file_cache',
                'container_limits_verified', 'reference_pair_pass', 'complete_lifetime_peak', 'fault_suite_repeated',
                'audit_serialized', 'no_oom_delta'}
    integers = {'peak_compilers', 'feed_count', 'started_monotonic_ns', 'finished_monotonic_ns',
                'process_started_monotonic_ns', 'process_finished_monotonic_ns', 'memory_limit_bytes',
                'memory_swap_limit_bytes', 'tmpfs_limit_bytes', 'lean_heap_limit_mib',
                'parent_memory_limit_bytes', 'elapsed_ms', 'container_exit_code', 'peak_bytes',
                'sampled_peak_current_bytes', 'samples', 'started_monotonic_ms', 'finished_monotonic_ms', 'process_id',
                'container_elapsed_ms', 'cpu_limit_nanocpus', 'oom', 'oom_kill', 'oom_group_kill', 'audit_heap_limit_mib',
                'sequence', 'compiler_1_elapsed_ms', 'compiler_2_elapsed_ms', 'compiler_1_audit_elapsed_ms',
                'compiler_2_audit_elapsed_ms', 'client_exit_code', 'audit_lane_wait_ms', 'wait_ms',
                'acquired_monotonic_ms', 'released_monotonic_ms'}
    durations = {'overlap_duration_seconds', 'elapsed_seconds', 'registration_elapsed_seconds',
                 'registration_to_armed_seconds', 'registration_to_github_seconds', 'final_feed_queue_seconds',
                 'final_feed_to_lock_seconds', 'lock_to_stored_seconds', 'stored_to_reuse_seconds',
                 'reuse_to_github_seconds', 'final_feed_to_github_seconds'}
    objects = TEST02_OBJECT_FIELDS | {'concurrency', 'final_compiler_1', 'final_compiler_2', 'timings', 'resource_peak',
                                     'compile_timing', 'timing', 'observed_memory_events', 'parent_memory_events', 'audit_lane',
                                     'before', 'after', 'delta'}
    lists = TEST02_LIST_FIELDS | {'workers', 'compiler_intervals'}
    for key, item in value.items():
        if key in strings and isinstance(item, str) and re.fullmatch(r'[A-Za-z0-9_./:+@= -]{1,512}', item):
            clean[key] = item
        elif key in booleans and type(item) is bool:
            clean[key] = item
        elif key in integers and type(item) is int and 0 <= item <= 10**21:
            clean[key] = item
        elif key in {'oom', 'oom_kill', 'oom_group_kill', 'peak_bytes', 'sampled_peak_current_bytes'} and item is None:
            clean[key] = None
        elif key in durations and type(item) in {float, int} and 0 <= item <= 86400:
            clean[key] = item
        elif key in objects and isinstance(item, dict):
            clean[key] = test03_execution_project(item, depth + 1)
        elif key == 'final_events' and isinstance(item, list) and len(item) <= 10:
            clean[key] = [test03_execution_project(row, depth + 1) for row in item]
        elif key in lists and isinstance(item, list) and len(item) <= 256:
            if key not in {'axioms', 'allowed_axioms', 'checks'}:
                clean[key] = [test03_execution_project(row, depth + 1) for row in item]
    return clean


def test03_deployment_verified(markers, request):
    value = markers.get('TEST03_SETUP_DEPLOYMENT', {})
    workers = value.get('workers', [])
    return (value.get('schema') == 'test03-setup-deployment-v1' and value.get('status') == 'PASS' and
            value.get('source_revision') == request['source_revision'] and
            value.get('testboke_revision') == request['testboke_revision'] and
            value.get('execution_enabled') is False and value.get('lean_executed') is False and
            len(workers) == 6 and {row.get('slot') for row in workers} == {f'{i:02}' for i in range(1, 7)} and
            all(row.get('state') == 'healthy' and row.get('execution_enabled') is False and
                row.get('api_url') == 'http://127.0.0.1:' + str(19459 + int(row['slot'])) and
                row.get('admission_branch') == 'Test_branches_' + row['slot'] and
                HEX40.fullmatch(row.get('admission_commit', '')) and
                source_digest(row.get('api_image')) and source_digest(row.get('compiler_image'))
                for row in workers))


def test03_registration_verified(markers, request):
    value = markers.get('TEST03_REGISTRATION_REPORT', {})
    workers = value.get('workers', [])
    deployed = {row.get('slot'): row for row in markers.get('TEST03_SETUP_DEPLOYMENT', {}).get('workers', [])}
    if (value.get('schema') != 'test03-setup-registration-v1' or value.get('status') != 'PASS' or
            value.get('source_revision') != request['source_revision'] or
            value.get('testboke_revision') != request['testboke_revision'] or
            value.get('execution_enabled') is not False or value.get('lean_executed') is not False or
            value.get('feed_sent') is not False or value.get('checks', 0) <= 0 or
            value.get('checks_passed') != value.get('checks') or len(workers) != 6 or
            {row.get('slot') for row in workers} != {f'{i:02}' for i in range(1, 7)}):
        return False
    for key in ['registration_id', 'lease_id']:
        identities = [row.get(key) for row in workers]
        if not all(uuid_value(item) for item in identities) or len(set(identities)) != 6:
            return False
    return all(row.get('state') == 'ARMED' and row.get('execution_enabled') is False and
               row.get('worker_id') == 'test03-worker-' + row['slot'] and row.get('compiler_ready') is True and
               row.get('attempt_count') == 0 and row.get('feed_request_count') == 0 and
               row.get('finalization_count') == 0 and
               row.get('success_lock_count') == 0 and row.get('binary_count') == 0 and
               row.get('api_url') == 'http://127.0.0.1:' + str(19459 + int(row['slot'])) and
               row.get('admission_branch') == 'Test_branches_' + row['slot'] and
               HEX40.fullmatch(row.get('admission_commit', '')) and
               row.get('admission_commit') == deployed.get(row['slot'], {}).get('admission_commit') and
               source_digest(row.get('registration_binding_sha256')) for row in workers)




def no_oom_event_delta(value):
    if not isinstance(value, dict):
        return False
    before, after, delta = (value.get(key) for key in ['before', 'after', 'delta'])
    if not all(isinstance(item, dict) for item in [before, after, delta]):
        return False
    keys = set(before)
    return ({'oom', 'oom_kill'} <= keys <= {'oom', 'oom_kill', 'oom_group_kill'} and
            set(after) == keys and set(delta) == keys and
            all(type(before[key]) is int and before[key] >= 0 and type(after[key]) is int and after[key] >= 0 and
                type(delta[key]) is int and delta[key] == 0 and after[key] - before[key] == delta[key] for key in keys))


def test03_execution_memory_verified(markers, request):
    value = markers.get('TEST03_EXECUTION_MEMORY', {})
    group = value.get('control_group', '')
    return (value.get('schema') == 'test03-execution-memory-v1' and value.get('status') == 'PASS' and
            value.get('source_revision') == request['source_revision'] and
            value.get('testboke_revision') == request['testboke_revision'] and
            value.get('run_id') == 'TEST03-RUN-20261126-01' and value.get('resource_slice') == 'spinal-test03.slice' and
            value.get('parent_memory_limit_bytes') == 12884901888 and value.get('client_exit_code') == 0 and
            value.get('no_oom_delta') is True and isinstance(group, str) and
            re.fullmatch(r'/(?:[A-Za-z0-9_.-]+/)*spinal-test03\.slice', group) is not None and
            '..' not in group.split('/') and no_oom_event_delta(value))


def test03_resource_probe_verified(probe, request, image):
    cases = probe.get('preflight', {}).get('negative_audit_cases', [])
    return (source_digest(image) and probe.get('image_digest') == image and
            probe.get('schema') == 'test03-resource-probe-v1' and probe.get('status') == 'PASS' and
            probe.get('source_revision') == request['source_revision'] and probe.get('simulation') is False and
            probe.get('lean_executed') is True and probe.get('protocol_feeds_sent') is False and
            probe.get('preflight_only') is True and probe.get('certified_admission') is False and
            probe.get('container_limits_verified') is True and
            probe.get('container_exit_code') == 0 and probe.get('oom_killed') is False and
            probe.get('memory_limit_bytes') == 4294967296 and probe.get('memory_swap_limit_bytes') == 4294967296 and
            probe.get('tmpfs_limit_bytes') == 536870912 and probe.get('lean_heap_limit_mib') == 1024 and
            probe.get('audit_heap_limit_mib') == 4096 and probe.get('audit_serialized') is True and
            no_oom_event_delta(probe.get('parent_memory_events')) and
            probe.get('resource_slice') == 'spinal-test03.slice' and probe.get('parent_memory_limit_bytes') == 12884901888 and
            all(source_digest(probe.get(key)) for key in ['frozen_environment_sha256', 'environment_sha256',
                'dependency_lock_sha256', 'target_type_sha256']) and probe.get('preflight', {}).get('status') == 'PASS' and
            probe.get('preflight', {}).get('reference_pair_pass') is True and
            len(cases) == 2 and {case.get('case') for case in cases} == {'missing_target', 'sorry_target'} and
            all(case.get('passed') is True and case.get('compile_exit_code') == 0 and case.get('audit_status') == 'FAIL'
                for case in cases))


def test03_execution_deployment_verified(markers, request):
    value = markers.get('TEST03_EXECUTION_DEPLOYMENT', {})
    probe = markers.get('TEST03_RESOURCE_PROBE', {})
    workers = value.get('workers', [])
    return (value.get('schema') == 'test03-execution-deployment-v1' and value.get('status') == 'PASS' and
            value.get('source_revision') == request['source_revision'] and
            value.get('testboke_revision') == request['testboke_revision'] and
            value.get('run_id') == 'TEST03-RUN-20261126-01' and value.get('execution_enabled') is True and
            value.get('lean_executed') is True and value.get('protocol_feeds_sent') is False and
            value.get('preflight_only') is True and len(workers) == 6 and
            {row.get('slot') for row in workers} == {f'{i:02}' for i in range(1, 7)} and
            all(row.get('state') == 'healthy' and row.get('execution_enabled') is True and
                row.get('api_url') == 'http://127.0.0.1:' + str(19459 + int(row['slot'])) and
                row.get('admission_branch') == 'Test_branches_' + row['slot'] and
                HEX40.fullmatch(row.get('admission_commit', '')) and source_digest(row.get('api_image')) and
                source_digest(row.get('compiler_image')) and row['compiler_image'] == probe.get('image_digest')
                for row in workers) and
            test03_resource_probe_verified(probe, request, workers[0].get('compiler_image')))


def test03_execution_preflight_verified(markers, request):
    value = markers.get('TEST03_EXECUTION_PREFLIGHT', {})
    return (value.get('schema') == 'test03-execution-preflight-v1' and value.get('status') == 'PASS' and
            value.get('source_revision') == request['source_revision'] and
            value.get('testboke_revision') == request['testboke_revision'] and
            value.get('run_id') == 'TEST03-RUN-20261126-01' and value.get('lean_executed') is True and
            value.get('protocol_feeds_sent') is False and
            test03_resource_probe_verified(markers.get('TEST03_RESOURCE_PROBE', {}), request, value.get('compiler_image')))


def test03_e2e_verified(markers, request):
    value = markers.get('TEST03_E2E_REPORT', {})
    workers = value.get('workers', [])
    concurrency = value.get('concurrency', {})
    intervals = concurrency.get('compiler_intervals', [])
    if (value.get('schema') != 'test03-concurrent-e2e-v1' or not test02_checks_pass(value) or
            not test03_execution_memory_verified(markers, request) or
            value.get('source_revision') != request['source_revision'] or
            value.get('testboke_revision') != request['testboke_revision'] or
            value.get('run_id') != 'TEST03-RUN-20261126-01' or value.get('execution_enabled') is not True or
            value.get('lean_executed') is not True or value.get('simulation') is not False or value.get('e2e_pass') is not True or
            value.get('worker_checks', 0) <= 0 or value.get('worker_checks_passed') != value['worker_checks'] or
            len(workers) != 6 or {row.get('slot') for row in workers} != {f'{i:02}' for i in range(1, 7)} or
            len(intervals) != 6 or {row.get('slot') for row in intervals} != {f'{i:02}' for i in range(1, 7)} or
            concurrency.get('shared_ordering_clock') != 'authorized-netcup-host-monotonic' or
            concurrency.get('evidence') != 'AUTHENTICATED_COMPILER_PROCESS_INTERVALS' or
            concurrency.get('compiler_id') != 'compiler_1' or concurrency.get('submission_index') != 12 or
            concurrency.get('peak_compilers') != 6 or concurrency.get('all_six_overlap') is not True):
        return False
    starts, finishes, identities = [], [], {key: set() for key in ['registration', 'lease', 'worker', 'attempt',
        'job', 'branch', 'container', 'environment', 'lock', 'artifact', 'object', 'commit']}
    by_slot = {row['slot']: row for row in workers}
    for interval in intervals:
        row = by_slot[interval['slot']]
        slot = row['slot']
        lock = row.get('success_lock', {})
        binding = lock.get('common_binding') or lock.get('binding') or {}
        publication = row.get('publication', {})
        compiler = row.get('final_compiler_1', {})
        timing = interval.get('compile_timing', {})
        branch = 'Test_branches_' + slot + '_result_' + row.get('registration_id', '')
        expected = {'source_revision': request['source_revision'], 'testboke_revision': row.get('admission_commit')}
        if (not test02_e2e_verified({'TEST02_E2E_REPORT': row}, expected, publication_branch=branch) or
                row.get('feed_count') != 12 or row.get('admission_branch') != 'Test_branches_' + slot or
                not HEX40.fullmatch(row.get('admission_commit', '')) or
                row.get('api_url') != 'http://127.0.0.1:' + str(19459 + int(slot)) or
                publication.get('base_branch') != row['admission_branch'] or
                publication.get('run_id') != value['run_id'] or
                publication.get('receipt', {}).get('base_branch') != row['admission_branch'] or
                publication.get('receipt', {}).get('run_id') != value['run_id'] or
                binding.get('worker_instance_id') != row.get('worker_id') or
                not isinstance(binding.get('container_identity'), str) or not binding['container_identity'] or
                not uuid_value(binding.get('lease_id')) or
                interval.get('attempt_id') != binding.get('attempt_id') or
                interval.get('job_id') != compiler.get('job_id') or not uuid_value(interval.get('job_id')) or
                interval.get('receipt_sha256') != lock.get('compiler_1_receipt_sha256') or
                interval.get('receipt_sha256') != compiler.get('receipt_sha256') or
                compiler.get('receipt_hash_verified') is not True or compiler.get('binding') != binding or
                compiler.get('compiler_id') != 'compiler_1' or compiler.get('outcome') != 'PASS' or
                timing != compiler.get('compile_timing') or
                timing.get('clock_domain') != 'authorized-netcup-host-monotonic'):
            return False
        start, finish = timing.get('started_monotonic_ms'), timing.get('finished_monotonic_ms')
        if type(start) is not int or type(finish) is not int or not 0 < start < finish:
            return False
        starts.append(start); finishes.append(finish)
        for key, identity in [('registration', row['registration_id']), ('lease', binding['lease_id']),
                ('worker', row['worker_id']), ('attempt', binding['attempt_id']), ('job', interval['job_id']), ('branch', branch),
                ('container', binding['container_identity']), ('environment', binding['environment_sha256']),
                ('lock', lock['success_lock_sha256']), ('artifact', row['artifact']['artifact_id']),
                ('object', row['artifact']['object_sha256']), ('commit', publication['receipt']['commit_sha'])]:
            identities[key].add(identity)
    overlap = (min(finishes) - max(starts)) / 1000
    reported = concurrency.get('overlap_duration_seconds')
    return (all(len(values) == 6 for values in identities.values()) and overlap > 0 and
            type(reported) in {float, int} and abs(reported - overlap) <= 0.000001)



def test03_execution_diagnostic_summary(value, revision):
    if (value.get('schema') != 'test03-execution-diagnostic-v1' or value.get('status') != 'PASS' or
            value.get('source_revision') != revision or value.get('read_only') is not True or
            value.get('new_lean_execution') is not False or value.get('runtime_mutated') is not False or
            not isinstance(value.get('attempt_name'), str) or
            not re.fullmatch(r'attempt-[0-9a-f]{32}', value['attempt_name'])):
        return None
    result = test03_execution_project(value)
    result.update(relay_projection=True, read_only=True, new_lean_execution=False, runtime_mutated=False,
                  attempt_name=value['attempt_name'])
    def tail(lines):
        if (isinstance(lines, list) and len(lines) <= 15 and all(isinstance(line, str) and
                '\n' not in line and '\r' not in line for line in lines) and
                len('\n'.join(lines).encode('utf-8')) <= 4096):
            return lines
        return []
    result['report'] = test03_execution_project(value.get('report'))
    result['reference'] = test03_execution_project(value.get('reference'))
    for key in ['present', 'receipt_hash_verified', 'timed_out']:
        if type((value.get('reference') or {}).get(key)) is bool:
            result['reference'][key] = value['reference'][key]
    result['reference']['tail'] = tail((value.get('reference') or {}).get('tail'))
    for key in ['stdout', 'stderr']:
        log = value.get(key) or {}
        result[key] = {'present': log.get('present') is True, 'tail': tail(log.get('tail'))}
        if type(log.get('size_bytes')) is int and 0 <= log['size_bytes'] <= 10**12:
            result[key]['size_bytes'] = log['size_bytes']
    def numbers(source, fields):
        if not isinstance(source, dict):
            return {}
        return {key: source[key] for key in fields if type(source.get(key)) is int and 0 <= source[key] <= 10**15}
    result['host_memory'] = numbers(value.get('host_memory'), ['MemTotal_kib','MemAvailable_kib','SwapTotal_kib','SwapFree_kib'])
    group = value.get('cgroup') or {}
    result['cgroup'] = numbers(group, ['current_bytes'])
    result['cgroup']['memory_stat'] = numbers(group.get('memory_stat'), ['anon', 'file', 'inactive_file'])
    result['cgroup']['memory_events'] = numbers(group.get('memory_events'), ['oom', 'oom_kill', 'oom_group_kill'])
    return result


def projected_marker(marker, value, revision):
    if not isinstance(value, dict):
        return None
    projected = {'relay_projection': True}
    if marker == 'API_DOCS_DEPLOYMENT':
        return api_docs_deployment_summary(value, revision)
    if marker == 'API_DOCS_PREFLIGHT':
        return api_docs_preflight_summary(value, revision)
    if marker == 'FEED_CONTRACT_REGRESSION':
        if value.get('schema') != 'feed-contract-regression-v1' or value.get('source_revision') != revision:
            return None
        result = test_summary(value)
        result.update(relay_projection=True, schema='feed-contract-regression-v1', source_revision=revision)
        for key in ['lean_executed', 'runtime_changed', 'isolated_state', 'uses_test_doubles']:
            if type(value.get(key)) is bool:
                result[key] = value[key]
        failure = safe_failure(value)
        if failure:
            result['failure'] = failure
        return result
    if marker == 'TEST03_EXECUTION_DIAGNOSTIC':
        return test03_execution_diagnostic_summary(value, revision)
    if marker in {'TEST03_EXECUTION_DEPLOYMENT', 'TEST03_E2E_REPORT', 'TEST03_EXECUTION_FAILURE', 'TEST03_RESOURCE_PROBE', 'TEST03_EXECUTION_PREFLIGHT', 'TEST03_EXECUTION_MEMORY'}:
        if marker != 'TEST03_EXECUTION_FAILURE' and value.get('source_revision') != revision:
            return None
        result = test03_execution_project(value)
        result.update(relay_projection=True, source_revision=revision)
        if marker == 'TEST03_E2E_REPORT':
            for raw, projected in zip(value.get('workers', []), result.get('workers', [])):
                for key in ['final_compiler_1', 'final_compiler_2']:
                    raw_receipt = raw.get(key) if isinstance(raw, dict) else None
                    clean_receipt = projected.get(key)
                    if isinstance(raw_receipt, dict) and isinstance(clean_receipt, dict):
                        payload = {name: item for name, item in raw_receipt.items() if name != 'receipt_sha256'}
                        verified = raw_receipt.get('receipt_sha256') == 'sha256:' + hashlib.sha256(canonical(payload)).hexdigest()
                        clean_receipt['receipt_hash_verified'] = verified
                        projected[key] = clean_receipt
        return result
    if marker in {'TEST03_SETUP_DEPLOYMENT', 'TEST03_REGISTRATION_REPORT', 'TEST03_SETUP_FAILURE'}:
        if marker != 'TEST03_SETUP_FAILURE' and value.get('source_revision') != revision:
            return None
        result = test03_project(value)
        result.update(relay_projection=True, source_revision=revision)
        return result
    if marker == 'TEST02_TIMING_OBSERVATION':
        return timing_observation_summary(value, revision)
    if marker == 'TEST02_SERVICE_DIAGNOSTIC':
        return service_diagnostic_summary(value, revision)
    if marker == 'TEST02_COMPILER_FAILURE':
        if (value.get('status') != 'FAIL' or value.get('stage') not in
                {'preflight', 'reuse', 'serve', 'startup'} or
                not isinstance(value.get('error_code'), str) or
                not re.fullmatch(r'[A-Z0-9_]{1,80}', value['error_code']) or
                not isinstance(value.get('operation'), str) or
                not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,60}', value['operation'])):
            return None
        clean = {name: value[name] for name in ['status', 'stage', 'error_code', 'operation']}
        clean.update(relay_projection=True, source_revision=revision)
        if type(value.get('errno')) is int and 0 <= value['errno'] <= 4096:
            clean['errno'] = value['errno']
        return clean
    if marker == 'TEST02_DEPLOYMENT_FAILURE':
        if value.get('stage') not in {'setup', 'foundation', 'images', 'dependencies', 'preflight', 'services', 'delivery', 'verification'} or type(value.get('exit_code')) is not int:
            return None
        return {'relay_projection': True, 'source_revision': revision, 'stage': value['stage'], 'exit_code': value['exit_code']}
    if marker == 'TEST02_COMPILER_PREFLIGHT':
        result = test02_project(value)
        result.update(relay_projection=True, source_revision=revision)
        if value.get('status') == 'FAIL' and value.get('stage') == 'reference_probe':
            lines = value.get('tail')
            if isinstance(lines, list) and len(lines) <= 15 and all(isinstance(x, str) and len(x) <= 2000 and '\n' not in x and '\r' not in x for x in lines):
                result['tail'] = lines
        return result
    if marker in {'DUMMY_LAB_TRANSPORT', 'DUMMY_LAB_DEPLOYMENT', 'TESTBOKE_E2E_REPORT'}:
        if value.get('source_revision') != revision:
            return None
        projected['source_revision'] = revision
    if marker in {'TEST02_DEPLOYMENT', 'TEST02_PREFLIGHT', 'TEST02_E2E_REPORT', 'TEST02_FAULT_REPORT',
                  'TEST02_RESTART_VERIFICATION', 'TEST02_HISTORY_REPORT'}:
        return test02_marker(marker, value, revision)
    if marker == 'TEST02_ENVIRONMENT':
        return environment_summary(value, revision)
    if marker == 'SUCCESS_LOCK_TEST_REPORT':
        projected.update(matrix_summary(value))
    elif marker == 'TESTBOKE_E2E_REPORT':
        projected.update(testboke_summary(value))
    elif marker in {'PUBLICATION_TEST_REPORT', 'TESTBOKE_PUBLISHER_TEST_REPORT'}:
        projected.update(test_summary(value))
        failure = safe_failure(value)
        if failure:
            projected['failure'] = failure
    elif marker in {'DUMMY_LAB_TRANSPORT', 'BINARY_STORE_TEST_REPORT'}:
        projected.update(test_summary(value))
    elif marker == 'DUMMY_RUNTIME_ARCHIVE_STORED':
        if value.get('source_revision') != revision:
            return None
        projected['source_revision'] = revision
        projected.update(archive_summary(value))
    elif marker == 'DUMMY_LAB_DEPLOYMENT':
        projected['test_result'] = test_summary(value.get('test_result'))
        projected['success_lock_test'] = matrix_summary(value.get('success_lock_test'))
        projected['publication_test'] = test_summary(value.get('publication_test'))
        projected['publisher_test'] = test_summary(value.get('publisher_test'))
        projected.update(digest_fields(value, ['docker_image_archive_sha256']))
        if value.get('api_url') == 'http://127.0.0.1:19436':
            projected['api_url'] = value['api_url']
        containers = []
        if isinstance(value.get('containers'), list):
            for item in value['containers'][:3]:
                if not isinstance(item, dict) or item.get('service') not in {'api', 'compiler', 'binary-store'}:
                    continue
                clean = {'service': item['service']}
                for name, choices in [('state', {'running', 'exited', 'created', 'restarting'}),
                                      ('health', {'healthy', 'unhealthy', 'starting'}),
                                      ('user', {'10001:10001'})]:
                    if item.get(name) in choices:
                        clean[name] = item[name]
                if type(item.get('read_only')) is bool:
                    clean['read_only'] = item['read_only']
                if isinstance(item.get('image'), str) and re.fullmatch(r'sha256:[0-9a-f]{64}', item['image']):
                    clean['image'] = item['image']
                containers.append(clean)
        projected['containers'] = containers
        store = value.get('binary_store')
        if isinstance(store, dict):
            projected['binary_store'] = {'test_result': test_summary(store.get('test_result')),
                                         'runtime_archive': archive_summary(store.get('runtime_archive'))}
            if store.get('url') == 'http://127.0.0.1:19437':
                projected['binary_store']['url'] = store['url']
            if store.get('certified_admission') is False:
                projected['binary_store']['certified_admission'] = False
    for name in ['simulation', 'lean_executed', 'real_success_snap', 'proof_verified', 'certified_admission']:
        if type(value.get(name)) is bool:
            projected[name] = value[name]
    return projected


def emit_markers(output, revision):
    allowed = {'DUMMY_LAB_DEPLOYMENT', 'DUMMY_LAB_TRANSPORT',
               'DUMMY_RUNTIME_ARCHIVE_STORED', 'BINARY_STORE_TEST_REPORT', 'SUCCESS_LOCK_TEST_REPORT',
               'TESTBOKE_E2E_REPORT', 'PUBLICATION_TEST_REPORT', 'TESTBOKE_PUBLISHER_TEST_REPORT',
               'TEST02_ENVIRONMENT', 'TEST02_DEPLOYMENT', 'TEST02_PREFLIGHT',
               'TEST02_E2E_REPORT', 'TEST02_FAULT_REPORT', 'TEST02_RESTART_VERIFICATION', 'TEST02_HISTORY_REPORT',
               'TEST02_COMPILER_PREFLIGHT', 'TEST02_COMPILER_FAILURE', 'TEST02_DEPLOYMENT_FAILURE',
               'TEST02_SERVICE_DIAGNOSTIC', 'TEST02_TIMING_OBSERVATION',
               'TEST03_SETUP_DEPLOYMENT', 'TEST03_REGISTRATION_REPORT', 'TEST03_SETUP_FAILURE',
               'TEST03_EXECUTION_DEPLOYMENT', 'TEST03_E2E_REPORT', 'TEST03_EXECUTION_FAILURE', 'TEST03_RESOURCE_PROBE', 'TEST03_EXECUTION_PREFLIGHT',
               'TEST03_EXECUTION_DIAGNOSTIC', 'TEST03_EXECUTION_MEMORY', 'FEED_CONTRACT_REGRESSION', 'API_DOCS_PREFLIGHT', 'API_DOCS_DEPLOYMENT'}
    emitted = {}
    for line in output.splitlines():
        name, separator, raw = line.partition('=')
        if not separator or name not in allowed:
            continue
        try:
            value = json.loads(raw, object_pairs_hook=unique_object)
            projected = projected_marker(name, value, revision)
        except (ValueError, TypeError, Obstruction):
            continue
        if projected is not None:
            print(name + '=' + json.dumps(projected, sort_keys=True))
            emitted[name] = projected
    return emitted


def deployment_verified(markers):
    value = markers.get('DUMMY_LAB_DEPLOYMENT', {})
    workflow = value.get('test_result', {})
    store = value.get('binary_store', {})
    storage_test = store.get('test_result', {})
    archive = store.get('runtime_archive', {})
    lock_test = value.get('success_lock_test', {})
    transport = markers.get('DUMMY_LAB_TRANSPORT', {})
    containers = value.get('containers', [])
    return (workflow.get('status') == 'PASS' and workflow.get('history_verification') == 'PASS' and
            bool(success_lock_summary(workflow.get('success_lock'))) and
            lock_test.get('status') == 'PASS' and lock_test.get('checks', 0) > 0 and
            lock_test.get('checks_passed') == lock_test.get('checks') and
            len(lock_test.get('cases', [])) == len(LOCK_CASES) and
            {case.get('case') for case in lock_test.get('cases', [])} == LOCK_CASES and
            all(case.get('passed') is True for case in lock_test.get('cases', [])) and
            transport.get('status') == 'PASS' and transport.get('checks', 0) > 0 and
            transport.get('checks_passed') == transport.get('checks') and
            storage_test.get('status') == 'PASS' and storage_test.get('history_verification') == 'PASS' and
            archive.get('status') == 'PASS' and archive.get('readback_verified') is True and
            archive.get('certified') is False and archive.get('eligible_for_supply') is False and
            store.get('certified_admission') is False and value.get('lean_executed') is False and
            value.get('real_success_snap') is False and len(containers) == 3 and
            {item['service'] for item in containers} == {'api', 'compiler', 'binary-store'} and
            all(item.get('state') == 'running' and item.get('health') == 'healthy' for item in containers) and
            HEX64.fullmatch(value.get('docker_image_archive_sha256', '')) is not None and
            archive.get('object_sha256') == value.get('docker_image_archive_sha256'))


def testboke_verified(markers, request):
    value = markers.get('TESTBOKE_E2E_REPORT', {})
    regression = markers.get('PUBLICATION_TEST_REPORT', {})
    publisher_regression = markers.get('TESTBOKE_PUBLISHER_TEST_REPORT', {})
    deployment = markers.get('DUMMY_LAB_DEPLOYMENT', {})
    lock = success_lock_summary(value.get('success_lock'))
    artifact = value.get('artifact', {})
    publication = value.get('publication', {})
    receipt = publication.get('receipt', {})
    attempts = value.get('observed_attempts', [])
    chronology = value.get('chronology', {})
    sequences = [chronology.get(name) for name in ['success_lock_sequence', 'terminal_sequence',
                 'artifact_stored_sequence', 'publication_queued_sequence', 'published_sequence']]
    if not lock or len(attempts) != 12 or not all(type(x) is int for x in sequences):
        return False
    return (value.get('status') == 'PASS' and value.get('checks', 0) > 0 and
            value.get('checks_passed') == value.get('checks') and
            value.get('source_revision') == request['source_revision'] and
            value.get('testboke_base_commit') == request['testboke_revision'] and
            value.get('simulation') is True and value.get('lean_executed') is False and
            value.get('proof_verified') is False and value.get('real_success_snap') is False and
            value.get('github_published') is True and value.get('binary_published') is False and
            value.get('e2e_pass') is True and value.get('client_github_access') is False and
            value.get('publisher_trigger_requested') is False and
            value.get('registration_id') == lock['registration_id'] and
            source_digest(value.get('registration_binding_sha256')) and
            artifact.get('state') == 'STORED' and artifact.get('classification') == 'DUMMY' and
            artifact.get('certified') is False and artifact.get('eligible_for_supply') is False and
            artifact.get('attempt_id') == lock['attempt_id'] and
            HEX64.fullmatch(artifact.get('artifact_id', '')) is not None and
            HEX64.fullmatch(artifact.get('object_sha256', '')) is not None and
            publication.get('state') == 'PUBLISHED' and
            publication.get('publication_id') == lock['attempt_id'] and
            source_digest(publication.get('payload_sha256')) and
            publication.get('repository') == 'randogelist/Testboke' and
            publication.get('base_branch') == 'main' and
            publication.get('base_commit') == request['testboke_revision'] and
            publication.get('provider_commit') == request['source_revision'] and
            publication.get('branch') == 'test/case016-' + lock['registration_id'] and
            receipt.get('repository') == publication['repository'] and
            receipt.get('branch') == publication['branch'] and
            receipt.get('base_commit') == publication['base_commit'] and
            receipt.get('source_sha256') == lock['source_sha256'] and
            receipt.get('artifact_id') == artifact['artifact_id'] and
            receipt.get('readback_verified') is True and
            HEX40.fullmatch(receipt.get('commit_sha', '')) is not None and
            HEX40.fullmatch(receipt.get('tree_sha', '')) is not None and
            [item.get('submission_index') for item in attempts] == list(range(1, 13)) and
            [item.get('outcome') for item in attempts] == ['FAIL'] * 11 + ['PASS'] and
            attempts[-1].get('attempt_id') == lock['attempt_id'] and
            attempts[-1].get('source_sha256') == lock['source_sha256'] and
            all(left < right for left, right in zip(sequences, sequences[1:])) and
            uuid_value(chronology.get('ordering_domain')) and
            regression.get('status') == 'PASS' and regression.get('checks', 0) > 0 and
            regression.get('checks_passed') == regression.get('checks') and
            publisher_regression.get('status') == 'PASS' and publisher_regression.get('checks', 0) > 0 and
            publisher_regression.get('checks_passed') == publisher_regression.get('checks') and
            deployment.get('publication_test') == test_summary(regression) and
            deployment.get('publisher_test') == test_summary(publisher_regression))


def main():
    receipt = {'schema': 'root-admin-relay-v1', 'state': 'OBSTRUCTED',
               'root_probe_verified': False, 'deployment_verified': False, 'credentials_logged': False}
    try:
        require(socket.gethostname().split('.')[0] == 'v2202607376101477840' and
                pwd.getpwuid(os.getuid()).pw_name == 'spinal-runner' and os.getuid() != 0,
                'DESIGNATED_NETCUP_RUNNER_REQUIRED')
        commit = os.environ.get('ROOT_ADMIN_RELAY_COMMIT', '')
        run_id = os.environ.get('ROOT_ADMIN_RELAY_RUN_ID', '')
        attempt = os.environ.get('ROOT_ADMIN_RELAY_RUN_ATTEMPT', '')
        require(HEX40.fullmatch(commit) and run_id.isdecimal() and attempt.isdecimal() and
                os.environ.get('ROOT_ADMIN_RELAY_EVENT') in {'push', 'workflow_dispatch'},
                'AUTHENTICATED_WORKFLOW_CONTEXT_REQUIRED')
        receipt.update(relay_commit=commit, github_run_id=run_id, github_run_attempt=attempt)
        request, request_digest = request_file()
        receipt.update(request_id=request['request_id'], request_file_sha256=request_digest,
                       source_revision=request['source_revision'], operation=request['operation'],
                       observe_only=request.get('observe_only', False))
        if request['operation'] == 'RUN_TESTBOKE_E2E':
            receipt['testboke_revision'] = request['testboke_revision']
            receipt['testboke_verified'] = False
        if request['operation'] == 'PROBE_TEST02_ENVIRONMENT':
            receipt['environment_probe_verified'] = False
        if request['operation'] == 'PROBE_API_DOCS':
            receipt['api_docs_preflight_verified'] = False
        if request['operation'] == 'DEPLOY_API_DOCS':
            receipt['docs_deployment_verified'] = False
        if request['operation'] == 'DIAGNOSE_TEST02_LAB':
            receipt['service_diagnostic_verified'] = False
        if request['operation'] == 'OBSERVE_TEST02_TIMINGS':
            receipt['timing_observation_verified'] = False
        if request['operation'] == 'CHECK_FEED_CONTRACT':
            receipt['feed_contract_verified'] = False
        if request['operation'] == 'DIAGNOSE_TEST03_EXECUTION':
            receipt.update(testboke_revision=request['testboke_revision'], test03_execution_diagnostic_verified=False)
        if request['operation'] == 'DEPLOY_TEST03_SETUP':
            receipt.update(testboke_revision=request['testboke_revision'], test03_setup_verified=False,
                           test03_deployment_verified=False, test03_registration_verified=False,
                           test03_execution_enabled=False)
        if request['operation'] in {'PROBE_TEST03_EXECUTION', 'DEPLOY_TEST03_EXECUTION', 'RUN_TEST03_E2E'}:
            receipt.update(testboke_revision=request['testboke_revision'], test03_execution_deployment_verified=False,
                           test03_execution_preflight_verified=False, test03_execution_memory_verified=False,
                           test03_e2e_verified=False, test03_execution_enabled=True,
                           test03_run_id='TEST03-RUN-20261126-01')
        if request['operation'] in {'DEPLOY_TEST02_LAB', 'RUN_TEST02_E2E'}:
            receipt['testboke_revision'] = request['testboke_revision']
            receipt['test02_verified'] = False
        if request['operation'] == PILOT_OPERATION:
            receipt['pilot_verified'] = False
        if not request['enabled']:
            receipt['state'] = 'DISABLED'
            print('ROOT_ADMIN_RELAY=' + json.dumps(receipt, sort_keys=True))
            return 0
        port = read_port()
        client = Client(read_token(), port)
        receipt['admin_origin'] = client.origin
        body = deployment_body(request)
        if request.get('observe_only', False):
            accepted = {'request_id': body['request_id'],
                        'request_sha256': hashlib.sha256(canonical(body)).hexdigest(), 'state': 'QUEUED'}
            result = client.saved_job(accepted)
            receipt['request_sha256'] = accepted['request_sha256']
            receipt.update({name: result[name] for name in ['state', 'exit_code', 'timed_out', 'output_truncated']})
            receipt['admin_source_revision'] = result['source_revision']
            if request['operation'] == PILOT_OPERATION:
                receipt.update(root_probe_checked=False, job_submitted=False, observation_complete=True)
                if result['state'] not in {'RUNNING', 'QUEUED'}:
                    accept_prime_root_pilot(result, request, receipt)
                print('ROOT_ADMIN_RELAY=' + json.dumps(receipt, sort_keys=True))
                return 0
            receipt['diagnostic'] = failure_projection(result)
            markers = emit_markers(result['stdout'], request['source_revision'])
            receipt['emitted_markers'] = sorted(markers)
            receipt['observation_complete'] = True
            receipt['root_probe_checked'] = False
            receipt['job_submitted'] = False
            # This invocation reports a saved job; it does not claim a fresh deployment.
            print('ROOT_ADMIN_RELAY=' + json.dumps(receipt, sort_keys=True))
            return 0
        probe = {'request_id': request['request_id'] + '-root-check',
                 'argv': ['/usr/bin/id', '-u'], 'cwd': '/root', 'timeout_seconds': 10}
        code, _ = client.http('GET', '/admin/v1/jobs/' + probe['request_id'], authenticated=False)
        require(code == 401, 'ADMIN_AUTHENTICATION_GATE_FAILED')
        acceptance = client.submit(probe)
        result = client.observe(acceptance, 45)
        require(result['state'] == 'SUCCEEDED' and result['exit_code'] == 0 and
                result['timed_out'] is False and result['stdout'].strip() == '0' and
                result['output_truncated'] is False, 'ROOT_EXECUTION_PROBE_FAILED')
        require(client.submit(probe) == acceptance, 'ROOT_PROBE_REPLAY_MISMATCH')
        receipt['root_probe_verified'] = True
        receipt['root_probe_request_sha256'] = acceptance['request_sha256']
        acceptance = client.submit(body)
        receipt['request_sha256'] = acceptance['request_sha256']
        result = client.observe(acceptance, 660)
        receipt.update({name: result[name] for name in ['state', 'exit_code', 'timed_out', 'output_truncated']})
        receipt['admin_source_revision'] = result['source_revision']
        if request['operation'] == PILOT_OPERATION:
            accept_prime_root_pilot(result, request, receipt)
            print('ROOT_ADMIN_RELAY=' + json.dumps(receipt, sort_keys=True))
            return 0
        markers = emit_markers(result['stdout'], request['source_revision'])
        receipt['emitted_markers'] = sorted(markers)
        succeeded = (result['state'] == 'SUCCEEDED' and result['exit_code'] == 0 and
                     not result['timed_out'] and not result['output_truncated'])
        receipt['deployment_verified'] = bool(succeeded and deployment_verified(markers))
        complete = receipt['deployment_verified']
        if request['operation'] == 'RUN_TESTBOKE_E2E':
            receipt['testboke_verified'] = bool(succeeded and testboke_verified(markers, request))
            complete = complete and receipt['testboke_verified']
        if request['operation'] == 'PROBE_TEST02_ENVIRONMENT':
            observation = markers.get('TEST02_ENVIRONMENT', {})
            receipt['environment_probe_verified'] = bool(succeeded and observation.get('status') == 'PASS' and
                observation.get('source_revision') == request['source_revision'] and observation.get('read_only') is True and
                observation.get('lean_executed') is False and observation.get('host') == 'v2202607376101477840')
            complete = receipt['environment_probe_verified']
        if request['operation'] == 'PROBE_API_DOCS':
            observation = markers.get('API_DOCS_PREFLIGHT', {})
            receipt['api_docs_preflight_verified'] = bool(succeeded and
                observation.get('status') == 'PASS' and observation.get('source_revision') == request['source_revision'] and
                observation.get('read_only') is True and observation.get('runtime_mutated') is False and
                observation.get('lean_executed') is False and
                ((observation.get('schema') == 'api-docs-preflight-v1' and observation.get('api_requests_sent') is False) or
                 (observation.get('schema') == 'api-docs-preflight-v2' and observation.get('api_requests_sent') is True and
                  observation.get('docs_requests_sent') is True and observation.get('worker_operations_sent') is False)) and
                observation.get('credentials_read') is False and observation.get('host') == 'v2202607376101477840')
            complete = receipt['api_docs_preflight_verified']
        if request['operation'] == 'DEPLOY_TEST02_LAB':
            receipt['test02_deployment_verified'] = bool(succeeded and test02_deployment_verified(markers, request))
            receipt['deployment_verified'] = receipt['test02_deployment_verified']
            complete = receipt['test02_deployment_verified']
        elif request['operation'] == 'DEPLOY_API_DOCS':
            receipt['docs_deployment_verified'] = bool(succeeded and api_docs_deployment_verified(markers, request))
            receipt['deployment_verified'] = receipt['docs_deployment_verified']
            complete = receipt['docs_deployment_verified']
        elif request['operation'] == 'DIAGNOSE_TEST02_LAB':
            diagnostic = markers.get('TEST02_SERVICE_DIAGNOSTIC', {})
            receipt['service_diagnostic_verified'] = bool(succeeded and diagnostic.get('status') == 'PASS' and
                diagnostic.get('source_revision') == request['source_revision'] and
                diagnostic.get('read_only') is True and diagnostic.get('lean_executed') is False)
            complete = receipt['service_diagnostic_verified']
        elif request['operation'] == 'OBSERVE_TEST02_TIMINGS':
            timing = markers.get('TEST02_TIMING_OBSERVATION', {})
            receipt['timing_observation_verified'] = bool(succeeded and timing.get('status') == 'PASS' and
                timing.get('source_revision') == request['source_revision'] and timing.get('read_only') is True and
                timing.get('lean_executed') is False and timing.get('api_requests_sent') is False and
                timing.get('runtime_mutated') is False)
            complete = receipt['timing_observation_verified']
        elif request['operation'] == 'RUN_TEST02_E2E':
            receipt['test02_happy_verified'] = bool(test02_e2e_verified(markers, request))
            receipt['test02_faults_verified'] = bool(test02_faults_verified(markers, request))
            receipt['test02_history_verified'] = bool(test02_history_verified(markers, request))
            receipt['test02_verified'] = bool(succeeded and receipt['test02_happy_verified'] and
                receipt['test02_faults_verified'] and receipt['test02_history_verified'])
            complete = receipt['test02_verified']
        elif request['operation'] == 'DEPLOY_TEST03_SETUP':
            receipt['test03_deployment_verified'] = bool(test03_deployment_verified(markers, request))
            receipt['test03_registration_verified'] = bool(test03_registration_verified(markers, request))
            receipt['test03_setup_verified'] = bool(succeeded and receipt['test03_deployment_verified'] and
                                                    receipt['test03_registration_verified'])
            receipt['deployment_verified'] = receipt['test03_deployment_verified']
            complete = receipt['test03_setup_verified']
        elif request['operation'] == 'CHECK_FEED_CONTRACT':
            contract = markers.get('FEED_CONTRACT_REGRESSION', {})
            receipt['feed_contract_verified'] = bool(succeeded and
                contract.get('schema') == 'feed-contract-regression-v1' and contract.get('status') == 'PASS' and
                contract.get('source_revision') == request['source_revision'] and contract.get('checks', 0) > 0 and
                contract.get('checks_passed') == contract.get('checks') and contract.get('lean_executed') is False and
                contract.get('runtime_changed') is False and contract.get('isolated_state') is True and
                contract.get('uses_test_doubles') is True)
            complete = receipt['feed_contract_verified']
        elif request['operation'] == 'DIAGNOSE_TEST03_EXECUTION':
            diagnostic = markers.get('TEST03_EXECUTION_DIAGNOSTIC', {})
            receipt['test03_execution_diagnostic_verified'] = bool(succeeded and diagnostic.get('status') == 'PASS' and
                diagnostic.get('source_revision') == request['source_revision'] and diagnostic.get('testboke_revision') == request['testboke_revision'] and
                diagnostic.get('read_only') is True and diagnostic.get('new_lean_execution') is False and diagnostic.get('runtime_mutated') is False)
            complete = receipt['test03_execution_diagnostic_verified']
        elif request['operation'] == 'PROBE_TEST03_EXECUTION':
            receipt['test03_execution_preflight_verified'] = bool(succeeded and test03_execution_preflight_verified(markers, request))
            complete = receipt['test03_execution_preflight_verified']
        elif request['operation'] == 'DEPLOY_TEST03_EXECUTION':
            receipt['test03_execution_deployment_verified'] = bool(succeeded and test03_execution_deployment_verified(markers, request))
            receipt['deployment_verified'] = receipt['test03_execution_deployment_verified']
            complete = receipt['test03_execution_deployment_verified']
        elif request['operation'] == 'RUN_TEST03_E2E':
            receipt['test03_execution_memory_verified'] = bool(test03_execution_memory_verified(markers, request))
            receipt['test03_e2e_verified'] = bool(succeeded and test03_e2e_verified(markers, request))
            complete = receipt['test03_e2e_verified']
        if not succeeded:
            receipt['diagnostic'] = failure_projection(result)
        if succeeded and not complete:
            receipt['obstruction'] = 'DEPLOYMENT_EVIDENCE_MISSING_OR_INCOMPLETE'
        print('ROOT_ADMIN_RELAY=' + json.dumps(receipt, sort_keys=True))
        return 0 if complete else 1
    except Obstruction as error:
        receipt['obstruction'] = str(error)
    except Exception as error:
        receipt['obstruction'] = 'ROOT_ADMIN_RELAY_UNAVAILABLE'
        receipt['exception_type'] = type(error).__name__
    print('ROOT_ADMIN_RELAY=' + json.dumps(receipt, sort_keys=True))
    return 1


if __name__ == '__main__':
    raise SystemExit(main())


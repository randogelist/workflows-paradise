#!/usr/bin/env bash
# TESTBOKE_PUBLISHER_MANAGED: user-authorized test-branch publication service.
set -euo pipefail
test "$(hostname -s)" = v2202607376101477840
test "$(id -u)" = 0
publisher_script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
TESTBOKE_INSTALL_REPO=$(cd -- "$publisher_script_dir/../../.." && pwd)
TESTBOKE_INSTALL_REVISION=$(git -C "$TESTBOKE_INSTALL_REPO" rev-parse HEAD)
[[ "$TESTBOKE_INSTALL_REVISION" =~ ^[0-9a-f]{40}$ ]]
export TESTBOKE_INSTALL_REPO TESTBOKE_INSTALL_REVISION

python3 - <<'PY'
import os,pathlib,stat,subprocess,tempfile

revision=os.environ['TESTBOKE_INSTALL_REVISION']
repository=os.environ['TESTBOKE_INSTALL_REPO']

def regular(path):
 if path.exists() or path.is_symlink():
  info=path.lstat()
  if not stat.S_ISREG(info.st_mode) or info.st_uid!=0:
   raise SystemExit('Refusing unsafe existing Testboke publisher file')

def directory(path):
 path=pathlib.Path(path)
 if path.exists() or path.is_symlink():
  info=path.lstat()
  if not stat.S_ISDIR(info.st_mode) or info.st_uid!=0:
   raise SystemExit('Refusing unsafe existing Testboke publisher directory')
 else:path.mkdir(mode=0o700)
 path.chmod(0o700)
 return path

def replace_file(path,raw,mode=0o600):
 regular(path)
 fd,temporary=tempfile.mkstemp(prefix=path.name+'.',dir=path.parent)
 try:
  with os.fdopen(fd,'wb') as stream:
   stream.write(raw);stream.flush();os.fchmod(stream.fileno(),mode);os.fsync(stream.fileno())
  os.replace(temporary,path)
  descriptor=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
  try:os.fsync(descriptor)
  finally:os.close(descriptor)
 finally:
  if os.path.exists(temporary):os.unlink(temporary)

unit=pathlib.Path('/etc/systemd/system/spinal-testboke-publisher.service')
regular(unit)
if unit.exists() and '# TESTBOKE_PUBLISHER_MANAGED' not in unit.read_text():
 raise SystemExit('Refusing unrelated existing Testboke publisher unit')
if not unit.exists():
 value=subprocess.run(['systemctl','show','spinal-testboke-publisher.service','-p','LoadState','--value'],capture_output=True,text=True,check=False)
 if value.stdout.strip() not in {'','not-found'}:
  raise SystemExit('Refusing an existing publisher outside the managed unit path')
state=directory('/var/lib/spinal-testboke-publisher')
for name in ['publisher.lock','health.json']:regular(state/name)
install=directory('/opt/spinal-testboke-publisher')
releases=directory(install/'releases');release=directory(releases/revision)
source=subprocess.check_output(['git','-C',repository,'show',revision+':API/Docker_adapter/testboke_publisher/publisher.py'])
destination=release/'publisher.py';regular(destination)
if destination.exists() and destination.read_bytes()!=source:
 raise SystemExit('Refusing changed bytes in pinned publisher release')
replace_file(destination,source)
text=f'''# TESTBOKE_PUBLISHER_MANAGED: fixed Testboke DUMMY branch publisher.
[Unit]
Description=Spinal Testboke API-triggered test branch publisher
After=network.target docker.service

[Service]
Type=simple
User=root
Group=root
WorkingDirectory=/var/lib/spinal-testboke-publisher
Environment=TESTBOKE_PUBLISHER_REVISION={revision}
ExecStart=/usr/bin/python3 /opt/spinal-testboke-publisher/releases/{revision}/publisher.py
Restart=on-failure
RestartSec=2
UMask=0077
KillMode=control-group
TimeoutStopSec=10

[Install]
WantedBy=multi-user.target
'''
replace_file(unit,text.encode(),0o644)
PY

systemctl daemon-reload
systemctl enable spinal-testboke-publisher.service >/dev/null
systemctl restart spinal-testboke-publisher.service

python3 - <<'PY'
import datetime,json,os,pathlib,stat,subprocess,time
health=pathlib.Path('/var/lib/spinal-testboke-publisher/health.json')
for attempt in range(100):
 try:
  descriptor=os.open(health,os.O_RDONLY|os.O_NOFOLLOW)
  with os.fdopen(descriptor,'rb') as stream:
   info=os.fstat(stream.fileno());raw=stream.read(4097)
  if not stat.S_ISREG(info.st_mode) or info.st_uid!=0 or info.st_mode & 0o077 or len(raw)>4096:
   raise ValueError('health shape')
  value=json.loads(raw)
  pid=int(subprocess.check_output(['systemctl','show','spinal-testboke-publisher.service','-p','MainPID','--value'],text=True).strip())
  active=subprocess.run(['systemctl','is-active','--quiet','spinal-testboke-publisher.service'],check=False).returncode==0
  age=(datetime.datetime.now(datetime.timezone.utc)-datetime.datetime.fromisoformat(value['observed_at'])).total_seconds()
  if (value.get('status')!='ok' or value.get('service')!='testboke-publisher' or
      value.get('repository')!='randogelist/Testboke' or value.get('source_revision')!=os.environ['TESTBOKE_INSTALL_REVISION'] or
      value.get('api_authenticated') is not True or not active or pid<=0 or value.get('pid')!=pid or not 0<=age<10):
   raise ValueError('health identity')
  break
 except Exception:
  if attempt==99:raise SystemExit('TESTBOKE_PUBLISHER_INSTALL_FAILED: authenticated service did not become ready') from None
  time.sleep(0.1)
print('TESTBOKE_PUBLISHER_INSTALLED='+json.dumps({'service':'spinal-testboke-publisher.service',
 'state':'healthy','service_pid':pid,'source_revision':os.environ['TESTBOKE_INSTALL_REVISION'],
 'api_authenticated':True,'repository':'randogelist/Testboke','public_endpoint':False,
 'credentials_logged':False},sort_keys=True))
PY

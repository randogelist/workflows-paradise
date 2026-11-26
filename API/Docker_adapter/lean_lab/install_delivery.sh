#!/usr/bin/env bash
# TEST02_DELIVERY_MANAGED: API-owned binary delivery test service.
set -euo pipefail
test "$(hostname -s)" = v2202607376101477840
test "$(id -u)" = 0
delivery_script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
TEST02_INSTALL_REPO=$(cd -- "$delivery_script_dir/../../.." && pwd)
TEST02_INSTALL_REVISION=$(git -C "$TEST02_INSTALL_REPO" rev-parse HEAD)
[[ "$TEST02_INSTALL_REVISION" =~ ^[0-9a-f]{40}$ ]]
export TEST02_INSTALL_REPO TEST02_INSTALL_REVISION
python3 - <<'PY'
import json,os,pathlib,stat,subprocess,tempfile
root=pathlib.Path('/opt/spinal-test02')
revision=os.environ['TEST02_INSTALL_REVISION']

def regular(path):
 if path.exists() or path.is_symlink():
  info=path.lstat()
  if not stat.S_ISREG(info.st_mode) or info.st_uid!=0:raise SystemExit('Unsafe Test02 service file')

def directory(path):
 if path.exists() or path.is_symlink():
  info=path.lstat()
  if not stat.S_ISDIR(info.st_mode) or info.st_uid!=0:raise SystemExit('Unsafe Test02 service directory')
 else:path.mkdir(mode=0o700)
 path.chmod(0o700)
 return path

def replace(path,raw,mode):
 regular(path)
 fd,tmp=tempfile.mkstemp(prefix=path.name+'.',dir=path.parent)
 try:
  with os.fdopen(fd,'wb') as stream:
   stream.write(raw);stream.flush();os.fchmod(stream.fileno(),mode);os.fsync(stream.fileno())
  os.replace(tmp,path)
  fd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
  try:os.fsync(fd)
  finally:os.close(fd)
 finally:
  if os.path.exists(tmp):os.unlink(tmp)

directory(root);directory(root/'delivery');directory(root/'releases')
release=directory(root/'releases'/revision)
config=root/'delivery-config.json';regular(config)
if json.loads(config.read_text()).get('provider_commit')!=revision:raise SystemExit('Test02 provider pin mismatch')
source=subprocess.check_output(['git','-C',os.environ['TEST02_INSTALL_REPO'],'show',revision+':API/Docker_adapter/lean_lab/delivery.py'])
destination=release/'delivery.py';regular(destination)
if destination.exists() and destination.read_bytes()!=source:raise SystemExit('Test02 pinned source collision')
replace(destination,source,0o600)
unit=pathlib.Path('/etc/systemd/system/spinal-test02-delivery.service');regular(unit)
if unit.exists() and '# TEST02_DELIVERY_MANAGED' not in unit.read_text():raise SystemExit('Unrelated Test02 unit exists')
if not unit.exists():
 value=subprocess.run(['systemctl','show','spinal-test02-delivery.service','-p','LoadState','--value'],capture_output=True,text=True,check=False)
 if value.stdout.strip() not in {'','not-found'}:raise SystemExit('Unmanaged Test02 service exists')
content=f'''# TEST02_DELIVERY_MANAGED: exact binary storage/import/GitHub publication.
[Unit]
Description=Spinal Test02 automatic binary delivery
After=network.target docker.service

[Service]
Type=simple
User=root
Group=root
WorkingDirectory=/opt/spinal-test02/delivery
ExecStart=/usr/bin/python3 /opt/spinal-test02/releases/{revision}/delivery.py
Restart=on-failure
RestartSec=2
UMask=0077
KillMode=control-group
TimeoutStopSec=15

[Install]
WantedBy=multi-user.target
'''
replace(unit,content.encode(),0o644)
PY
systemctl daemon-reload
systemctl enable spinal-test02-delivery.service >/dev/null
systemctl restart spinal-test02-delivery.service
python3 - <<'PY'
import datetime,json,os,pathlib,stat,subprocess,time
path=pathlib.Path('/opt/spinal-test02/delivery/health.json')
for attempt in range(200):
 try:
  fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
  with os.fdopen(fd,'rb') as stream:
   info=os.fstat(stream.fileno());raw=stream.read(4097)
  if not stat.S_ISREG(info.st_mode) or info.st_uid!=0 or info.st_mode&0o077 or len(raw)>4096:raise ValueError()
  value=json.loads(raw);pid=int(subprocess.check_output(['systemctl','show','spinal-test02-delivery.service','-p','MainPID','--value'],text=True).strip())
  active=subprocess.run(['systemctl','is-active','--quiet','spinal-test02-delivery.service'],check=False).returncode==0
  age=(datetime.datetime.now(datetime.timezone.utc)-datetime.datetime.fromisoformat(value['observed_at'])).total_seconds()
  if value.get('status')!='ok' or value.get('service')!='test02-delivery' or value.get('provider_commit')!=os.environ['TEST02_INSTALL_REVISION'] or value.get('api_authenticated') is not True or not active or pid<=0 or value.get('pid')!=pid or not 0<=age<15:raise ValueError()
  break
 except Exception:
  if attempt==199:raise SystemExit('TEST02_DELIVERY_INSTALL_FAILED: authenticated service not ready') from None
  time.sleep(0.1)
print('TEST02_DELIVERY_INSTALLED='+json.dumps({'service':'spinal-test02-delivery.service','state':'healthy','pid':pid,'provider_commit':os.environ['TEST02_INSTALL_REVISION'],'api_authenticated':True,'public_endpoint':False},sort_keys=True))
PY

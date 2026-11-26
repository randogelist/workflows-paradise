#!/usr/bin/env bash
# TEST03_EXECUTION_DELIVERY_MANAGED: six run-scoped delivery handlers.
set -euo pipefail
test "$(hostname -s)" = v2202607376101477840
test "$(id -u)" = 0
[[ "${TEST03_RUN_ID:-}" =~ ^TEST03-RUN-[0-9]{8}-[0-9]{2}$ ]]
export TEST03_RUN_ID
delivery_script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
TEST03_INSTALL_REPO=$(cd -- "$delivery_script_dir/../../.." && pwd)
TEST03_INSTALL_REVISION=$(git -C "$TEST03_INSTALL_REPO" rev-parse HEAD)
[[ "$TEST03_INSTALL_REVISION" =~ ^[0-9a-f]{40}$ ]]
export TEST03_INSTALL_REPO TEST03_INSTALL_REVISION
python3 - <<'PY'
import hashlib,json,os,pathlib,re,stat,subprocess,tempfile
base=pathlib.Path('/opt/spinal-test03')
run_id=os.environ['TEST03_RUN_ID']
root=base/'executions'/run_id
revision=os.environ['TEST03_INSTALL_REVISION']
slots=[f'{i:02d}' for i in range(1,7)]
unit=pathlib.Path('/etc/systemd/system/spinal-test03-delivery@.service')

def regular(path):
 if path.exists() or path.is_symlink():
  info=path.lstat()
  if not stat.S_ISREG(info.st_mode) or info.st_uid!=0:raise SystemExit('Unsafe Test03 service file')

def directory(path):
 if path.exists() or path.is_symlink():
  info=path.lstat()
  if not stat.S_ISDIR(info.st_mode) or info.st_uid!=0:raise SystemExit('Unsafe Test03 service directory')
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

# Validate every slot and service destination before changing any running handler.
audit_lock=root/'audit.lock'
regular(audit_lock)
audit_info=audit_lock.lstat()
if audit_info.st_mode&0o022 or not audit_info.st_mode&0o004:raise SystemExit('Test03 shared audit lock unavailable')
regular(unit)
if unit.exists() and not any(marker in unit.read_text() for marker in ['# TEST03_DELIVERY_MANAGED:', '# TEST03_EXECUTION_DELIVERY_MANAGED:']):raise SystemExit('Unrelated Test03 template exists')
for slot in slots:
 worker=root/'workers'/slot
 config=worker/'delivery-config.json';regular(config)
 value=json.loads(config.read_text())
 if (set(value)!={'schema','run_id','provider_commit','image','toolchain_dir','environment_dir','shared_environment_dir','slot','base_branch'} or
     value.get('schema')!='test03-execution-delivery-config-v1' or value.get('run_id')!=run_id or value.get('provider_commit')!=revision or
     value.get('slot')!=slot or value.get('base_branch')!='Test_branches_'+slot or
     not isinstance(value.get('image'),str) or not re.fullmatch(r'sha256:[0-9a-f]{64}',value['image'])):
  raise SystemExit('Test03 slot/provider/image configuration mismatch')
 for name in ['toolchain_dir','environment_dir','shared_environment_dir']:
  path=pathlib.Path(value[name])
  if not path.is_absolute() or path.resolve()!=path or not path.is_dir() or ',' in str(path) or '\n' in str(path):raise SystemExit('Test03 mount configuration invalid')
 if pathlib.Path(value['environment_dir'])!=worker/'environment':raise SystemExit('Test03 worker environment path mismatch')
 for name in ['deps','native']:
  path=pathlib.Path(value['shared_environment_dir'])/name
  if not path.is_dir() or path.resolve()!=path:raise SystemExit('Test03 shared mount configuration invalid')
 environment_path=pathlib.Path(value['environment_dir'])/'environment.json';regular(environment_path)
 environment=json.loads(environment_path.read_text())
 environment_hash='sha256:'+hashlib.sha256(json.dumps({k:v for k,v in environment.items() if k!='environment_sha256'},sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
 if (environment.get('ready') is not True or environment.get('image_digest')!=value['image'] or
     environment.get('worker_instance_id')!='test03-worker-'+slot or environment.get('environment_sha256')!=environment_hash):
  raise SystemExit('Test03 worker environment mismatch')
 inspected=subprocess.run(['docker','--host','unix:///var/run/docker.sock','image','inspect',value['image']],capture_output=True,timeout=15,check=False)
 if inspected.returncode!=0 or len(inspected.stdout)>1024*1024:raise SystemExit('Test03 compiler image unavailable')
 images=json.loads(inspected.stdout)
 if (not isinstance(images,list) or len(images)!=1 or images[0].get('Id')!=value['image'] or
     images[0].get('Config',{}).get('Labels',{}).get('io.spinal.source_revision')!=revision):
  raise SystemExit('Test03 compiler image provider mismatch')
 instance=pathlib.Path('/etc/systemd/system/spinal-test03-delivery@'+slot+'.service')
 if instance.exists() or instance.is_symlink():raise SystemExit('Unmanaged Test03 instance unit exists')
 fragment=subprocess.check_output(['systemctl','show','spinal-test03-delivery@'+slot+'.service','-p','FragmentPath','--value'],text=True).strip()
 if fragment not in {'',str(unit)}:raise SystemExit('Unmanaged Test03 instance service exists')

directory(base);directory(base/'executions');directory(root);directory(root/'workers');directory(root/'releases');directory(root/'ready')
for slot in slots:
 worker=directory(root/'workers'/slot)
 directory(worker/'delivery')
release=directory(root/'releases'/revision)
source=subprocess.check_output(['git','-C',os.environ['TEST03_INSTALL_REPO'],'show',revision+':API/Docker_adapter/parallel_run/delivery.py'])
destination=release/'delivery.py';regular(destination)
if destination.exists() and destination.read_bytes()!=source:raise SystemExit('Test03 pinned source collision')
replace(destination,source,0o600)
content=f'''# TEST03_EXECUTION_DELIVERY_MANAGED: isolated run-scoped delivery handlers.
[Unit]
Description=Spinal Test03 execution {run_id} slot %i automatic binary delivery
After=network.target docker.service

[Service]
Type=simple
User=root
Group=root
Environment=TEST03_SLOT=%i
Environment=TEST03_RUN_ID={run_id}
Slice=spinal-test03.slice
WorkingDirectory=/opt/spinal-test03/executions/{run_id}/workers/%i/delivery
ExecStart=/usr/bin/python3 /opt/spinal-test03/executions/{run_id}/releases/{revision}/delivery.py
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
systemctl enable spinal-test03-delivery@01.service spinal-test03-delivery@02.service spinal-test03-delivery@03.service spinal-test03-delivery@04.service spinal-test03-delivery@05.service spinal-test03-delivery@06.service >/dev/null
systemctl restart spinal-test03-delivery@01.service spinal-test03-delivery@02.service spinal-test03-delivery@03.service spinal-test03-delivery@04.service spinal-test03-delivery@05.service spinal-test03-delivery@06.service
python3 - <<'PY'
import datetime,json,os,pathlib,stat,subprocess,time
run_id=os.environ['TEST03_RUN_ID']
root=pathlib.Path('/opt/spinal-test03/executions')/run_id/'workers'
slots=[f'{i:02d}' for i in range(1,7)]
ready={}
for attempt in range(200):
 for slot in slots:
  try:
   path=root/slot/'delivery/health.json'
   fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
   with os.fdopen(fd,'rb') as stream:
    info=os.fstat(stream.fileno());raw=stream.read(4097)
   if not stat.S_ISREG(info.st_mode) or info.st_uid!=0 or info.st_mode&0o077 or len(raw)>4096:raise ValueError()
   value=json.loads(raw);service='spinal-test03-delivery@'+slot+'.service'
   pid=int(subprocess.check_output(['systemctl','show',service,'-p','MainPID','--value'],text=True).strip())
   active=subprocess.run(['systemctl','is-active','--quiet',service],check=False).returncode==0
   age=(datetime.datetime.now(datetime.timezone.utc)-datetime.datetime.fromisoformat(value['observed_at'])).total_seconds()
   if (value.get('status')!='ok' or value.get('service')!='test03-execution-delivery' or value.get('run_id')!=run_id or value.get('slot')!=slot or
       value.get('base_branch')!='Test_branches_'+slot or value.get('api_origin')!='http://127.0.0.1:'+str(19459+int(slot)) or
       value.get('provider_commit')!=os.environ['TEST03_INSTALL_REVISION'] or value.get('api_authenticated') is not True or
       not active or pid<=0 or value.get('pid')!=pid or not 0<=age<15):raise ValueError()
   ready[slot]={'run_id':run_id,'slot':slot,'service':service,'state':'healthy','pid':pid,'base_branch':value['base_branch'],
                'api_origin':value['api_origin'],'provider_commit':value['provider_commit'],'api_authenticated':True,'public_endpoint':False}
  except Exception:
   ready.pop(slot,None)
 if len(ready)==6:break
 if attempt==199:raise SystemExit('TEST03_DELIVERY_INSTALL_FAILED: six authenticated handlers not ready') from None
 time.sleep(0.1)
print('TEST03_DELIVERY_INSTALLED='+json.dumps({'status':'PASS','run_id':run_id,'workers':[ready[slot] for slot in slots],'handler_count':6},sort_keys=True))
PY

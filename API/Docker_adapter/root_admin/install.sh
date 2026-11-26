#!/usr/bin/env bash
# ROOT_ADMIN_MANAGED: user-authorized Netcup root administration bootstrap.
set -euo pipefail
test "$(hostname -s)" = v2202607376101477840
test "$(id -u)" = 0
admin_script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
ADMIN_INSTALL_REPO=$(cd -- "$admin_script_dir/../../.." && pwd)
ADMIN_INSTALL_REVISION=$(git -C "$ADMIN_INSTALL_REPO" rev-parse HEAD)
[[ "$ADMIN_INSTALL_REVISION" =~ ^[0-9a-f]{40}$ ]]
export ADMIN_INSTALL_REPO ADMIN_INSTALL_REVISION

python3 - <<'PY'
import grp,json,os,pathlib,pwd,re,secrets,socket,stat,subprocess,tempfile

revision=os.environ['ADMIN_INSTALL_REVISION']
repository=os.environ['ADMIN_INSTALL_REPO']
runner=pwd.getpwnam('spinal-runner')
group=grp.getgrgid(runner.pw_gid)
if group.gr_gid==0:
 raise SystemExit('The runner must have an existing non-root primary group')

def directory(path,mode=0o700,gid=0):
 path=pathlib.Path(path)
 if path.exists() or path.is_symlink():
  info=path.lstat()
  if not stat.S_ISDIR(info.st_mode) or info.st_uid!=0:
   raise SystemExit('Refusing unsafe existing administration directory')
 else:
  path.mkdir(mode=mode)
 os.chown(path,0,gid)
 path.chmod(mode)
 return path

def regular(path):
 if path.exists() or path.is_symlink():
  info=path.lstat()
  if not stat.S_ISREG(info.st_mode) or info.st_uid!=0:
   raise SystemExit('Refusing unsafe existing administration file')

def sync_directory(path):
 fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
 try:os.fsync(fd)
 finally:os.close(fd)

def replace_file(path,raw,mode=0o600):
 regular(path)
 fd,temporary=tempfile.mkstemp(prefix=path.name+'.',dir=path.parent)
 try:
  with os.fdopen(fd,'wb') as stream:
   stream.write(raw);stream.flush();os.fchmod(stream.fileno(),mode);os.fsync(stream.fileno())
  os.replace(temporary,path)
  sync_directory(path.parent)
 finally:
  if os.path.exists(temporary):os.unlink(temporary)

# Inspect the service collision before creating credentials or installing bytes.
unit=pathlib.Path('/etc/systemd/system/spinal-lab-admin.service')
regular(unit)
existing_unit=unit.exists()
if existing_unit and '# ROOT_ADMIN_MANAGED' not in unit.read_text():
 raise SystemExit('Refusing an unrelated existing administration unit')
port_file=pathlib.Path('/etc/spinal-lab-admin/port')
regular(port_file)
if existing_unit:
 # Preserve the endpoint on upgrades. Older managed releases used fixed19438.
 if port_file.exists():
  fd=os.open(port_file,os.O_RDONLY|os.O_NOFOLLOW)
  with os.fdopen(fd,'rb') as stream:
   info=os.fstat(stream.fileno());raw=stream.read(17)
  if info.st_mode & 0o027 or len(raw)>16 or not re.fullmatch(rb'[0-9]{5}\n?',raw):
   raise SystemExit('Existing administration port file is unsafe or invalid')
  port=int(raw)
  if not 19438<=port<=19447:raise SystemExit('Existing administration port is outside its reserved range')
 else:port=19438
if not existing_unit:
 # Do not shadow an unrelated vendor unit or reuse another listener.
 result=subprocess.run(['systemctl','show','spinal-lab-admin.service','-p','LoadState','--value'],
                       capture_output=True,text=True,check=False)
 if result.stdout.strip() not in {'','not-found'}:
  raise SystemExit('Refusing an existing administration service outside the managed unit path')
 port=None
 for candidate in range(19438,19448):
  with socket.socket() as listener:
   try:listener.bind(('127.0.0.1',candidate))
   except OSError:continue
   port=candidate
   break
 if port is None:raise SystemExit('No free administration port19438..19447; no listener is replaced')

secret_dir=directory('/etc/spinal-lab-admin',0o750,group.gr_gid)
replace_file(port_file,(str(port)+'\n').encode(),0o440)
os.chown(port_file,0,group.gr_gid);port_file.chmod(0o440)
sync_directory(secret_dir)
token=secret_dir/'token';regular(token)
if not token.exists():
 fd=os.open(token,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o440)
 with os.fdopen(fd,'w') as stream:
  stream.write(secrets.token_hex(32)+'\n');stream.flush()
  os.fchown(stream.fileno(),0,group.gr_gid);os.fchmod(stream.fileno(),0o440);os.fsync(stream.fileno())
 sync_directory(secret_dir)
elif not re.fullmatch(r'[0-9a-f]{64}\n?',token.read_text()):
 raise SystemExit('Existing administration credential is invalid; it was not replaced')
os.chown(token,0,group.gr_gid);token.chmod(0o440)

state=directory('/var/lib/spinal-lab-admin')
for name in ['jobs.sqlite','jobs.sqlite-wal','jobs.sqlite-shm','server.lock']:
 regular(state/name)
installation=directory('/opt/spinal-lab-admin')
releases=directory(installation/'releases')
release=directory(releases/revision)
source=subprocess.check_output(['git','-C',repository,'show',revision+':API/Docker_adapter/root_admin/server.py'])
server=release/'server.py';regular(server)
if server.exists() and server.read_bytes()!=source:
 raise SystemExit('Refusing changed bytes in an existing pinned administration release')
replace_file(server,source,0o600)
unit_text=f'''# ROOT_ADMIN_MANAGED: explicitly authorized full host-root administration.
[Unit]
Description=Spinal lab authenticated root administration API
After=network.target

[Service]
Type=simple
User=root
Group=root
WorkingDirectory=/var/lib/spinal-lab-admin
Environment=ROOT_ADMIN_SOURCE_REVISION={revision}
ExecStart=/usr/bin/python3 /opt/spinal-lab-admin/releases/{revision}/server.py
Restart=on-failure
RestartSec=2
UMask=0077
KillMode=control-group
TimeoutStopSec=10

[Install]
WantedBy=multi-user.target
'''
replace_file(unit,unit_text.encode(),0o644)
PY

systemctl daemon-reload
systemctl enable spinal-lab-admin.service >/dev/null
systemctl restart spinal-lab-admin.service

python3 - <<'PY'
import grp,json,os,pathlib,pwd,re,stat,subprocess,time,urllib.request
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*args,**kwargs):return None
opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
revision=os.environ['ADMIN_INSTALL_REVISION']
fd=os.open('/etc/spinal-lab-admin/port',os.O_RDONLY|os.O_NOFOLLOW)
with os.fdopen(fd,'rb') as stream:
 info=os.fstat(stream.fileno());raw=stream.read(17)
if (not stat.S_ISREG(info.st_mode) or info.st_uid!=0 or info.st_mode & 0o027 or
    len(raw)>16 or not re.fullmatch(rb'[0-9]{5}\n?',raw)):
 raise SystemExit('ROOT_ADMIN_BOOTSTRAP_FAILED: invalid installed port file')
port=int(raw)
if not 19438<=port<=19447:raise SystemExit('ROOT_ADMIN_BOOTSTRAP_FAILED: installed port outside range')
for attempt in range(50):
 try:
  with opener.open(f'http://127.0.0.1:{port}/healthz',timeout=1) as response:
   raw=response.read(2049)
   if response.status!=200 or len(raw)>2048:raise ValueError('health response')
  value=json.loads(raw)
  pid=int(subprocess.check_output(['systemctl','show','spinal-lab-admin.service','-p','MainPID','--value'],text=True).strip())
  active=subprocess.run(['systemctl','is-active','--quiet','spinal-lab-admin.service'],check=False).returncode==0
  if (value.get('status')!='ok' or value.get('service')!='root-admin' or value.get('euid')!=0 or
      value.get('root_execution') is not True or value.get('worker_alive') is not True or
      value.get('source_revision')!=revision or not active or pid<=0 or value.get('pid')!=pid):raise ValueError('health identity')
  break
 except Exception:
  if attempt==49:raise SystemExit('ROOT_ADMIN_BOOTSTRAP_FAILED: installed service did not become healthy') from None
  time.sleep(0.1)
print('ROOT_ADMIN_BOOTSTRAP='+json.dumps({'host':'v2202607376101477840','source_revision':revision,
 'service':'spinal-lab-admin.service','state':'healthy','bind':f'127.0.0.1:{port}','root_execution':True,
 'port_file':'/etc/spinal-lab-admin/port','service_pid':pid,
 'token_path':'/etc/spinal-lab-admin/token','credential_reader':'spinal-runner',
 'credential_group':grp.getgrgid(pwd.getpwnam('spinal-runner').pw_gid).gr_name,'public_endpoint':False},sort_keys=True))
PY

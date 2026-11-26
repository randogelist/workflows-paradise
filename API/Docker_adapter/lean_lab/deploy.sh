#!/usr/bin/env bash
# Isolated real-Lean Test02 deployment on the authorized Netcup host.
set -euo pipefail
test "$(hostname -s)" = v2202607376101477840
test "$(id -u)" = 0
lab_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
repo_dir=$(cd -- "$lab_dir/../../.." && pwd)
revision=$(git -C "$repo_dir" rev-parse HEAD)
test "${TEST02_PROVIDER_COMMIT:?provider pin required}" = "$revision"
[[ "${TEST02_BASE_COMMIT:?consumer pin required}" =~ ^[0-9a-f]{40}$ ]]
test "$(git -C "${TEST02_CLIENT_DIR:?consumer checkout required}" rev-parse HEAD)" = "$TEST02_BASE_COMMIT"
export TEST02_STATE_DIR=/opt/spinal-test02
export TEST02_TOOLCHAIN_DIR=$TEST02_STATE_DIR/foundation/toolchain
export TEST02_ENVIRONMENT_DIR=$TEST02_STATE_DIR/environments/$revision
export TEST02_REPORT_DIR=$TEST02_STATE_DIR/reports/$revision
export TEST02_RELEASE_DIR=$TEST02_STATE_DIR/releases/$revision
stage=setup
trap 'code=$?; printf "TEST02_DEPLOYMENT_FAILURE={\"stage\":\"%s\",\"exit_code\":%d}\n" "$stage" "$code"' ERR
docker=(docker --host unix:///var/run/docker.sock)

python3 - <<'PY'
import json,os,pathlib,re,secrets,shutil,socket,stat,subprocess
root=pathlib.Path(os.environ['TEST02_STATE_DIR'])
def directory(path,mode=0o700):
 if path.exists() or path.is_symlink():
  info=path.lstat()
  if not stat.S_ISDIR(info.st_mode) or info.st_uid!=0:raise SystemExit('TEST02_UNSAFE_DIRECTORY')
 else:path.mkdir(mode=mode,parents=True)
 path.chmod(mode)
directory(root)
for name in ['secrets','reports','releases','environments']:directory(root/name)
for key in ['TEST02_REPORT_DIR','TEST02_RELEASE_DIR']:directory(pathlib.Path(os.environ[key]))
data=root/'api-data'
if not data.exists():data.mkdir(mode=0o700);os.chown(data,10001,10001)
if data.is_symlink() or not data.is_dir() or data.stat().st_uid!=10001:raise SystemExit('TEST02_UNSAFE_API_DATA')
for name in ['api_token','compiler_token','publisher_token']:
 path=root/'secrets'/name
 if path.exists() or path.is_symlink():
  info=path.lstat()
  if not stat.S_ISREG(info.st_mode) or info.st_uid!=0:raise SystemExit('TEST02_UNSAFE_SECRET_FILE')
 else:path.write_text(secrets.token_hex(32)+'\n')
 if not re.fullmatch(r'[0-9a-f]{64}',path.read_text().strip()):raise SystemExit('TEST02_INVALID_SECRET_FORMAT')
 path.chmod(0o444)
policy={'schema':'test02-policy-v1','repository':'randogelist/Testboke','base_branch':'main',
 'base_commit':os.environ['TEST02_BASE_COMMIT'],'provider_commit':os.environ['TEST02_PROVIDER_COMMIT']}
path=root/'secrets/test02_policy'
if path.is_symlink():raise SystemExit('TEST02_UNSAFE_POLICY')
path.write_text(json.dumps(policy,sort_keys=True)+'\n');path.chmod(0o444)
fixtures=root/'fixtures';directory(fixtures,0o755)
source=pathlib.Path(os.environ['TEST02_CLIENT_DIR'])/'fixture'
for name in ['fixture.json','LICENSE.mathlib','provenance.json']:
 destination=fixtures/name
 if destination.is_symlink():raise SystemExit('TEST02_UNSAFE_FIXTURE')
 shutil.copyfile(source/name,destination);destination.chmod(0o444)
sock=socket.socket()
try:sock.bind(('127.0.0.1',19450))
except OSError:
 result=subprocess.run(['docker','--host','unix:///var/run/docker.sock','inspect',
  'spinal-test02-real-v1-api-1'],capture_output=True,text=True,check=False)
 if result.returncode:raise SystemExit('TEST02_PORT_OCCUPIED')
 item=json.loads(result.stdout)[0]
 ports=item.get('NetworkSettings',{}).get('Ports',{}).get('8080/tcp')
 if item['Config']['Labels'].get('com.docker.compose.project')!='spinal-test02-real-v1' or ports!=[{'HostIp':'127.0.0.1','HostPort':'19450'}]:raise SystemExit('TEST02_PORT_OCCUPIED')
finally:sock.close()
PY

stage=foundation
bash "$lab_dir/prepare_foundation.sh"
stage=images
compiler_tag=spinal-test02-compiler:$revision
api_tag=spinal-test02-api:$revision
if ! "${docker[@]}" image inspect "$compiler_tag" >/dev/null 2>&1; then
 "${docker[@]}" build --label "io.spinal.source_revision=$revision" -t "$compiler_tag" -f "$lab_dir/Dockerfile.compiler" "$lab_dir"
fi
if ! "${docker[@]}" image inspect "$api_tag" >/dev/null 2>&1; then
 "${docker[@]}" build --label "io.spinal.source_revision=$revision" -t "$api_tag" -f "$lab_dir/Dockerfile.api" "$lab_dir"
fi
export TEST02_COMPILER_IMAGE=$("${docker[@]}" image inspect --format '{{.Id}}' "$compiler_tag")
export TEST02_API_IMAGE=$("${docker[@]}" image inspect --format '{{.Id}}' "$api_tag")
test "$("${docker[@]}" image inspect --format '{{index .Config.Labels "io.spinal.source_revision"}}' "$compiler_tag")" = "$revision"
test "$("${docker[@]}" image inspect --format '{{index .Config.Labels "io.spinal.source_revision"}}' "$api_tag")" = "$revision"

stage=dependencies
if ! test -f "$TEST02_REPORT_DIR/preflight/preflight.json"; then
 if ! test -f "$TEST02_ENVIRONMENT_DIR/environment.json"; then
  python3 "$lab_dir/prepare_environment.py" --toolchain "$TEST02_TOOLCHAIN_DIR" \
   --mathlib "$TEST02_STATE_DIR/foundation/mathlib" --output "$TEST02_ENVIRONMENT_DIR" \
   --image-digest "$TEST02_COMPILER_IMAGE"
 fi
 chmod -R a+rX "$TEST02_ENVIRONMENT_DIR"
 mkdir -p "$TEST02_REPORT_DIR/preflight"
 chown 10001:10001 "$TEST02_REPORT_DIR/preflight"
 chmod 0755 "$TEST02_REPORT_DIR/preflight"
 stage=preflight
 "${docker[@]}" run --rm --network none --read-only --user 10001:10001 \
  --cap-drop ALL --security-opt no-new-privileges --memory 6g --cpus 2 --pids-limit 256 \
  --tmpfs /tmp:rw,nosuid,nodev,size=2g,mode=1777 \
  --env TEST02_EXECUTION_HOST=v2202607376101477840 \
  --mount "type=bind,src=$TEST02_TOOLCHAIN_DIR,dst=/toolchain,readonly" \
  --mount "type=bind,src=$TEST02_ENVIRONMENT_DIR,dst=/environment,readonly" \
  --mount "type=bind,src=$TEST02_REPORT_DIR/preflight,dst=/output" \
  --entrypoint python3 "$TEST02_COMPILER_IMAGE" /app/compiler.py preflight --output /output
fi
python3 - <<'PY'
import json,os,pathlib,shutil
root=pathlib.Path(os.environ['TEST02_REPORT_DIR'])/'preflight'
report=json.loads((root/'preflight.json').read_text());env=json.loads((root/'environment.json').read_text())
assert report['status']=='PASS' and report['lean_executed'] is True and report['simulation'] is False
assert env['ready'] is True and env['image_digest']==os.environ['TEST02_COMPILER_IMAGE']
destination=pathlib.Path(os.environ['TEST02_ENVIRONMENT_DIR'])
shutil.copyfile(root/'environment.json',destination/'environment.json')
(destination/'environment.json').chmod(0o444)
reference=destination/'Target.reference.lean'
if reference.exists():reference.unlink()
print('TEST02_COMPILER_PREFLIGHT='+json.dumps({'status':'PASS','lean_executed':True,'simulation':False,
 'environment_sha256':env['environment_sha256'],'dependency_lock_sha256':env['dependency_lock_sha256'],
 'target_type_sha256':env['target_type_sha256'],'image_digest':env['image_digest'],
 'negative_audit_cases':report['negative_audit_cases']},sort_keys=True))
PY

stage=services
cp "$lab_dir/compose.yaml" "$TEST02_RELEASE_DIR/compose.yaml"
chmod 0644 "$TEST02_RELEASE_DIR/compose.yaml"
"${docker[@]}" compose -f "$TEST02_RELEASE_DIR/compose.yaml" config --quiet
"${docker[@]}" compose -f "$TEST02_RELEASE_DIR/compose.yaml" up -d --wait --wait-timeout 180
python3 - <<'PY'
import json,os,pathlib,urllib.request
opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
for origin,service in [('http://127.0.0.1:19450','test02-api'),('http://127.0.0.1:19437','binary-store')]:
 with opener.open(origin+'/healthz',timeout=5) as response:value=json.load(response)
 assert value['status']=='ok' and value['service']==service,(origin,value)
config={'schema':'test02-delivery-config-v1','provider_commit':os.environ['TEST02_PROVIDER_COMMIT'],
 'image':os.environ['TEST02_COMPILER_IMAGE'],'toolchain_dir':os.environ['TEST02_TOOLCHAIN_DIR'],
 'environment_dir':os.environ['TEST02_ENVIRONMENT_DIR']}
path=pathlib.Path('/opt/spinal-test02/delivery-config.json')
assert not path.is_symlink()
path.write_text(json.dumps(config,sort_keys=True)+'\n');path.chmod(0o600)
PY
stage=delivery
bash "$lab_dir/install_delivery.sh"
stage=verification
python3 - <<'PY'
import datetime,json,os,pathlib,subprocess,urllib.request
root=pathlib.Path(os.environ['TEST02_REPORT_DIR'])
env=json.loads((pathlib.Path(os.environ['TEST02_ENVIRONMENT_DIR'])/'environment.json').read_text())
preflight=json.loads((root/'preflight/preflight.json').read_text())
ids=subprocess.check_output(['docker','--host','unix:///var/run/docker.sock','ps','-aq',
 '--filter','label=com.docker.compose.project=spinal-test02-real-v1'],text=True).split()
assert len(ids)==2
items=json.loads(subprocess.check_output(['docker','--host','unix:///var/run/docker.sock','inspect',*ids]))
containers=[]
for item in items:
 service=item['Config']['Labels']['com.docker.compose.service'];state=item['State']['Status'];health=item['State'].get('Health',{}).get('Status')
 assert service in {'api','compiler'} and state=='running' and health=='healthy'
 assert item['Config']['User']=='10001:10001' and item['HostConfig']['ReadonlyRootfs']
 assert item['Config']['Labels']['io.spinal.source_revision']==os.environ['TEST02_PROVIDER_COMMIT']
 ports=item['NetworkSettings']['Ports']
 if service=='api':assert ports.get('8080/tcp')==[{'HostIp':'127.0.0.1','HostPort':'19450'}]
 else:assert all(not value for value in ports.values())
 containers.append({'service':service,'state':state,'health':health,'image':item['Image'],
  'container_id':item['Id'],'user':item['Config']['User'],'read_only':True})
assert {x['service'] for x in containers}=={'api','compiler'}
health=json.loads(pathlib.Path('/opt/spinal-test02/delivery/health.json').read_text())
assert health['status']=='ok' and health['api_authenticated'] is True
report={'schema':'test02-deployment-v1','status':'PASS','source_revision':os.environ['TEST02_PROVIDER_COMMIT'],
 'testboke_base_commit':os.environ['TEST02_BASE_COMMIT'],'api_url':'http://127.0.0.1:19450',
 'environment_sha256':env['environment_sha256'],'dependency_lock_sha256':env['dependency_lock_sha256'],
 'target_type_sha256':env['target_type_sha256'],'compiler_image_sha256':os.environ['TEST02_COMPILER_IMAGE'],
 'containers':containers,'delivery':{'state':'healthy','api_authenticated':True,'service':'spinal-test02-delivery.service'},
 'preflight':{'status':'PASS','lean_executed':True,'simulation':False,'negative_audit_cases':preflight['negative_audit_cases']},
 'lean_executed':True,'simulation':False,'certified_admission':False,'eligible_for_supply':False,
 'observed_at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat()}
(root/'deployment.json').write_text(json.dumps(report,indent=2)+'\n')
print('TEST02_DEPLOYMENT='+json.dumps(report,sort_keys=True))
PY

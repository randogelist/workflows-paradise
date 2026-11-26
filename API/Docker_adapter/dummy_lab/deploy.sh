#!/usr/bin/env bash
# Fixed three-container lab deployment. Execute only on the authorized Netcup host.
set -euo pipefail
unset DOCKER_CONTEXT DOCKER_TLS_VERIFY DOCKER_CERT_PATH
export DOCKER_HOST=unix:///var/run/docker.sock
test "$(hostname -s)" = v2202607376101477840
test "$(id -u)" = 0 || test "$(id -un)" = spinal-runner
docker info --format '{{.ServerVersion}}' >/dev/null
docker compose version >/dev/null

script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
repo_dir=$(cd -- "$script_dir/../../.." && pwd)
LAB_REVISION=$(git -C "$repo_dir" rev-parse HEAD)
[[ "$LAB_REVISION" =~ ^[0-9a-f]{40}$ ]]
if test "$(id -u)" = 0; then
  LAB_STATE_DIR=/opt/spinal-dummy-lab
else
  LAB_STATE_DIR=/home/spinal-runner/.local/share/spinal-dummy-lab
fi
export LAB_STATE_DIR LAB_REVISION

python3 - <<'PY'
import json,os,pathlib,re,secrets,socket,subprocess
root=pathlib.Path(os.environ['LAB_STATE_DIR'])
if root.is_symlink():raise SystemExit('Refusing symlink state directory')
root.mkdir(mode=0o700,parents=True,exist_ok=True)
if root.stat().st_uid!=os.getuid():raise SystemExit('State directory has unexpected owner')
root.chmod(0o700)
secret_dir=root/'secrets'
if secret_dir.is_symlink():raise SystemExit('Refusing symlink secrets directory')
secret_dir.mkdir(mode=0o700,exist_ok=True)
secret_dir.chmod(0o700)
for name in ['api_token','compiler_token','store_write_token','store_read_token','publisher_token']:
 p=secret_dir/name
 if p.is_symlink():raise SystemExit('Refusing symlink secret')
 if not p.exists():
  fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o644)
  with os.fdopen(fd,'w') as f:f.write(secrets.token_hex(32)+'\n')
 if p.stat().st_uid!=os.getuid() or not re.fullmatch(r'[0-9a-f]{64}\n?',p.read_text()):
  raise SystemExit('Existing secret format/owner mismatch')
 # Parent0700 protects host access; file0444 is readable via its container secret bind mount.
 p.chmod(0o444)
policy_path=secret_dir/'testboke_policy'
if policy_path.is_symlink():raise SystemExit('Refusing symlink publication policy')
if policy_path.exists() and policy_path.stat().st_uid!=os.getuid():
 raise SystemExit('Publication policy has unexpected owner')
testboke_base=os.environ.get('TESTBOKE_BASE_COMMIT')
if testboke_base:
 if os.getuid()!=0 or not re.fullmatch(r'[0-9a-f]{40}',testboke_base):
  raise SystemExit('Pinned root-authorized Testboke base required')
 if os.environ.get('TESTBOKE_PROVIDER_COMMIT')!=os.environ['LAB_REVISION']:
  raise SystemExit('Testboke provider pin mismatch')
 policy={'schema':'testboke-publication-policy-v1','enabled':True,'repository':'randogelist/Testboke',
         'base_branch':'main','base_commit':testboke_base,'provider_commit':os.environ['LAB_REVISION']}
 policy_path.write_text(json.dumps(policy,sort_keys=True)+'\n')
elif not policy_path.exists():
 policy_path.write_text(json.dumps({'schema':'testboke-publication-policy-v1','enabled':False})+'\n')
policy_path.chmod(0o444)
existing=subprocess.check_output(['docker','--host','unix:///var/run/docker.sock','ps','-aq','--filter','label=com.docker.compose.project=spinal-system-dummy-v1'],text=True).split()
existing_services=set()
for cid in existing:
 existing_services.add(subprocess.check_output(['docker','--host','unix:///var/run/docker.sock','inspect','--format','{{index .Config.Labels "com.docker.compose.service"}}',cid],text=True).strip())
 label=subprocess.check_output(['docker','--host','unix:///var/run/docker.sock','inspect','--format','{{index .Config.Labels "io.spinal.profile"}}',cid],text=True).strip()
 if label!='system-joint-dummy-api-v1':raise SystemExit('Compose project collision; no changes applied')
 state_label=subprocess.check_output(['docker','--host','unix:///var/run/docker.sock','inspect','--format','{{index .Config.Labels "io.spinal.state_dir"}}',cid],text=True).strip()
 if state_label!=str(root):raise SystemExit('Existing lab belongs to a different state directory; refusing secret replacement')
for volume_name in ['spinal-system-dummy-v1_api_state','spinal-system-dummy-v1_binary_store_data']:
 volume=subprocess.run(['docker','--host','unix:///var/run/docker.sock','volume','inspect',volume_name],capture_output=True,text=True)
 if volume.returncode==0:
  import json
  labels=json.loads(volume.stdout)[0].get('Labels') or {}
  if labels.get('io.spinal.profile')!='system-joint-dummy-api-v1' or labels.get('io.spinal.state_dir')!=str(root):
   raise SystemExit('Existing lab state volume has a different owner/profile; no replacement allowed')
for service,port in [('api',19436),('binary-store',19437)]:
 if service not in existing_services:
  with socket.socket() as s:
   try:s.bind(('127.0.0.1',port))
   except OSError:raise SystemExit('Required lab port is occupied; refusing to replace its listener')

PY

python3 "$script_dir/package.py" --revision "$LAB_REVISION" --output "$LAB_STATE_DIR/releases"
bundle="$LAB_STATE_DIR/releases/$LAB_REVISION"
mkdir -p "$LAB_STATE_DIR/reports"
export SUCCESS_LOCK_REPORT_PATH="$LAB_STATE_DIR/reports/$LAB_REVISION.success-lock.json"
# Isolated Netcup regression cases must pass before replacing the running lab.
python3 "$bundle/test_success_lock.py"
export PUBLICATION_REPORT_PATH="$LAB_STATE_DIR/reports/$LAB_REVISION.publication.json"
python3 "$bundle/test_publication.py"
export TESTBOKE_PUBLISHER_REPORT_PATH="$LAB_STATE_DIR/reports/$LAB_REVISION.publisher.json"
python3 "$repo_dir/API/Docker_adapter/testboke_publisher/selftest_publish.py"
compose=(docker compose --project-name spinal-system-dummy-v1 --project-directory "$bundle" -f "$bundle/compose.yaml")
# Inspect the parsed model: valid YAML can still split a mount at an unquoted comma.
"${compose[@]}" config --format json | python3 -c '
import json,sys
model=json.load(sys.stdin)
services=model["services"]
if set(services)!={"api","compiler","binary-store"}:
 raise SystemExit("Unexpected lab services")
for name,service in services.items():
 if service.get("tmpfs") != ["/tmp:size=16m,mode=1777"]:
  raise SystemExit(name+": expected one complete /tmp mount with size and mode options")
if (set(services["api"]["networks"])!={"frontend","backend"} or
    set(services["compiler"]["networks"])!={"backend"} or
    set(services["binary-store"]["networks"])!={"frontend","backend"} or
    model["networks"]["backend"].get("internal") is not True or
    model["networks"]["frontend"].get("internal",False)):
 raise SystemExit("Expected API frontend and isolated compiler backend")
print("DUMMY_LAB_MOUNT_CONFIGURATION=PASS")
'
"${compose[@]}" build
"${compose[@]}" up -d --wait --wait-timeout 90

mkdir -p "$LAB_STATE_DIR/reports" "$LAB_STATE_DIR/images"
export TRANSPORT_REPORT_PATH="$LAB_STATE_DIR/reports/$LAB_REVISION.transport.json"
python3 "$bundle/check_transport.py"
export API_URL=http://127.0.0.1:19436
export STORE_URL=http://127.0.0.1:19437
export STORE_WRITE_TOKEN_FILE="$LAB_STATE_DIR/secrets/store_write_token"
export STORE_READ_TOKEN_FILE="$LAB_STATE_DIR/secrets/store_read_token"
export STORE_REPORT_PATH="$LAB_STATE_DIR/reports/$LAB_REVISION.store.json"
export API_TOKEN_FILE="$LAB_STATE_DIR/secrets/api_token"
export FIXTURE_PATH="$bundle/fixture.json"
export REPORT_PATH="$LAB_STATE_DIR/reports/$LAB_REVISION.json"
python3 "$bundle/test_store.py"
python3 "$bundle/test_e2e.py"
"${compose[@]}" restart api binary-store
"${compose[@]}" up -d --wait --wait-timeout 90
python3 "$bundle/check_transport.py"
python3 "$bundle/test_e2e.py" --verify-history "$REPORT_PATH"
python3 "$bundle/test_store.py" --verify-history "$STORE_REPORT_PATH"

archive="$LAB_STATE_DIR/images/system-dummy-lab-$LAB_REVISION.docker.tar.gz"
docker image save "spinal-dummy-api:$LAB_REVISION" "spinal-dummy-compiler:$LAB_REVISION" "spinal-binary-store:$LAB_REVISION" | gzip -n > "$archive.tmp"
mv "$archive.tmp" "$archive"
sha256sum "$archive" > "$archive.sha256"
python3 "$bundle/archive_runtime.py"
if test -n "${TESTBOKE_BASE_COMMIT:-}"; then
  bash "$repo_dir/API/Docker_adapter/testboke_publisher/install.sh"
fi
python3 - <<'PY'
import json,os,pathlib,subprocess
root=pathlib.Path(os.environ['LAB_STATE_DIR']);revision=os.environ['LAB_REVISION']
test_path=root/'reports'/f'{revision}.json'
test_report=json.loads(test_path.read_text())
assert test_report['status']=='PASS' and test_report['e2e_pass'] is True and test_report['history_verification']['status']=='PASS'
test_report.update({'provider_commit':revision,'execution_environment':'NETCUP_DOCKER_COMPOSE','docker_deployment_verified':True})
test_path.write_text(json.dumps(test_report,indent=2)+'\n')
test_result={'status':test_report['status'],'checks':len(test_report['checks']),
             'outcomes':[x['outcome'] for x in test_report['observed_attempts']],
             'history_verification':test_report['history_verification']['status'],
             'terminal_event':test_report['history_binding']['terminal_event'],
             'success_lock':test_report['success_lock_binding'],
             'artifact_binding':test_report['artifact_binding']}
lock_report=json.loads(pathlib.Path(os.environ['SUCCESS_LOCK_REPORT_PATH']).read_text())
assert lock_report['status']=='PASS' and lock_report['checks'] and all(check['passed'] is True for check in lock_report['checks'])
assert len(lock_report['cases'])==11 and all(case['passed'] is True for case in lock_report['cases'])
lock_result={'status':lock_report['status'],'checks':len(lock_report['checks']),
             'checks_passed':sum(check['passed'] is True for check in lock_report['checks']),
             'cases':lock_report['cases']}
publication_report=json.loads(pathlib.Path(os.environ['PUBLICATION_REPORT_PATH']).read_text())
assert publication_report['status']=='PASS' and publication_report['checks']
assert all(check['passed'] is True for check in publication_report['checks'])
publication_result={'status':'PASS','checks':len(publication_report['checks']),
                    'checks_passed':len(publication_report['checks'])}
publisher_report=json.loads(pathlib.Path(os.environ['TESTBOKE_PUBLISHER_REPORT_PATH']).read_text())
assert publisher_report['status']=='PASS' and publisher_report['checks']
assert all(check['passed'] is True for check in publisher_report['checks'])
publisher_result={'status':'PASS','checks':len(publisher_report['checks']),
                  'checks_passed':len(publisher_report['checks'])}
store_report=json.loads(pathlib.Path(os.environ['STORE_REPORT_PATH']).read_text())
assert store_report['status']=='PASS' and store_report['history_verification']['status']=='PASS'
store_result={'status':store_report['status'],'checks':len(store_report['checks']),
              'history_verification':store_report['history_verification']['status'],
              'artifact_binding':store_report['artifact_binding']}
items=[]
ids=subprocess.check_output(['docker','--host','unix:///var/run/docker.sock','ps','-q','--filter','label=com.docker.compose.project=spinal-system-dummy-v1'],text=True).split()
for cid in ids:
 d=json.loads(subprocess.check_output(['docker','--host','unix:///var/run/docker.sock','inspect',cid],text=True))[0]
 items.append({'service':d['Config']['Labels'].get('com.docker.compose.service'),'container_id':cid,'image':d['Image'],
               'state':d['State']['Status'],'health':d['State'].get('Health',{}).get('Status'),
               'user':d['Config']['User'],'read_only':d['HostConfig']['ReadonlyRootfs'],
               'ports':d['NetworkSettings']['Ports']})
assert len(items)==3 and all(x['state']=='running' and x['health']=='healthy' for x in items)
report={'schema':'system-dummy-lab-deployment-v1','source_revision':revision,'simulation':True,'lean_executed':False,
        'real_success_snap':False,'api_url':'http://127.0.0.1:19436','containers':items,
        'transport':json.loads(pathlib.Path(os.environ['TRANSPORT_REPORT_PATH']).read_text()),
        'test_result':test_result,
        'success_lock_test':lock_result,
        'publication_test':publication_result,
        'publisher_test':publisher_result,
        'binary_store':{'url':'http://127.0.0.1:19437','volume':'spinal-system-dummy-v1_binary_store_data',
                        'certified_admission':False,
                        'test_result':store_result,'test_report':os.environ['STORE_REPORT_PATH'],
                        'runtime_archive':json.loads((root/'reports'/f'{revision}.runtime-artifact.json').read_text())},
        'api_token_file':str(root/'secrets/api_token'),'test_report':str(root/'reports'/f'{revision}.json'),
        'docker_image_archive':str(root/'images'/f'system-dummy-lab-{revision}.docker.tar.gz'),
        'docker_image_archive_sha256':(root/'images'/f'system-dummy-lab-{revision}.docker.tar.gz.sha256').read_text().split()[0]}
(root/'deployment.json').write_text(json.dumps(report,indent=2)+'\n')
print('DUMMY_LAB_DEPLOYMENT='+json.dumps(report,sort_keys=True))
PY

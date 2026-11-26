#!/usr/bin/env python3
"""Netcup-only, execution deployment of six isolated Test03 compiler workers."""
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import socket
import stat
import subprocess
import tempfile
import time
import urllib.request

HOST = 'v2202607376101477840'
FROZEN = '410c42874f5190621c570fe61872ce01f97b6afa'
LAB_ROOT = Path('/opt/spinal-test03')
RUN_ID = os.environ.get('TEST03_RUN_ID', '')
PHASE = os.environ.get('TEST03_PHASE', '')
ROOT = LAB_ROOT / 'executions' / RUN_ID
LAB = Path(__file__).resolve().parent
REPO = LAB.parents[2]
TOOLCHAIN = Path('/opt/spinal-test02/foundation/toolchain')
SHARED = Path('/opt/spinal-test02/environments') / FROZEN
DOCKER = ['docker', '--host', 'unix:///var/run/docker.sock']
BASE_IMAGES = {
    'api': 'sha256:598d46c84e9e9b98cc585e3316a80845f5ce5ff5240b6b4e8cb3169bda577fed',
    'compiler': 'sha256:be710f6beadbfee1241a5170a03af0da632ed4db4d851955ef8954226c94c1b8',
}
FROZEN_ENV = 'sha256:44056092dbc9843573274a58c4c94ca0c233c6d8cf1853c6c432cd97ed8b0b90'
STAGE = 'preconditions'
START = time.monotonic()
TIMINGS = []


def require(value, code):
    if not value:
        raise RuntimeError(code)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()


def digest(value):
    return 'sha256:' + hashlib.sha256(value).hexdigest()


def run(command, timeout=60, env=None):
    result = subprocess.run(command, capture_output=True, timeout=timeout, env=env)
    require(result.returncode == 0, 'COMMAND_FAILED')
    return result.stdout.decode()


def docker(*args, timeout=60, env=None):
    return run(DOCKER + list(args), timeout, env)


def directory(path, mode=0o700, uid=0):
    if path.exists() or path.is_symlink():
        info = path.lstat()
        require(stat.S_ISDIR(info.st_mode) and info.st_uid == uid, 'UNSAFE_DIRECTORY')
    else:
        path.mkdir(mode=mode)
        os.chown(path, uid, uid)
    path.chmod(mode)


def immutable(path, raw, mode=0o444):
    if path.exists() or path.is_symlink():
        info = path.lstat()
        require(stat.S_ISREG(info.st_mode) and info.st_uid == 0, 'UNSAFE_FILE')
        require(path.read_bytes() == raw, 'PINNED_FILE_CONFLICT')
    else:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode)
        with os.fdopen(descriptor, 'wb') as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
    path.chmod(mode)


def health(port):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open('http://127.0.0.1:' + str(port) + '/healthz', timeout=5) as response:
        require(response.status == 200, 'HEALTH_HTTP_FAILED')
        return json.loads(response.read(1024 * 1024))


def old_containers():
    ids = docker('ps', '-aq', '--filter', 'label=com.docker.compose.project=spinal-test02-real-v1').split()
    require(len(ids) == 2, 'FROZEN_TEST02_CONTAINER_COUNT')
    items = json.loads(docker('inspect', *ids))
    require(all(item['State']['Running'] and item['State'].get('Health', {}).get('Status') == 'healthy' for item in items), 'FROZEN_TEST02_UNHEALTHY')
    return sorted((item['Id'], item['Image'], item['State']['StartedAt']) for item in items)


def stage(name):
    global STAGE
    TIMINGS.append({'stage': STAGE, 'elapsed_seconds': round(time.monotonic() - START, 6)})
    STAGE = name


def main():
    require(os.geteuid() == 0 and socket.gethostname().split('.')[0] == HOST, 'NETCUP_ROOT_REQUIRED')
    require(re.fullmatch(r'TEST03-RUN-[0-9]{8}-[0-9]{2}', RUN_ID), 'RUN_ID_REQUIRED')
    require(PHASE in {'probe', 'deploy'}, 'EXPLICIT_DEPLOY_PHASE_REQUIRED')
    os.umask(0o077)
    provider = os.environ.get('TEST03_PROVIDER_COMMIT', '')
    consumer = os.environ.get('TEST03_CONSUMER_COMMIT', '')
    client = Path(os.environ['TEST03_CLIENT_DIR'])
    require(re.fullmatch('[0-9a-f]{40}', provider) and re.fullmatch('[0-9a-f]{40}', consumer), 'EXACT_PINS_REQUIRED')
    require(run(['git', '-C', str(REPO), 'rev-parse', 'HEAD']).strip() == provider, 'PROVIDER_PIN_MISMATCH')
    require(run(['git', '-C', str(client), 'rev-parse', 'HEAD']).strip() == consumer, 'CONSUMER_PIN_MISMATCH')
    testcase = json.loads((client / 'testcase03-execution.json').read_text())
    require(testcase['execution_enabled'] is True and testcase['run_id'] == RUN_ID and testcase['provider_commit'] == provider, 'EXECUTION_POLICY_MISMATCH')
    workers = testcase['workers']
    require(len(workers) == 6, 'SIX_WORKERS_REQUIRED')
    for index, worker in enumerate(workers, 1):
        slot = f'{index:02d}'
        require(worker['slot'] == slot and worker['worker_id'] == 'test03-worker-' + slot and
                worker['admission_branch'] == 'Test_branches_' + slot and re.fullmatch('[0-9a-f]{40}', worker['admission_commit']) and
                worker['api_origin'] == 'http://127.0.0.1:' + str(19459 + index) and
                worker['worker_root'] == str(ROOT / 'workers' / slot), 'WORKER_ASSIGNMENT_MISMATCH')
    require(len({w['admission_commit'] for w in workers}) == 6, 'DISTINCT_ADMISSION_COMMITS_REQUIRED')
    before = old_containers()
    health(19450)
    health(19437)
    require(docker('info', '--format', '{{.CgroupDriver}}').strip() == 'systemd', 'SYSTEMD_CGROUP_REQUIRED')
    memory_kib = int(re.search(r'^MemTotal:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)[1])
    require(memory_kib >= 15 * 1024 * 1024, 'HOST_MEMORY_INSUFFICIENT')
    env = json.loads((SHARED / 'environment.json').read_text())
    require(env['ready'] is True and env['environment_sha256'] == FROZEN_ENV and
            digest(canonical({k: v for k, v in env.items() if k != 'environment_sha256'})) == FROZEN_ENV and
            not (SHARED / 'Target.reference.lean').exists() and TOOLCHAIN.is_dir(), 'FROZEN_ENVIRONMENT_MISMATCH')
    for service, expected in BASE_IMAGES.items():
        image = json.loads(docker('image', 'inspect', 'spinal-test02-' + service + ':' + FROZEN))[0]
        require(image['Id'] == expected, 'FROZEN_BASE_IMAGE_MISMATCH')
    directory(LAB_ROOT)
    directory(LAB_ROOT / 'executions')
    directory(ROOT)
    for name in ['workers', 'releases', 'reports', 'registration-requests']:
        directory(ROOT / name)
    immutable(ROOT / 'audit.lock', b'TEST03_AUDIT_LANE_V1\n', 0o444)
    directory(ROOT / 'fixtures', 0o755)
    for name in ['fixture.json', 'LICENSE.mathlib', 'provenance.json']:
        immutable(ROOT / 'fixtures' / name, (client / 'fixture' / name).read_bytes())
    slice_path = Path('/etc/systemd/system/spinal-test03.slice')
    immutable(slice_path, b'# TEST03_MANAGED_RESOURCE_SLICE\n[Unit]\nDescription=Test03 six worker memory envelope\n[Slice]\nMemoryAccounting=yes\nMemoryMax=12G\nMemorySwapMax=0\n', 0o644)
    run(['systemctl', 'daemon-reload'])
    run(['systemctl', 'start', 'spinal-test03.slice'])
    stage('build_images')
    images = {}
    for service in ['api', 'compiler']:
        tag = 'spinal-test03-execution-' + service + ':' + provider
        existing = subprocess.run(DOCKER + ['image', 'inspect', tag], capture_output=True)
        if existing.returncode:
            docker('build', '--label', 'io.spinal.source_revision=' + provider, '-t', tag,
                   '-f', str(LAB / ('Dockerfile.' + service)), str(LAB), timeout=120)
        image = json.loads(docker('image', 'inspect', tag))[0]
        require(image['Config']['Labels']['io.spinal.source_revision'] == provider, 'IMAGE_PROVIDER_MISMATCH')
        images[service] = image['Id']
    stage('resource_probe')
    probe_output = ROOT / 'reports' / 'resource-probe'
    if PHASE == 'probe':
        probe_result = subprocess.run(['python3', str(LAB / 'resource_probe.py'), '--image', images['compiler'],
                          '--toolchain', str(TOOLCHAIN), '--shared-environment', str(SHARED),
                          '--fixture-source', str(client / 'fixture' / 'Target.reference.lean'),
                          '--audit-lock', str(ROOT / 'audit.lock'),
                          '--output', str(probe_output), '--provider', provider], capture_output=True, text=True, timeout=560)
        for line in probe_result.stdout.splitlines():
            if line.startswith('TEST03_RESOURCE_PROBE='):
                print(line, flush=True)
        require(probe_result.returncode == 0, 'RESOURCE_PROBE_FAILED')
    probe = json.loads((probe_output / 'resource-probe.json').read_text())
    require(probe.get('schema') == 'test03-resource-probe-v1' and probe.get('status') == 'PASS' and
            probe.get('source_revision') == provider and probe.get('image_digest') == images['compiler'] and
            probe.get('frozen_environment_sha256') == FROZEN_ENV and
            probe.get('dependency_lock_sha256') == env['dependency_lock_sha256'] and
            probe.get('target_type_sha256') == env['target_type_sha256'] and
            probe.get('memory_limit_bytes') == 4 * 1024 ** 3 and
            probe.get('memory_swap_limit_bytes') == 4 * 1024 ** 3 and
            probe.get('tmpfs_limit_bytes') == 512 * 1024 * 1024 and probe.get('lean_heap_limit_mib') == 1024 and
            probe.get('audit_heap_limit_mib') == 4096 and probe.get('audit_serialized') is True and
            probe.get('parent_memory_limit_bytes') == 12 * 1024 ** 3 and
            probe.get('container_limits_verified') is True and probe.get('container_exit_code') == 0 and
            probe.get('oom_killed') is False and probe.get('lean_executed') is True and
            probe.get('protocol_feeds_sent') is False and probe.get('preflight_only') is True,
            'RESOURCE_PROBE_ADMISSION_FAILED')
    preflight = probe.get('preflight') or {}
    memory_delta = (probe.get('parent_memory_events') or {}).get('delta') or {}
    require(set(memory_delta) == {'oom', 'oom_kill', 'oom_group_kill'} and
            all(type(value) is int and value == 0 for value in memory_delta.values()), 'RESOURCE_PROBE_PARENT_OOM')
    negatives = preflight.get('negative_audit_cases') or []
    require(preflight.get('status') == 'PASS' and preflight.get('reference_pair_pass') is True and
            len(negatives) == 2 and {item.get('case') for item in negatives} == {'missing_target', 'sorry_target'} and
            all(item.get('passed') is True and item.get('compile_exit_code') == 0 and item.get('audit_status') == 'FAIL'
                for item in negatives), 'RESOURCE_PROBE_AUDITS_FAILED')
    if PHASE == 'probe':
        print('TEST03_EXECUTION_PREFLIGHT=' + json.dumps({'schema': 'test03-execution-preflight-v1',
              'status': 'PASS', 'source_revision': provider, 'testboke_revision': consumer, 'run_id': RUN_ID,
              'compiler_image': images['compiler'], 'lean_executed': True, 'protocol_feeds_sent': False}, sort_keys=True), flush=True)
        return
    print('TEST03_RESOURCE_PROBE=' + json.dumps(probe, sort_keys=True), flush=True)
    stage('stop_setup_delivery')
    # Stop only our six prior handlers before the six shared API ports change profile.
    template = Path('/etc/systemd/system/spinal-test03-delivery@.service')
    require(template.is_file() and not template.is_symlink() and
            any(marker in template.read_text() for marker in ['# TEST03_DELIVERY_MANAGED', '# TEST03_EXECUTION_DELIVERY_MANAGED']),
            'UNMANAGED_DELIVERY_TEMPLATE')
    for index in range(1, 7):
        prior = health(19459 + index)
        require((prior.get('profile') == 'TEST03_PARALLEL_SETUP_V1' and
                 prior.get('provider_commit') == 'a61094b28387b20e820de5f6aafdf566749f81a1') or
                (prior.get('profile') == 'TEST03_PARALLEL_EXECUTION_V1' and
                 prior.get('run_id') == RUN_ID and prior.get('provider_commit') == provider),
                'PRIOR_WORKER_SCOPE_MISMATCH')
    run(['systemctl', 'stop', *['spinal-test03-delivery@'+f'{i:02d}'+'.service' for i in range(1,7)]])
    rows = []
    for worker in workers:
        slot = worker['slot']
        stage('start_slot_' + slot)
        began = time.monotonic()
        root = Path(worker['worker_root'])
        directory(root)
        directory(root / 'secrets')
        directory(root / 'environment', 0o755)
        directory(root / 'environment' / 'deps', 0o755)
        directory(root / 'environment' / 'native', 0o755)
        directory(root / 'api-data', 0o700, 10001)
        for name in ['api_token', 'compiler_token', 'publisher_token']:
            path = root / 'secrets' / name
            if path.exists():
                require(not path.is_symlink() and path.stat().st_uid == 0, 'UNSAFE_TOKEN')
                token = path.read_text().strip()
            else:
                token = secrets.token_hex(32)
            require(re.fullmatch('[0-9a-f]{64}', token), 'TOKEN_FORMAT_INVALID')
            immutable(path, (token + '\n').encode(), 0o400)
            immutable(path.with_name(name + '.container'), (token + '\n').encode(), 0o444)
        instance_env = dict(env, worker_instance_id=worker['worker_id'], image_digest=images['compiler'])
        instance_env.pop('environment_sha256', None)
        instance_env['environment_sha256'] = digest(canonical(instance_env))
        immutable(root / 'environment' / 'environment.json', canonical(instance_env) + b'\n')
        for name in ['dependency-lock.json', 'toolchain-lock.json']:
            immutable(root / 'environment' / name, (SHARED / name).read_bytes())
        policy = {'schema': 'test03-execution-policy-v1', 'repository': 'randogelist/Testboke',
                  'base_branch': worker['admission_branch'], 'base_commit': worker['admission_commit'],
                  'provider_commit': provider, 'worker_id': worker['worker_id'], 'run_id': RUN_ID, 'execution_enabled': True}
        immutable(root / 'secrets' / 'test03_execution_policy', canonical(policy) + b'\n')
        delivery = {'schema': 'test03-execution-delivery-config-v1', 'run_id': RUN_ID, 'provider_commit': provider,
                    'image': images['compiler'], 'toolchain_dir': str(TOOLCHAIN),
                    'environment_dir': str(root / 'environment'), 'shared_environment_dir': str(SHARED), 'slot': slot, 'base_branch': worker['admission_branch']}
        immutable(root / 'delivery-config.json', canonical(delivery) + b'\n', 0o600)
        port = 19459 + int(slot)
        project = 'spinal-test03-' + slot
        with socket.socket() as sock:
            try:
                sock.bind(('127.0.0.1', port))
            except OSError:
                current = json.loads(docker('inspect', project + '-api-1'))[0]
                require(current['Config']['Labels'].get('com.docker.compose.project') == project and
                        current['NetworkSettings']['Ports'].get('8080/tcp') == [{'HostIp': '127.0.0.1', 'HostPort': str(port)}], 'API_PORT_OCCUPIED')
        compose_env = dict(os.environ, TEST03_RUN_ID=RUN_ID, TEST03_SLOT=slot, TEST03_PROVIDER_COMMIT=provider,
                           TEST03_COMPILER_IMAGE=images['compiler'], TEST03_API_IMAGE=images['api'],
                           TEST03_API_PORT=str(port), TEST03_WORKER_ROOT=str(root), TEST03_TOOLCHAIN_DIR=str(TOOLCHAIN),
                           TEST03_AUDIT_LOCK=str(ROOT / 'audit.lock'),
                           TEST03_SHARED_ENV=str(SHARED), TEST03_FIXTURES=str(ROOT / 'fixtures'))
        prefix = ['compose', '-f', str(LAB / 'compose.yaml')]
        docker(*prefix, 'config', '--quiet', env=compose_env)
        docker(*prefix, 'up', '-d', '--wait', '--wait-timeout', '150', env=compose_env, timeout=165)
        api_health = health(port)
        require(api_health.get('schema') == 'test03-execution-api-health-v1' and api_health.get('service') == 'test03-execution-api' and api_health.get('run_id') == RUN_ID and
                api_health.get('execution_enabled') is True and api_health.get('worker_id') == worker['worker_id'] and
                api_health.get('base_branch') == worker['admission_branch'], 'API_HEALTH_IDENTITY_MISMATCH')
        rows.append({'slot': slot, 'worker_id': worker['worker_id'], 'api_url': worker['api_origin'],
                     'state': 'healthy', 'api_image': images['api'], 'compiler_image': images['compiler'],
                     'admission_branch': worker['admission_branch'], 'admission_commit': worker['admission_commit'],
                     'execution_enabled': True, 'startup_seconds': round(time.monotonic() - began, 6)})
    stage('delivery_install')
    run(['bash', str(LAB / 'install_delivery.sh')], timeout=60)
    stage('verify_isolation')
    identities = []
    for row in rows:
        project = 'spinal-test03-' + row['slot']
        ids = docker('ps', '-aq', '--filter', 'label=com.docker.compose.project=' + project).split()
        require(len(ids) == 2, 'PAIR_CONTAINER_COUNT_MISMATCH')
        observed = json.loads(docker('inspect', *ids))
        services = {item['Config']['Labels']['com.docker.compose.service']: item for item in observed}
        require(set(services) == {'api', 'compiler'}, 'PAIR_SERVICES_MISMATCH')
        for service, item in services.items():
            require(item['State']['Running'] and item['State']['Health']['Status'] == 'healthy' and
                    item['Image'] == images[service] and item['Config']['User'] == '10001:10001' and
                    item['HostConfig']['ReadonlyRootfs'] is True and item['HostConfig']['CgroupParent'] == 'spinal-test03.slice' and
                    item['Config']['Labels']['io.spinal.source_revision'] == provider and item['Config']['Labels']['io.spinal.slot'] == row['slot'], 'CONTAINER_CONFIGURATION_MISMATCH')
            require(item['Config']['Labels'].get('io.spinal.run_id') == RUN_ID and
                    item['Config']['Labels'].get('io.spinal.profile') == 'TEST03_PARALLEL_EXECUTION_V1', 'CONTAINER_RUN_MISMATCH')
            require(item['HostConfig']['Memory'] == (512 if service == 'api' else 4096) * 1024 * 1024, 'MEMORY_LIMIT_MISMATCH')
            if service == 'compiler':
                lane = [mount for mount in item['Mounts'] if mount['Destination'] == '/coordination/audit.lock']
                require(len(lane) == 1 and lane[0]['Source'] == str(ROOT / 'audit.lock') and lane[0]['RW'] is False,
                        'AUDIT_LANE_MISMATCH')
            networks = set(item['NetworkSettings']['Networks'])
            require(networks == ({project + '_backend', project + '_frontend'} if service == 'api' else {project + '_backend'}), 'NETWORK_MEMBERSHIP_MISMATCH')
            identities.append(item['Id'])
        require(services['api']['NetworkSettings']['Ports'].get('8080/tcp') == [{'HostIp': '127.0.0.1', 'HostPort': str(19459 + int(row['slot']))}], 'API_BINDING_MISMATCH')
        require(not any(services['compiler']['NetworkSettings']['Ports'].values()), 'COMPILER_PUBLISHED_PORT')
        nets = json.loads(docker('network', 'inspect', project + '_backend', project + '_frontend'))
        require(nets[0]['Internal'] is True and nets[1]['Internal'] is False, 'NETWORK_ISOLATION_MISMATCH')
        row['api_container_id'] = services['api']['Id']
        row['compiler_container_id'] = services['compiler']['Id']
    require(len(set(identities)) == 12, 'CONTAINER_IDENTITY_REUSE')
    require(old_containers() == before, 'FROZEN_TEST02_CHANGED')
    health(19437)
    result = {'schema': 'test03-execution-deployment-v1', 'run_id': RUN_ID, 'status': 'PASS', 'source_revision': provider,
              'testboke_revision': consumer, 'execution_enabled': True, 'lean_executed': True, 'protocol_feeds_sent': False, 'preflight_only': True,
              'preflight_evidence_reused': True, 'lean_executed_in_this_deployment_job': False,
              'concurrent_compilation_tested': False, 'frozen_test02_unchanged': True,
              'resource_slice': 'spinal-test03.slice', 'memory_max_bytes': 12 * 1024 ** 3,
              'workers': rows, 'milestones': TIMINGS, 'elapsed_seconds': round(time.monotonic() - START, 6),
              'observed_at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat()}
    report = ROOT / 'reports' / (provider + '.deployment.json')
    if report.exists() or report.is_symlink():
        require(report.is_file() and not report.is_symlink() and report.stat().st_uid == 0, 'UNSAFE_REPORT')
    descriptor, temporary = tempfile.mkstemp(prefix=report.name + '.', dir=report.parent)
    with os.fdopen(descriptor, 'wb') as stream:
        stream.write(canonical(result) + b'\n')
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, report)
    print('TEST03_EXECUTION_DEPLOYMENT=' + json.dumps(result, sort_keys=True), flush=True)


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        code = str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__
        print('TEST03_EXECUTION_FAILURE=' + json.dumps({'stage': STAGE, 'error_code': code, 'exit_code': 1}), flush=True)
        raise SystemExit(1) from None

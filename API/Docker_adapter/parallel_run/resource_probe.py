#!/usr/bin/env python3
"""Run the bounded Test03 compiler preflight in a disposable Netcup Docker container."""
import argparse
import datetime
import hashlib
import json
import os
import re
import socket
import stat
import subprocess
import time
import uuid
from pathlib import Path

HOST = 'v2202607376101477840'
DOCKER = ['docker', '--host', 'unix:///var/run/docker.sock']
MEMORY = 4 * 1024 * 1024 * 1024
TMPFS = 512 * 1024 * 1024
PARENT_MEMORY = 12 * 1024 * 1024 * 1024
SLICE = 'spinal-test03.slice'
TIMEOUT = 540


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()


def digest(raw):
    return 'sha256:' + hashlib.sha256(raw).hexdigest()


def require(value, code):
    if not value:
        raise ValueError(code)


def read_json(path):
    return json.loads(Path(path).read_text())


def atomic_json(path, value):
    path = Path(path)
    temporary = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    with temporary.open('xb') as stream:
        stream.write(canonical(value) + b'\n')
        stream.flush()
        os.fsync(stream.fileno())
    temporary.chmod(0o444)
    os.replace(temporary, path)
    descriptor = os.open(path.parent, os.O_DIRECTORY | os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def run(command, timeout=30):
    result = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
    require(result.returncode == 0, 'PROBE_COMMAND_FAILED')
    return result.stdout


def inspect(name):
    rows = json.loads(run(DOCKER + ['inspect', name]))
    require(len(rows) == 1, 'PROBE_CONTAINER_INSPECTION_FAILED')
    return rows[0]


def memory_events(group):
    values = dict(row.split() for row in (group / 'memory.events').read_text().splitlines())
    require({'oom', 'oom_kill'} <= set(values), 'PROBE_PARENT_OOM_COUNTERS_MISSING')
    return {name: int(values[name]) for name in ['oom', 'oom_kill', 'oom_group_kill']
            if name in values}


def receipt_valid(receipt):
    return (isinstance(receipt, dict) and receipt.get('lean_executed') is True and
            receipt.get('simulation') is False and
            digest(canonical({k: v for k, v in receipt.items() if k != 'receipt_sha256'})) ==
            receipt.get('receipt_sha256'))


def sample_memory(container, observation):
    """Record observed cgroup peaks, not process RSS or an asserted final lifetime peak."""
    pid = container.get('State', {}).get('Pid', 0)
    if not pid:
        return
    try:
        rows = Path('/proc/' + str(pid) + '/cgroup').read_text().splitlines()
        relative = next(row.split(':', 2)[2] for row in rows if row.startswith('0::'))
        root = Path('/sys/fs/cgroup').resolve()
        group = (root / relative.lstrip('/')).resolve()
        require(group.is_relative_to(root) and SLICE in group.parts, 'PROBE_CGROUP_MISMATCH')
        peak = int((group / 'memory.peak').read_text().strip())
        current = int((group / 'memory.current').read_text().strip())
        observation['peak_bytes'] = max(observation['peak_bytes'] or 0, peak)
        observation['sampled_peak_current_bytes'] = max(
            observation['sampled_peak_current_bytes'] or 0, current)
        events = dict(row.split() for row in (group / 'memory.events').read_text().splitlines())
        for key in ['oom', 'oom_kill', 'oom_group_kill']:
            if key in events:
                observation['observed_memory_events'][key] = max(
                    observation['observed_memory_events'][key] or 0, int(events[key]))
        observation['samples'] += 1
    except (OSError, StopIteration):
        # A short-lived cgroup can disappear between inspect and reading memory.peak.
        # Missing measurements never substitute for the required exit/OOM checks.
        pass


def check_limits(container, image):
    config = container['HostConfig']
    require(container['Image'] == image and config['Memory'] == MEMORY and
            config['MemorySwap'] == MEMORY and config['CgroupParent'] == SLICE and
            config['ReadonlyRootfs'] is True and config['NetworkMode'] == 'none' and
            config['NanoCpus'] == 1000000000 and
            container['Config']['User'] == '10001:10001', 'PROBE_CONTAINER_LIMITS_MISMATCH')
    options = set(config.get('Tmpfs', {}).get('/tmp', '').split(','))
    require('size=512m' in options and 'mode=1777' in options and
            {'rw', 'nosuid', 'nodev'} <= options, 'PROBE_TMPFS_LIMIT_MISMATCH')


def prepare(args, attempt, report):
    shared = Path(args.shared_environment).resolve()
    toolchain = Path(args.toolchain).resolve()
    source = Path(args.fixture_source).resolve()
    require(shared.is_dir() and toolchain.is_dir() and source.is_file(), 'PROBE_INPUT_MISSING')
    original = read_json(shared / 'environment.json')
    require(original.get('ready') is True and digest(canonical(
            {k: v for k, v in original.items() if k != 'environment_sha256'})) ==
            original.get('environment_sha256'), 'FROZEN_ENVIRONMENT_DIGEST_MISMATCH')
    require(not (shared / 'Target.reference.lean').exists(), 'FROZEN_REFERENCE_SOURCE_VISIBLE')
    require(digest(source.read_bytes()) == original['reference_source_sha256'],
            'PROBE_REFERENCE_SOURCE_MISMATCH')
    audit = Path(__file__).with_name('Audit.lean').read_bytes()
    require(digest(audit) == original['audit_source_sha256'], 'PROBE_AUDIT_SOURCE_MISMATCH')
    for key, name in [('dependency_lock_sha256', 'dependency-lock.json'),
                      ('toolchain_lock_sha256', 'toolchain-lock.json')]:
        require(digest(canonical(read_json(shared / name))) == original[key],
                'PROBE_LOCK_MISMATCH')
    image = json.loads(run(DOCKER + ['image', 'inspect', args.image]))[0]
    require(image['Id'] == args.image and
            image['Config'].get('Labels', {}).get('io.spinal.source_revision') == args.provider,
            'PROBE_IMAGE_PROVIDER_MISMATCH')
    slice_info = run(['systemctl', 'show', SLICE, '--property=MemoryMax',
                      '--property=MemorySwapMax', '--property=ActiveState', '--property=ControlGroup'])
    slice_values = dict(row.split('=', 1) for row in slice_info.splitlines() if '=' in row)
    require(all(slice_values.get(key) == value for key, value in
                {'MemoryMax': str(PARENT_MEMORY), 'MemorySwapMax': '0', 'ActiveState': 'active'}.items()),
            'PROBE_PARENT_LIMIT_MISMATCH')
    cgroup_root = Path('/sys/fs/cgroup').resolve()
    group = (cgroup_root / slice_values['ControlGroup'].lstrip('/')).resolve()
    require(group.is_relative_to(cgroup_root) and group.name == SLICE and group.is_dir(),
            'PROBE_PARENT_CGROUP_MISMATCH')
    lock = Path(args.audit_lock)
    require(lock.is_absolute() and lock.is_file() and not lock.is_symlink() and
            lock.stat().st_uid == 0 and stat.S_IMODE(lock.stat().st_mode) == 0o444,
            'PROBE_AUDIT_LOCK_INVALID')
    environment_dir = attempt / 'environment'
    environment_dir.mkdir(mode=0o755)
    environment_dir.chmod(0o755)
    for name in ['dependency-lock.json', 'toolchain-lock.json', 'LICENSE.mathlib']:
        destination = environment_dir / name
        destination.write_bytes((shared / name).read_bytes())
        destination.chmod(0o444)
    for name in ['deps', 'native']:
        require((shared / name).is_dir(), 'PROBE_DEPENDENCY_ROOT_MISSING')
        (environment_dir / name).mkdir(mode=0o755)
        (environment_dir / name).chmod(0o755)
    config = dict(original, ready=False, target_type_sha256=None,
                  image_digest=args.image, worker_instance_id='test03-resource-probe')
    config.pop('environment_sha256', None)
    config['environment_sha256'] = digest(canonical(config))
    atomic_json(environment_dir / 'environment.json', config)
    destination = environment_dir / 'Target.reference.lean'
    destination.write_bytes(source.read_bytes())
    destination.chmod(0o444)
    preflight = attempt / 'preflight'
    preflight.mkdir(mode=0o755)
    preflight.chmod(0o755)
    os.chown(preflight, 10001, 10001)
    report.update(frozen_environment_sha256=original['environment_sha256'],
                  dependency_lock_sha256=original['dependency_lock_sha256'],
                  target_type_sha256=original['target_type_sha256'],
                  audit_lane={'device': str(lock.stat().st_dev), 'inode': str(lock.stat().st_ino)})
    return shared, toolchain, environment_dir, preflight, original, group


def check_preflight(output, original, image, report):
    summary = read_json(output / 'preflight.json')
    environment = read_json(output / 'environment.json')
    reference = read_json(output / 'reference-compile.json')
    negatives = read_json(output / 'negative-audits.json')
    probe = read_json(output / 'reference-probe.json')
    require(receipt_valid(probe) and probe['outcome'] == 'PASS' and probe['exit_code'] == 0 and
            probe['audit']['status'] == 'PASS', 'PROBE_REFERENCE_RECEIPT_INVALID')
    require(summary.get('status') == 'PASS' and summary.get('lean_executed') is True and
            summary.get('simulation') is False and summary['environment'] == environment and
            environment.get('ready') is True and environment['image_digest'] == image and
            environment['worker_instance_id'] == 'test03-resource-probe' and
            environment['dependency_lock_sha256'] == original['dependency_lock_sha256'] and
            environment['toolchain_lock_sha256'] == original['toolchain_lock_sha256'] and
            environment['target_type_sha256'] == original['target_type_sha256'] and
            environment['reference_source_sha256'] == original['reference_source_sha256'] and
            digest(canonical({k: v for k, v in environment.items() if k != 'environment_sha256'})) ==
            environment['environment_sha256'], 'PROBE_PREFLIGHT_ENVIRONMENT_MISMATCH')
    require(reference.get('outcome') == 'PASS' and reference.get('lean_executed') is True and
            reference.get('simulation') is False, 'PROBE_REFERENCE_PAIR_FAILED')
    jobs = []
    for name in ['compiler_1', 'compiler_2']:
        receipt = reference['compiler_results'][name]
        require(receipt_valid(receipt) and receipt['compiler_id'] == name and
                receipt['outcome'] == 'PASS' and receipt['exit_code'] == 0 and
                receipt['audit']['status'] == 'PASS' and receipt['audit']['origins_verified'] is True and
                receipt['audit'].get('audit_lane', {}).get('lock_mode') == 'exclusive_flock' and
                type(receipt['audit'].get('audit_lane_wait_ms')) is int,
                'PROBE_REFERENCE_PAIR_RECEIPT_INVALID')
        timing = receipt.get('compile_timing', {})
        require(type(timing.get('started_monotonic_ms')) is int and
                type(timing.get('finished_monotonic_ms')) is int and
                timing['started_monotonic_ms'] < timing['finished_monotonic_ms'] and
                timing.get('elapsed_ms') == timing['finished_monotonic_ms'] - timing['started_monotonic_ms'] and
                timing.get('clock_domain') == 'authorized-netcup-host-monotonic',
                'PROBE_COMPILER_TIMING_MISSING')
        jobs.append(receipt['job_id'])
    require(len(set(jobs)) == 2, 'PROBE_REFERENCE_JOBS_NOT_DISTINCT')
    require(negatives.get('status') == 'PASS' and negatives.get('lean_executed') is True and
            negatives.get('simulation') is False and len(negatives['cases']) == 2 and
            {row['case'] for row in negatives['cases']} == {'missing_target', 'sorry_target'},
            'PROBE_NEGATIVE_AUDITS_MISSING')
    cases = []
    for item in negatives['cases']:
        receipt = item['receipt']
        require(item['passed'] is True and receipt_valid(receipt) and receipt['exit_code'] == 0 and
                receipt['outcome'] == 'FAIL' and receipt['audit']['status'] == 'FAIL',
                'PROBE_NEGATIVE_AUDIT_NOT_REJECTED')
        cases.append({'case': item['case'], 'passed': True, 'compile_exit_code': 0,
                      'audit_status': 'FAIL'})
    report.update(lean_executed=True, environment_sha256=environment['environment_sha256'],
                  preflight={'status': 'PASS', 'reference_pair_pass': True,
                             'negative_audit_cases': cases})


def probe(args, report):
    require(socket.gethostname().split('.')[0] == HOST and os.geteuid() == 0,
            'NETCUP_ROOT_REQUIRED')
    require(re.fullmatch(r'sha256:[0-9a-f]{64}', args.image) and
            re.fullmatch(r'[0-9a-f]{40}', args.provider), 'PROBE_PINS_REQUIRED')
    destination = Path(args.output).resolve()
    destination.mkdir(parents=True, exist_ok=True)
    attempt = destination / ('attempt-' + uuid.uuid4().hex)
    attempt.mkdir(mode=0o755)
    attempt.chmod(0o755)
    shared, toolchain, environment_dir, output, original, parent_group = prepare(args, attempt, report)
    name = 'spinal-test03-resource-' + uuid.uuid4().hex[:16]
    label = 'io.spinal.test03.resource-probe=' + args.provider
    command = DOCKER + ['create', '--name', name, '--label', label,
        '--network', 'none', '--read-only', '--user', '10001:10001',
        '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges',
        '--memory', '4g', '--memory-swap', '4g', '--cpus', '1', '--pids-limit', '256',
        '--cgroup-parent', SLICE, '--tmpfs', '/tmp:rw,nosuid,nodev,size=512m,mode=1777',
        '--mount', 'type=bind,src=' + str(environment_dir) + ',dst=/environment,readonly',
        '--mount', 'type=bind,src=' + str(shared / 'deps') + ',dst=/environment/deps,readonly',
        '--mount', 'type=bind,src=' + str(shared / 'native') + ',dst=/environment/native,readonly',
        '--mount', 'type=bind,src=' + str(toolchain) + ',dst=/toolchain,readonly',
        '--mount', 'type=bind,src=' + str(output) + ',dst=/output',
        '--mount', 'type=bind,src=' + str(Path(args.audit_lock).resolve()) + ',dst=/coordination/audit.lock,readonly',
        '--env', 'TEST03_AUDIT_LOCK=/coordination/audit.lock',
        '--env', 'TEST02_EXECUTION_HOST=' + HOST, '--entrypoint', 'python3',
        args.image, '/app/compiler.py', 'preflight', '--output', '/output']
    started = time.monotonic()
    container_created = False
    before_events = memory_events(parent_group)
    report['parent_memory_events'] = {'before': before_events, 'after': None, 'delta': None}
    try:
        run(command, timeout=60)
        container_created = True
        run(DOCKER + ['start', name], timeout=30)
        while True:
            container = inspect(name)
            check_limits(container, args.image)
            report['container_limits_verified'] = True
            sample_memory(container, report['resource_peak'])
            if not container['State']['Running']:
                break
            require(time.monotonic() - started < TIMEOUT, 'PROBE_TIMEOUT')
            time.sleep(0.5)
        report.update(container_exit_code=container['State']['ExitCode'],
                      oom_killed=container['State']['OOMKilled'])
        reference = output / 'reference-probe.json'
        if reference.is_file() and receipt_valid(read_json(reference)):
            report['lean_executed'] = True
        require(report['container_exit_code'] == 0 and report['oom_killed'] is False,
                'PROBE_CONTAINER_FAILED')
        events = report['resource_peak']['observed_memory_events']
        require(not events['oom_kill'] and not events['oom_group_kill'], 'PROBE_OBSERVED_OOM_KILL')
        check_preflight(output, original, args.image, report)
        report['status'] = 'PASS'
    finally:
        report['container_elapsed_ms'] = int((time.monotonic() - started) * 1000)
        if container_created:
            # The unique name and exact ownership label fence cleanup to this probe alone.
            owned = inspect(name)
            require(owned['Config'].get('Labels', {}).get('io.spinal.test03.resource-probe') ==
                    args.provider, 'PROBE_CLEANUP_OWNERSHIP_MISMATCH')
            logs = subprocess.run(DOCKER + ['logs', name], capture_output=True, timeout=30)
            (attempt / 'container.stdout.log').write_bytes(logs.stdout)
            (attempt / 'container.stderr.log').write_bytes(logs.stderr)
            reference = output / 'reference-probe.json'
            if reference.is_file() and receipt_valid(read_json(reference)):
                report['lean_executed'] = True
            run(DOCKER + ['rm', '--force', name])
        after_events = memory_events(parent_group)
        delta = {key: after_events[key] - before_events[key] for key in before_events}
        report['parent_memory_events'].update(after=after_events, delta=delta)
        require(all(value == 0 for value in delta.values()), 'PROBE_PARENT_OOM_EVENT')


def main():
    parser = argparse.ArgumentParser()
    for name in ['image', 'toolchain', 'shared-environment', 'fixture-source', 'output', 'provider',
                 'audit-lock']:
        parser.add_argument('--' + name, required=True)
    args = parser.parse_args()
    started = time.monotonic()
    report = {'schema': 'test03-resource-probe-v1', 'status': 'FAIL',
        'source_revision': args.provider, 'image_digest': args.image,
        'started_at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'memory_limit_bytes': MEMORY, 'memory_swap_limit_bytes': MEMORY,
        'tmpfs_limit_bytes': TMPFS, 'lean_heap_limit_mib': 1024,
        'audit_heap_limit_mib': 4096, 'audit_serialized': True,
        'cpu_limit_nanocpus': 1000000000,
        'resource_slice': SLICE, 'parent_memory_limit_bytes': PARENT_MEMORY,
        'container_limits_verified': False, 'container_exit_code': None, 'oom_killed': None,
        'preflight': {'status': 'NOT_RUN', 'reference_pair_pass': False, 'negative_audit_cases': []},
        'resource_peak': {'measurement': 'observed_cgroup_v2_memory.peak', 'peak_bytes': None,
                          'sampled_peak_current_bytes': None, 'samples': 0,
                          'observed_memory_events': {'oom': None, 'oom_kill': None,
                                                     'oom_group_kill': None},
                          'includes_file_cache': True, 'complete_lifetime_peak': False},
        'lean_executed': None, 'simulation': False, 'protocol_feeds_sent': False,
        'preflight_only': True, 'certified_admission': False}
    try:
        probe(args, report)
    except Exception as error:
        code = str(error)
        if not re.fullmatch('[A-Z][A-Z0-9_]{0,79}', code):
            code = type(error).__name__.upper()
        report['status'] = 'FAIL'
        report['failure_code'] = code
    report['elapsed_ms'] = int((time.monotonic() - started) * 1000)
    report['finished_at_utc'] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    destination = Path(args.output)
    if destination.is_dir():
        atomic_json(destination / 'resource-probe.json', report)
    print('TEST03_RESOURCE_PROBE=' + canonical(report).decode(), flush=True)
    return 0 if report['status'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())

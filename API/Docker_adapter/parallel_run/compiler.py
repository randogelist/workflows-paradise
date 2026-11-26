#!/usr/bin/env python3
"""Test03 real execution compiler with authenticated process timing; Netcup Docker only."""
import argparse
import base64
import contextlib
import datetime
import fcntl
import hashlib
import hmac
import json
import os
import re
import shutil
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HOST = 'v2202607376101477840'
MODULE = 'Mathlib/Combinatorics/SimpleGraph/Cayley'
TARGET = 'SimpleGraph.mulCayley_compl_singleton_one'
TOOLCHAIN = 'leanprover/lean4:v4.33.0'
AXIOMS = ['propext', 'Classical.choice', 'Quot.sound']
DIGEST = re.compile(r'sha256:[0-9a-f]{64}\Z')
MAX_SOURCE = 128 * 1024
MAX_SELECTED = 20 * 1024 * 1024
BINDING_FIELDS = {'registration_id', 'lease_id', 'lease_generation', 'workspace_epoch',
                  'attempt_id', 'source_revision', 'source_sha256', 'target_type_sha256',
                  'environment_sha256', 'dependency_lock_sha256', 'worker_instance_id',
                  'container_identity'}


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()


def digest(raw):
    return 'sha256:' + hashlib.sha256(raw).hexdigest()


def json_digest(value):
    return digest(canonical(value))


def require(condition, code):
    if not condition:
        raise ValueError(code)


def execution_guard():
    require(os.environ.get('TEST02_EXECUTION_HOST') == HOST and Path('/.dockerenv').is_file(),
            'NETCUP_DOCKER_REQUIRED')


def audit_lock_path():
    path = Path(os.environ.get('TEST03_AUDIT_LOCK', ''))
    require(str(path) == '/coordination/audit.lock' and path.is_file() and not path.is_symlink(),
            'AUDIT_LANE_REQUIRED')
    metadata = path.stat()
    require(metadata.st_uid == 0 and stat.S_IMODE(metadata.st_mode) == 0o444,
            'AUDIT_LANE_PERMISSIONS')
    return path


@contextlib.contextmanager
def audit_lane():
    descriptor = os.open(audit_lock_path(), os.O_RDONLY | os.O_NOFOLLOW)
    started = time.monotonic_ns() // 1000000
    acquired = False
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        acquired = True
        timestamp = time.monotonic_ns() // 1000000
        metadata = os.fstat(descriptor)
        record = {'lock_mode': 'exclusive_flock', 'device': str(metadata.st_dev),
                  'inode': str(metadata.st_ino), 'wait_ms': timestamp - started,
                  'acquired_monotonic_ms': timestamp,
                  'clock_domain': 'authorized-netcup-host-monotonic'}
        yield record
        record['released_monotonic_ms'] = time.monotonic_ns() // 1000000
    finally:
        if acquired:
            fcntl.flock(descriptor, fcntl.LOCK_UN)
        os.close(descriptor)


def unique_object(pairs):
    value = {}
    for key, item in pairs:
        require(key not in value, 'DUPLICATE_FIELD')
        value[key] = item
    return value


def read_json(path):
    return json.loads(Path(path).read_text(), object_pairs_hook=unique_object)


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    with temporary.open('xb') as stream:
        stream.write(canonical(value) + b'\n')
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)
    descriptor = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def file_record(path, relative):
    require(path.is_file() and not path.is_symlink(), 'MEMBER_NOT_REGULAR')
    checksum = hashlib.sha256()
    size = 0
    with path.open('rb') as stream:
        while chunk := stream.read(1024 * 1024):
            checksum.update(chunk)
            size += len(chunk)
    return {'path': relative, 'size_bytes': size, 'sha256': 'sha256:' + checksum.hexdigest()}


def selected_inventory(root):
    root = Path(root)
    values = []
    for path in sorted(root.rglob('*')):
        if path.is_file() or path.is_symlink():
            relative = path.relative_to(root).as_posix()
            require(relative.startswith(MODULE + '.') and '..' not in path.parts,
                    'UNEXPECTED_OWNED_MEMBER')
            values.append(file_record(path, relative))
    require(any(item['path'] == MODULE + '.olean' and item['size_bytes'] > 0 for item in values),
            'OWNED_OLEAN_MISSING')
    require(sum(item['size_bytes'] for item in values) <= MAX_SELECTED, 'OWNED_OUTPUT_TOO_LARGE')
    return values


def verify_members(root, records):
    root = Path(root)
    for item in records:
        path = Path(item['path'])
        require(not path.is_absolute() and '..' not in path.parts and path.as_posix() == item['path'],
                'UNSAFE_MEMBER_PATH')
        require(file_record(root / path, item['path']) == item, 'ENVIRONMENT_MEMBER_MISMATCH')


def verify_exact_inventory(root, records, links=None):
    root = Path(root)
    links = links or []
    expected = {item['path'] for item in records} | {item['path'] for item in links}
    actual = {path.relative_to(root).as_posix() for path in root.rglob('*')
              if path.is_file() or path.is_symlink()}
    require(actual == expected, 'ENVIRONMENT_INVENTORY_MISMATCH')
    verify_members(root, records)
    for item in links:
        path = root / item['path']
        require(path.is_symlink() and os.readlink(path) == item['target'] and
                path.resolve().is_relative_to(root.resolve()), 'TOOLCHAIN_LINK_MISMATCH')


class Environment:
    def __init__(self, allow_candidate=False):
        execution_guard()
        audit_lock_path()
        self.root = Path(os.environ.get('ENVIRONMENT_ROOT', '/environment'))
        self.toolchain = Path(os.environ.get('LEAN_TOOLCHAIN_ROOT', '/toolchain'))
        self.deps = self.root / 'deps'
        self.config = read_json(self.root / 'environment.json')
        self.lock = read_json(self.root / 'dependency-lock.json')
        self.toolchain_lock = read_json(self.root / 'toolchain-lock.json')
        config = self.config
        require(config.get('schema') == 'test02-environment-v1' and config.get('toolchain') == TOOLCHAIN,
                'ENVIRONMENT_PROFILE_MISMATCH')
        require(config.get('allowed_axioms') == AXIOMS, 'AXIOM_POLICY_MISMATCH')
        require(json_digest(self.lock) == config['dependency_lock_sha256'], 'DEPENDENCY_LOCK_MISMATCH')
        require(json_digest(self.toolchain_lock) == config['toolchain_lock_sha256'], 'TOOLCHAIN_LOCK_MISMATCH')
        require(config['compiler_sha256'] == digest((self.toolchain / 'bin/lean').read_bytes()),
                'COMPILER_BINARY_MISMATCH')
        if not allow_candidate:
            require(config.get('ready') is True and DIGEST.fullmatch(config.get('target_type_sha256', '')),
                    'ENVIRONMENT_NOT_READY')
            require(json_digest({k: v for k, v in config.items() if k != 'environment_sha256'}) ==
                    config.get('environment_sha256'), 'ENVIRONMENT_DIGEST_MISMATCH')
            require(not (self.root / 'Target.reference.lean').exists(), 'REFERENCE_SOURCE_VISIBLE')
        verify_exact_inventory(self.deps, self.lock['members'])
        verify_exact_inventory(self.root / 'native', self.lock['native_members'])
        verify_exact_inventory(self.toolchain, self.toolchain_lock['members'],
                               self.toolchain_lock.get('symlinks', []))
        require(not list(self.deps.glob(MODULE + '.*')), 'CACHED_TARGET_FORBIDDEN')
        require(not list((self.toolchain / 'lib/lean').glob(MODULE + '.*')), 'TOOLCHAIN_TARGET_FORBIDDEN')
        require(config.get('image_digest', '').startswith('sha256:'), 'IMAGE_PIN_REQUIRED')
        self.container_identity = socket.gethostname()
        self.worker_instance_id = config['worker_instance_id']
        self.audit_source = Path(__file__).with_name('Audit.lean').read_bytes()
        require(digest(self.audit_source) == config['audit_source_sha256'], 'AUDIT_SOURCE_MISMATCH')

    def child_environment(self, search_root):
        return {'PATH': str(self.toolchain / 'bin') + ':/usr/bin:/bin', 'HOME': '/tmp',
                'LANG': 'C.UTF-8', 'LC_ALL': 'C.UTF-8',
                'LEAN_PATH': str(search_root),
                'LD_LIBRARY_PATH': str(self.toolchain / 'lib') + ':' + str(self.root / 'native')}

    def public(self):
        return {key: self.config[key] for key in ['environment_sha256', 'dependency_lock_sha256',
                'target_type_sha256', 'toolchain', 'compiler_sha256', 'image_digest', 'allowed_axioms']}


def process(command, cwd, environment, timing=None):
    with tempfile.TemporaryFile() as log:
        started_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
        started_ms = time.monotonic_ns() // 1000000
        job = subprocess.Popen(command, cwd=cwd, env=environment, stdout=log,
                               stderr=subprocess.STDOUT, start_new_session=True)
        timed_out = False
        try:
            code = job.wait(timeout=120)
        except subprocess.TimeoutExpired:
            timed_out = True
            os.killpg(job.pid, signal.SIGKILL)
            code = job.wait()
        finished_ms = time.monotonic_ns() // 1000000
        finished_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
        if timing is not None:
            timing.update(started_at_utc=started_at, finished_at_utc=finished_at,
                          started_monotonic_ms=started_ms, finished_monotonic_ms=finished_ms,
                          elapsed_ms=finished_ms-started_ms, process_id=job.pid,
                          clock_domain='authorized-netcup-host-monotonic')
        log.seek(0)
        raw = log.read(2 * 1024 * 1024 + 1)
    require(len(raw) <= 2 * 1024 * 1024, 'COMPILER_LOG_TOO_LARGE')
    output = raw.decode('utf-8', errors='replace')
    return code, output, timed_out


def tail(output):
    lines = output.splitlines()
    return [line[:2000] for line in lines[-15:]]


def import_overlay(dependencies, owned, destination):
    """Lean resolves by package root, so merge the owned leaf with verified dependency directories."""
    dependencies, owned, destination = map(Path, [dependencies, owned, destination])
    destination.mkdir()
    ancestors = {Path(*Path(MODULE).parts[:i]).as_posix()
                 for i in range(1, len(Path(MODULE).parts))}

    def walk(source, target, relative=''):
        for child in sorted(source.iterdir()):
            name = (relative + '/' + child.name).lstrip('/')
            output = target / child.name
            require(not name.startswith(MODULE + '.'), 'CACHED_TARGET_FORBIDDEN')
            if name in ancestors:
                require(child.is_dir(), 'DEPENDENCY_ANCESTOR_MISSING')
                output.mkdir()
                walk(child, output, name)
            else:
                output.symlink_to(child, target_is_directory=child.is_dir())

    walk(dependencies, destination)
    for member in selected_inventory(owned):
        target = destination / member['path']
        target.parent.mkdir(parents=True, exist_ok=True)
        require(not target.exists() and not target.is_symlink(), 'OWNED_MODULE_COLLISION')
        target.symlink_to(owned / member['path'])
    return destination


def audit_outputs(environment, output, directory, expected_type):
    before = selected_inventory(output)
    require(not list(environment.deps.glob(MODULE + '.*')), 'CACHED_TARGET_FORBIDDEN')
    audit = Path(directory) / 'Audit.lean'
    audit.write_bytes(environment.audit_source)
    search_root = import_overlay(environment.deps, output, Path(directory) / 'imports')
    command = [str(environment.toolchain / 'bin/lean'), '-M', '4096', '-R', str(directory),
               '-o', str(Path(directory) / 'Audit.olean'), str(audit)]
    audit_timing = {}
    with audit_lane() as lane:
        code, log, timed_out = process(command, directory, environment.child_environment(search_root), audit_timing)
    records = []
    for line in log.splitlines():
        marker = 'TEST02_AUDIT_JSON='
        if marker in line:
            try:
                records.append(json.loads(line.split(marker, 1)[1], object_pairs_hook=unique_object))
            except (ValueError, TypeError):
                pass
    result = {'status': 'FAIL', 'target_name': TARGET, 'target_is_theorem': False,
              'target_type_sha256': None, 'axioms': [], 'consumer_exit_code': code,
              'origins_verified': False, 'timed_out': timed_out, 'timing': audit_timing,
              'audit_lane_wait_ms': lane['wait_ms'], 'audit_lane': lane}
    after = selected_inventory(output)
    require(before == after, 'AUDIT_MUTATED_BINARY')
    if code == 0 and not timed_out and len(records) == 1:
        record = records[0]
        type_hash = digest(record.get('type_repr', '').encode())
        axioms = record.get('axioms')
        if (record.get('target_name') == TARGET and record.get('target_is_theorem') is True and
                isinstance(record.get('type_repr'), str) and record['type_repr'] and
                isinstance(axioms, list) and all(isinstance(x, str) and x in AXIOMS for x in axioms) and
                record.get('resolved_olean') == str((output / (MODULE + '.olean')).resolve()) and
                len(set(axioms)) == len(axioms) and (expected_type is None or type_hash == expected_type)):
            result.update(status='PASS', target_is_theorem=True, target_type_sha256=type_hash,
                          axioms=axioms, origins_verified=True,
                          imported_module=MODULE.replace('/', '.'),
                          imported_inventory_sha256=json_digest(before),
                          resolved_olean=record['resolved_olean'],
                          imported_search_roots=['owned-output', 'verified-dependencies', 'pinned-toolchain'])
    return result, log


def compile_one(environment, binding, source, compiler_id, root, expected_type):
    job_id = str(uuid.uuid4())
    directory = root / compiler_id
    source_root = directory / 'source'
    output = directory / 'output'
    audit_root = directory / 'audit'
    source_path = source_root / (MODULE + '.lean')
    source_path.parent.mkdir(parents=True)
    (output / MODULE).parent.mkdir(parents=True)
    audit_root.mkdir(parents=True)
    source_path.write_bytes(source)
    command = [str(environment.toolchain / 'bin/lean'), '-M', '1024', '-R', str(source_root),
               '-o', str(output / (MODULE + '.olean')), '-i', str(output / (MODULE + '.ilean')),
               str(source_path)]
    compile_timing = {}
    code, log, timed_out = process(command, source_root, environment.child_environment(environment.deps), compile_timing)
    require(source_path.read_bytes() == source, 'COMPILER_MUTATED_SOURCE')
    audit = {'status': 'NOT_RUN', 'target_name': TARGET, 'target_is_theorem': False,
             'target_type_sha256': None, 'axioms': [], 'consumer_exit_code': None,
             'origins_verified': False}
    inventory = []
    if code == 0 and not timed_out:
        try:
            inventory = selected_inventory(output)
            audit, audit_log = audit_outputs(environment, output, audit_root, expected_type)
            log += audit_log
        except ValueError as error:
            audit['status'] = 'FAIL'
            log += '\nTEST02_AUDIT_REJECTED:' + str(error) + '\n'
    passed = code == 0 and audit['status'] == 'PASS' and not timed_out
    receipt = {'compiler_id': compiler_id, 'job_id': job_id, 'binding': binding,
               'outcome': 'PASS' if passed else 'FAIL', 'exit_code': code,
               'compile_timing': compile_timing, 'audit': audit, 'tail': tail(log), 'output_inventory': inventory,
               'output_inventory_sha256': json_digest(inventory),
               'lean_executed': True, 'simulation': False, 'timed_out': timed_out}
    receipt['receipt_sha256'] = json_digest(receipt)
    return receipt, output


def validate_binding(environment, binding, source):
    require(isinstance(binding, dict) and set(binding) == BINDING_FIELDS, 'BINDING_SHAPE')
    for key in ['lease_generation', 'workspace_epoch', 'source_revision']:
        require(type(binding[key]) is int and binding[key] > 0, 'BINDING_NUMBER')
    for key in BINDING_FIELDS - {'lease_generation', 'workspace_epoch', 'source_revision'}:
        require(isinstance(binding[key], str) and 1 <= len(binding[key]) <= 256, 'BINDING_TEXT')
    require(binding['source_sha256'] == digest(source), 'SOURCE_HASH_MISMATCH')
    for key in ['target_type_sha256', 'environment_sha256', 'dependency_lock_sha256']:
        require(binding[key] == environment.config[key], 'BINDING_ENVIRONMENT_MISMATCH')
    require(binding['worker_instance_id'] == environment.worker_instance_id and
            binding['container_identity'] == environment.container_identity, 'BINDING_WORKER_MISMATCH')


def compile_pair(environment, request):
    require(isinstance(request, dict) and set(request) == {'schema', 'binding', 'source_utf8'} and
            request['schema'] == 'test02-compile-request-v1' and isinstance(request['source_utf8'], str),
            'COMPILE_REQUEST_SHAPE')
    source = request['source_utf8'].encode()
    require(0 < len(source) <= MAX_SOURCE, 'SOURCE_SIZE')
    binding = request['binding']
    validate_binding(environment, binding, source)
    with tempfile.TemporaryDirectory(prefix='test02-compile-') as temporary:
        root = Path(temporary)
        first, selected_root = compile_one(environment, binding, source, 'compiler_1', root,
                                           environment.config['target_type_sha256'])
        second, _ = compile_one(environment, binding, source, 'compiler_2', root,
                                environment.config['target_type_sha256'])
        passed = first['outcome'] == second['outcome'] == 'PASS'
        selected = []
        if passed:
            require(selected_inventory(selected_root) == first['output_inventory'], 'SELECTED_OUTPUT_CHANGED')
            for item in first['output_inventory']:
                raw = (selected_root / item['path']).read_bytes()
                selected.append({**item, 'bytes_base64': base64.b64encode(raw).decode('ascii')})
        return {'schema': 'test02-compile-result-v1', 'binding': binding,
                'outcome': 'PASS' if passed else 'FAIL',
                'compiler_results': {'compiler_1': first, 'compiler_2': second},
                'selected_files': selected,
                'selected_inventory_sha256': first['output_inventory_sha256'] if passed else None,
                'simulation': False, 'lean_executed': True}


def preflight(args):
    environment = Environment(allow_candidate=True)
    source = (environment.root / 'Target.reference.lean').read_bytes()
    require(digest(source) == environment.config['reference_source_sha256'], 'REFERENCE_SOURCE_MISMATCH')
    version_code, version_output, version_timeout = process(
        [str(environment.toolchain / 'bin/lean'), '--version'], environment.root,
        environment.child_environment(environment.deps))
    require(version_code == 0 and not version_timeout and
            re.search(r'Lean \(version 4\.33\.0(?:[ ,)]|$)', version_output), 'LEAN_VERSION_MISMATCH')
    environment.config['observed_lean_version'] = version_output.strip()
    with tempfile.TemporaryDirectory(prefix='test02-preflight-') as temporary:
        receipt, _ = compile_one(environment, {}, source, 'reference_probe', Path(temporary), None)
    output = Path(args.output)
    atomic_json(output / 'reference-probe.json', receipt)
    if receipt['outcome'] != 'PASS':
        print('TEST02_COMPILER_PREFLIGHT=' + json.dumps({'status': 'FAIL', 'stage': 'reference_probe',
              'exit_code': receipt['exit_code'], 'audit': receipt['audit'], 'tail': receipt['tail'],
              'lean_executed': True, 'simulation': False}, sort_keys=True), flush=True)
    require(receipt['outcome'] == 'PASS', 'REFERENCE_COMPILE_OR_AUDIT_FAILED')
    environment.config['target_type_sha256'] = receipt['audit']['target_type_sha256']
    environment.config['ready'] = True
    environment.config.pop('environment_sha256', None)
    environment.config['environment_sha256'] = json_digest(environment.config)
    binding = {'registration_id': str(uuid.uuid4()), 'lease_id': str(uuid.uuid4()),
               'lease_generation': 1, 'workspace_epoch': 1, 'attempt_id': str(uuid.uuid4()),
               'source_revision': 1, 'source_sha256': digest(source),
               'target_type_sha256': environment.config['target_type_sha256'],
               'environment_sha256': environment.config['environment_sha256'],
               'dependency_lock_sha256': environment.config['dependency_lock_sha256'],
               'worker_instance_id': environment.worker_instance_id,
               'container_identity': environment.container_identity}
    result = compile_pair(environment, {'schema': 'test02-compile-request-v1', 'binding': binding,
                                        'source_utf8': source.decode()})
    require(result['outcome'] == 'PASS', 'REFERENCE_PAIR_FAILED')
    negative_sources = {
        'missing_target': source.replace(b'theorem mulCayley_compl_singleton_one :',
                                         b'theorem mulCayley_compl_singleton_one_negative :'),
        'sorry_target': source.replace(b'  simp [Set.compl_eq_univ_sdiff]', b'  sorry')}
    negatives = []
    for name, negative_source in negative_sources.items():
        require(negative_source != source, 'NEGATIVE_SOURCE_NOT_CHANGED')
        with tempfile.TemporaryDirectory(prefix='test02-negative-') as temporary:
            negative, _ = compile_one(environment, {}, negative_source, name, Path(temporary),
                                       environment.config['target_type_sha256'])
        require(negative['exit_code'] == 0 and negative['outcome'] == 'FAIL' and
                negative['audit']['status'] == 'FAIL', 'NEGATIVE_AUDIT_NOT_REJECTED')
        negatives.append({'case': name, 'source_sha256': digest(negative_source), 'receipt': negative,
                          'passed': True, 'lean_executed': True, 'simulation': False})
    atomic_json(output / 'environment.json', environment.config)
    atomic_json(output / 'reference-compile.json', result)
    atomic_json(output / 'negative-audits.json', {'schema': 'test02-negative-audits-v1',
                'status': 'PASS', 'cases': negatives, 'simulation': False, 'lean_executed': True})
    atomic_json(output / 'preflight.json', {'schema': 'test02-compiler-preflight-v1', 'status': 'PASS',
                'environment': environment.config, 'reference_binding': binding,
                'selected_inventory': result['compiler_results']['compiler_1']['output_inventory'],
                'negative_audit_cases': [{'case': item['case'], 'passed': True,
                  'compile_exit_code': item['receipt']['exit_code'],
                  'audit_status': item['receipt']['audit']['status']} for item in negatives],
                'simulation': False, 'lean_executed': True, 'certified_admission': False})
    print('TEST02_COMPILER_PREFLIGHT=' + json.dumps({'status': 'PASS', **environment.public(),
          'lean_executed': True, 'simulation': False}, sort_keys=True), flush=True)


def reuse(args):
    environment = Environment()
    request = read_json(args.request)
    expected = {'schema', 'binding', 'success_lock_sha256', 'archive_sha256',
                'selected_inventory_sha256', 'selected_inventory'}
    require(set(request) == expected and request['schema'] == 'test02-reuse-request-v1',
            'REUSE_REQUEST_SHAPE')
    binding = request['binding']
    require(set(binding) == BINDING_FIELDS, 'REUSE_BINDING_SHAPE')
    for key in ['target_type_sha256', 'environment_sha256', 'dependency_lock_sha256']:
        require(binding[key] == environment.config[key], 'REUSE_ENVIRONMENT_MISMATCH')
    inventory = selected_inventory(args.binaries)
    require(inventory == request['selected_inventory'] and json_digest(inventory) ==
            request['selected_inventory_sha256'], 'REUSE_INVENTORY_MISMATCH')
    with tempfile.TemporaryDirectory(prefix='test02-consumer-') as temporary:
        audit, log = audit_outputs(environment, Path(args.binaries), Path(temporary),
                                   environment.config['target_type_sha256'])
    result = {'schema': 'test02-reuse-receipt-v1', 'binding': binding,
              'success_lock_sha256': request['success_lock_sha256'],
              'archive_sha256': request['archive_sha256'],
              'imported_inventory_sha256': json_digest(inventory), 'imported_inventory': inventory,
              'environment_sha256': environment.config['environment_sha256'],
              'dependency_lock_sha256': environment.config['dependency_lock_sha256'],
              'target_type_sha256': environment.config['target_type_sha256'],
              'consumer_container_identity': environment.container_identity,
              'original_target_source_visible': False, 'target_rebuilt': False, 'target_recompiled': False,
              'target_cache_absent': True,
              'status': 'PASS' if audit['status'] == 'PASS' else 'FAIL',
              'import_pass': audit['status'] == 'PASS', 'exit_code': audit['consumer_exit_code'],
              'audit': audit, 'tail': tail(log), 'lean_executed': True, 'simulation': False}
    result['receipt_sha256'] = json_digest(result)
    atomic_json(args.output, result)
    require(result['import_pass'], 'REUSE_IMPORT_FAILED')


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, environment, token):
        self.environment = environment
        self.token = token
        self.compile_lock = threading.Lock()
        super().__init__((os.environ.get('COMPILER_BIND', '0.0.0.0'),
                          int(os.environ.get('COMPILER_PORT', '8081'))), Handler)


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.0'
    server_version = 'Test02LeanCompiler/1'
    sys_version = ''

    def log_message(self, *_args):
        pass

    def send_json(self, status, value):
        raw = canonical(value)
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(raw)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        try:
            self.wfile.write(raw)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self):
        if self.path != '/healthz':
            self.send_json(404, {'error': 'NOT_FOUND'})
            return
        environment = self.server.environment
        self.send_json(200, {'schema': 'test02-compiler-health-v1', 'status': 'ok', 'ready': True,
                            'service': 'test02-lean-compiler', **environment.public(),
                            'worker_instance_id': environment.worker_instance_id,
                            'container_identity': environment.container_identity,
                            'simulation': False})

    def do_POST(self):
        try:
            require(self.path == '/compile', 'NOT_FOUND')
            auth = self.headers.get_all('Authorization', [])
            if len(auth) != 1 or not hmac.compare_digest(auth[0], 'Bearer ' + self.server.token):
                self.send_json(401, {'error': 'UNAUTHENTICATED'})
                return
            require(not self.headers.get_all('Transfer-Encoding'), 'INVALID_FRAMING')
            lengths = self.headers.get_all('Content-Length', [])
            require(len(lengths) == 1 and lengths[0].isdigit(), 'INVALID_LENGTH')
            size = int(lengths[0])
            require(0 < size <= 1024 * 1024, 'REQUEST_SIZE')
            self.connection.settimeout(300)
            raw = self.rfile.read(size)
            require(len(raw) == size, 'INCOMPLETE_REQUEST')
            request = json.loads(raw, object_pairs_hook=unique_object)
            with self.server.compile_lock:
                result = compile_pair(self.server.environment, request)
            # A submitted module must not turn a compiler credential into a returned diagnostic.
            require(self.server.token.encode() not in canonical(result), 'COMPILER_DIAGNOSTIC_REJECTED')
            self.send_json(200, result)
        except (ValueError, TypeError, KeyError, UnicodeError) as error:
            code = str(error)
            if not re.fullmatch(r'[A-Z0-9_]{1,80}', code):
                code = 'INVALID_REQUEST'
            self.send_json(400, {'error': code, 'simulation': False})
        except Exception:
            self.send_json(503, {'error': 'COMPILER_OBSTRUCTION', 'simulation': False})


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('serve')
    pre = commands.add_parser('preflight')
    pre.add_argument('--output', required=True)
    consumer = commands.add_parser('reuse')
    consumer.add_argument('--binaries', required=True)
    consumer.add_argument('--request', required=True)
    consumer.add_argument('--output', required=True)
    args = parser.parse_args()
    if args.command == 'preflight':
        preflight(args)
    elif args.command == 'reuse':
        reuse(args)
    else:
        environment = Environment()
        token = Path(os.environ.get('COMPILER_TOKEN_FILE', '/run/secrets/compiler_token')).read_text().strip()
        require(32 <= len(token) <= 4096, 'COMPILER_TOKEN_INVALID')
        Server(environment, token).serve_forever(poll_interval=0.2)


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        code = str(error)
        if not re.fullmatch(r'[A-Z0-9_]{1,80}', code):
            code = type(error).__name__.upper()
        frames = traceback.extract_tb(error.__traceback__)
        location = frames[-1].name if frames else 'unknown'
        if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,60}', location):
            location = 'unknown'
        stage = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] in {'preflight', 'reuse', 'serve'} else 'startup'
        marker = {'status': 'FAIL', 'stage': stage, 'error_code': code, 'operation': location}
        if isinstance(error, OSError) and isinstance(error.errno, int):
            marker['errno'] = error.errno
        print('TEST02_COMPILER_FAILURE=' + json.dumps(marker, sort_keys=True), flush=True)
        raise SystemExit('TEST02_COMPILER_BLOCKED:' + code) from None

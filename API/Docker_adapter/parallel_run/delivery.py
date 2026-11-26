#!/usr/bin/env python3
"""Run-scoped Test03 finalizer using frozen Test02 delivery semantics.

The public Leaner never calls this service. Application execution is Netcup-only.
"""
import base64
import datetime
import fcntl
import hashlib
import io
import json
import os
import re
import shutil
import socket
import stat
import subprocess
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path, PurePosixPath

HOST = 'v2202607376101477840'
REPOSITORY = 'randogelist/Testboke'
REMOTE = 'https://github.com/randogelist/Testboke.git'
SLOT = os.environ.get('TEST03_SLOT', '')
if not re.fullmatch(r'0[1-6]', SLOT):
    raise SystemExit('TEST03_DELIVERY_REFUSED: TEST03_SLOT must be 01 through 06')
RUN_ID = os.environ.get('TEST03_RUN_ID', '')
if not re.fullmatch(r'TEST03-RUN-[0-9]{8}-[0-9]{2}', RUN_ID):
    raise SystemExit('TEST03_DELIVERY_REFUSED: TEST03_RUN_ID is invalid')
RUN_ROOT = Path('/opt/spinal-test03/executions') / RUN_ID
BASE_BRANCH = 'Test_branches_' + SLOT
RESULT_PREFIX = BASE_BRANCH + '_result_'
ROOT = RUN_ROOT / 'workers' / SLOT
READY_ROOT = RUN_ROOT / 'ready'
STATE = ROOT / 'delivery'
API = 'http://127.0.0.1:' + str(19459 + int(SLOT))
STORE = 'http://127.0.0.1:19437'
MAX_PACKAGE = 20 * 1024 * 1024
MAX_JSON = 40 * 1024 * 1024
SOURCE_PATH = 'Mathlib/Combinatorics/SimpleGraph/Cayley.lean'
TARGET_PREFIX = 'Mathlib/Combinatorics/SimpleGraph/Cayley.'
HEX40 = re.compile(r'[0-9a-f]{40}\Z')
HEX64 = re.compile(r'[0-9a-f]{64}\Z')
DIGEST = re.compile(r'sha256:[0-9a-f]{64}\Z')
UUID = re.compile(r'[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\Z')


class Obstruction(Exception):
    def __init__(self, code, permanent=True):
        super().__init__(code)
        self.code, self.permanent = code, permanent


def require(condition, code='BINDING_MISMATCH', permanent=True):
    if not condition:
        raise Obstruction(code, permanent)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')


def checksum(raw):
    return hashlib.sha256(raw).hexdigest()


def digest(value):
    return 'sha256:' + checksum(canonical(value))


def decoded(raw):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result)
            result[key] = value
        return result
    return json.loads(raw.decode('utf-8'), object_pairs_hook=unique)


def secure_directory(path):
    path = Path(path)
    if not path.exists():
        path.mkdir(mode=0o700)
        descriptor = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
    info = path.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o077,
            'CONFIG_INVALID')
    return path


def atomic_bytes(path, raw, immutable=False):
    path = Path(path)
    if path.exists() or path.is_symlink():
        info = path.lstat()
        require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid(), 'ARTIFACT_INVALID')
        if immutable:
            require(path.read_bytes() == raw, 'ARTIFACT_INVALID')
            return
    descriptor, temporary = tempfile.mkstemp(prefix=path.name + '.', dir=path.parent)
    try:
        with os.fdopen(descriptor, 'wb') as stream:
            stream.write(raw)
            stream.flush()
            os.fchmod(stream.fileno(), 0o600)
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        descriptor = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def atomic_json(path, value, immutable=False):
    atomic_bytes(path, canonical(value) + b'\n', immutable)


def read_root_file(path, limit=MAX_JSON):
    path = Path(path)
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(descriptor, 'rb') as stream:
        info = os.fstat(stream.fileno())
        raw = stream.read(limit + 1)
    require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o022 and
            len(raw) <= limit, 'CONFIG_INVALID')
    return raw


def read_token(path):
    parent = Path(path).parent.lstat()
    require(stat.S_ISDIR(parent.st_mode) and parent.st_uid == 0 and not parent.st_mode & 0o077,
            'CONFIG_INVALID')
    raw = read_root_file(path, 4096)
    require(re.fullmatch(rb'[0-9a-f]{64}\n?', raw), 'CONFIG_INVALID')
    return raw.strip().decode('ascii')


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class Client:
    def __init__(self):
        self.publisher_token = read_token(ROOT / 'secrets/publisher_token')
        self.store_read = read_token('/opt/spinal-dummy-lab/secrets/store_read_token')
        self.store_write = read_token('/opt/spinal-dummy-lab/secrets/store_write_token')
        require(len({self.publisher_token, self.store_read, self.store_write}) == 3, 'CONFIG_INVALID')
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())

    def http(self, origin, method, path, token, body=None, limit=MAX_JSON, raw_body=False):
        headers = {'Authorization': 'Bearer ' + token}
        if body is not None:
            headers['Content-Type'] = 'application/octet-stream' if raw_body else 'application/json'
        payload = body if raw_body else (canonical(body) if body is not None else None)
        request = urllib.request.Request(origin + path, data=payload, headers=headers, method=method)
        retry = 'STORE_RETRY' if origin == STORE else 'PUBLISHER_RETRY'
        try:
            with self.opener.open(request, timeout=30) as response:
                require(response.status in {200, 201}, retry, False)
                raw = response.read(limit + 1)
                require(len(raw) <= limit, 'ARTIFACT_INVALID')
                return raw
        except urllib.error.HTTPError as error:
            code = error.code
            error.close()
            if code in {400, 409, 413, 415}:
                raise Obstruction('ARTIFACT_INVALID') from None
            raise Obstruction(retry, False) from None
        except (OSError, urllib.error.URLError):
            raise Obstruction(retry, False) from None

    def next_reservation(self):
        value = decoded(self.http(API, 'GET', '/internal/reservations/next', self.publisher_token))
        require(isinstance(value, dict) and set(value) == {'job'})
        return value['job']

    def reservation_result(self, job, state, error_code=None):
        body = {'registration_id': job['registration_id'], 'state': state,
                'base_commit': job['base_commit'], 'branch': job['branch'],
                'remote_base_present': state == 'RESERVED', 'branch_absent': state == 'RESERVED',
                'error_code': error_code}
        value = decoded(self.http(API, 'POST', '/internal/reservations/result', self.publisher_token, body))
        require(isinstance(value, dict) and value.get('registration_id') == job['registration_id'],
                'PUBLISHER_RETRY', False)

    def readiness(self, slot=SLOT):
        require(re.fullmatch(r'0[1-6]', slot), 'CONFIG_INVALID')
        token = self.publisher_token if slot == SLOT else read_token(RUN_ROOT/'workers'/slot/'secrets/publisher_token')
        origin = 'http://127.0.0.1:' + str(19459 + int(slot))
        value = decoded(self.http(origin, 'GET', '/internal/finalizations/ready', token, limit=4096))
        require(isinstance(value, dict) and set(value) == {'ready'})
        return value['ready']

    def next_job(self):
        value = decoded(self.http(API, 'GET', '/internal/finalizations/next', self.publisher_token))
        require(isinstance(value, dict) and set(value) == {'job'})
        return value['job']

    def result(self, envelope, stage, receipt=None, error_code=None):
        body = {'operation_id': envelope['operation_id'], 'payload_sha256': envelope['payload_sha256'],
                'stage': stage, 'receipt': receipt, 'error_code': error_code}
        value = decoded(self.http(API, 'POST', '/internal/finalizations/result', self.publisher_token, body))
        require(isinstance(value, dict) and value.get('operation_id') == envelope['operation_id'],
                'PUBLISHER_RETRY', False)

    def read_package(self, artifact):
        raw = self.http(STORE, 'GET', '/v1/objects/' + artifact['object_sha256'], self.store_read, limit=MAX_PACKAGE)
        require(len(raw) == artifact['size_bytes'] and checksum(raw) == artifact['object_sha256'], 'ARTIFACT_INVALID')
        return raw

    def store_package(self, job, raw, inner_manifest):
        object_sha = checksum(raw)
        manifest = {'schema': 'binary-artifact-manifest-v1', 'classification': 'UNVERIFIED',
                    'object_sha256': object_sha, 'size_bytes': len(raw), 'media_type': 'application/x-tar',
                    'metadata': {'kind': 'TEST03_COMPILED_LEAN_PACKAGE', 'target_id': 'CASE016',
                        'run_id': job['run_id'], 'slot': SLOT, 'base_branch': job['base_branch'],
                        'registration_id': job['registration_id'], 'attempt_id': job['attempt_id'],
                        'source_sha256': job['source_sha256'],
                        'success_lock_sha256': job['success_lock']['success_lock_sha256'],
                        'environment_sha256': job['common_binding']['environment_sha256'],
                        'dependency_lock_sha256': job['common_binding']['dependency_lock_sha256'],
                        'selected_output_inventory_sha256': job['selected_output_inventory_sha256'],
                        'package_manifest_sha256': 'sha256:' + checksum(canonical(inner_manifest) + b'\n')}}
        artifact_id = checksum(canonical(manifest))
        self.http(STORE, 'PUT', '/v1/objects/' + object_sha, self.store_write, raw, raw_body=True)
        value = decoded(self.http(STORE, 'POST', '/v1/artifacts', self.store_write, manifest))
        require(value.get('artifact_id') == artifact_id and value.get('manifest') == manifest,
                'ARTIFACT_INVALID')
        readback = decoded(self.http(STORE, 'GET', '/v1/artifacts/' + artifact_id, self.store_read))
        require(readback.get('artifact_id') == artifact_id and readback.get('manifest') == manifest and
                readback.get('certified') is False and readback.get('eligible_for_supply') is False,
                'ARTIFACT_INVALID')
        stored = self.http(STORE, 'GET', '/v1/objects/' + object_sha, self.store_read, limit=MAX_PACKAGE)
        require(stored == raw and checksum(stored) == object_sha, 'ARTIFACT_INVALID')
        validate_package(stored, job)
        return {'artifact_id': artifact_id, 'object_sha256': object_sha, 'size_bytes': len(raw),
                'success_lock_sha256': job['success_lock']['success_lock_sha256'],
                'source_sha256': job['source_sha256'],
                'selected_output_inventory_sha256': job['selected_output_inventory_sha256'],
                'manifest': manifest, 'readback_verified': True, 'classification': 'UNVERIFIED',
                'certified': False, 'eligible_for_supply': False}


def valid_path(path):
    require(isinstance(path, str) and path and '\\' not in path and '\x00' not in path)
    pieces = PurePosixPath(path)
    require(not pieces.is_absolute() and path == str(pieces) and all(x not in {'', '.', '..'} for x in pieces.parts))
    return path


def selected_members(job):
    inventory = job['selected_output_inventory']
    files = job['selected_files']
    require(isinstance(inventory, list) and isinstance(files, list) and 0 < len(files) <= 32)
    require(digest(inventory) == job['selected_output_inventory_sha256'])
    result, observed = {}, []
    for item in files:
        require(isinstance(item, dict) and set(item) == {'path', 'size_bytes', 'sha256', 'bytes_base64'})
        path = valid_path(item['path'])
        require(re.fullmatch(re.escape(TARGET_PREFIX)+r'[A-Za-z0-9_.-]+', path) and
                not path.endswith('.lean') and path not in result)
        require(type(item['size_bytes']) is int and 0 < item['size_bytes'] <= MAX_PACKAGE)
        raw = base64.b64decode(item['bytes_base64'], validate=True)
        require(len(raw) == item['size_bytes'] and 'sha256:' + checksum(raw) == item['sha256'], 'ARTIFACT_INVALID')
        result[path] = raw
        observed.append({name: item[name] for name in ['path', 'size_bytes', 'sha256']})
    require(inventory == sorted(observed, key=lambda x: x['path']) and
            'Mathlib/Combinatorics/SimpleGraph/Cayley.olean' in result, 'ARTIFACT_INVALID')
    require(sum(map(len, result.values())) < MAX_PACKAGE, 'PACKAGE_TOO_LARGE')
    return result


def validate_job(envelope):
    require(isinstance(envelope, dict) and {'operation_id', 'payload_sha256', 'payload'} <= set(envelope))
    require(UUID.fullmatch(envelope['operation_id']))
    job = envelope['payload']
    require(isinstance(job, dict) and job.get('schema') == 'test02-finalization-job-v1')
    require(envelope['payload_sha256'] == digest(job))
    require(job['repository'] == REPOSITORY and job['base_branch'] == BASE_BRANCH and job.get('run_id') == RUN_ID)
    for name in ['base_commit', 'provider_commit']:
        require(HEX40.fullmatch(job[name]))
    for name in ['registration_id', 'attempt_id']:
        require(UUID.fullmatch(job[name]))
    require(job['attempt_id'] == envelope['operation_id'] and
            job['branch'] == RESULT_PREFIX + job['registration_id'])
    source = job['source_utf8'].encode('utf-8')
    require(0 < len(source) <= 1024 * 1024 and 'sha256:' + checksum(source) == job['source_sha256'])
    binding = job['common_binding']
    require(isinstance(binding, dict) and all(binding.get(k) == job[k] for k in
            ['registration_id', 'attempt_id', 'workspace_epoch', 'source_revision', 'source_sha256']))
    require(binding.get('worker_instance_id') == 'test03-worker-' + SLOT)
    require(type(job['workspace_epoch']) is int and job['workspace_epoch'] > 0 and
            type(job['source_revision']) is int and job['source_revision'] > 0)
    for name in ['environment_sha256', 'dependency_lock_sha256', 'target_type_sha256']:
        require(isinstance(binding.get(name), str) and DIGEST.fullmatch(binding[name]))
    leaner = job['leaner']
    require(isinstance(leaner, dict) and set(leaner) == {'identity', 'registration_binding_sha256', 'prompt_id', 'worker_id'})
    identity = leaner['identity']
    require(isinstance(identity, dict) and identity.get('schema') == 'test02-leaner-registration-v1' and
            identity.get('target_id') == 'CASE016' and
            leaner['registration_binding_sha256'] == digest(identity))
    require(isinstance(leaner['prompt_id'], str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:-]{0,127}', leaner['prompt_id']))
    require(identity.get('prompt_id') == leaner['prompt_id'] and identity.get('worker_id') == leaner['worker_id'] == binding['worker_instance_id'])
    require(all(identity.get(k) == job[k] for k in ['registration_id', 'repository', 'base_branch', 'base_commit', 'branch', 'provider_commit', 'run_id']))
    require(identity.get('execution_enabled') is True)
    require(all(identity.get(k) == binding[k] for k in ['lease_id', 'lease_generation', 'workspace_epoch', 'environment_sha256', 'dependency_lock_sha256', 'target_type_sha256']))
    require(isinstance(identity.get('autonomy'), dict))
    lock = job['success_lock']
    require(lock.get('state') == 'SNAPPED' and lock.get('common_binding') == binding and
            lock.get('success_lock_sha256') == digest({k: v for k, v in lock.items() if k != 'success_lock_sha256'}))
    require(all(lock.get(k) == job[k] for k in ['registration_id', 'attempt_id', 'workspace_epoch', 'source_revision', 'source_sha256']))
    require(lock['selected_output_inventory_sha256'] == job['selected_output_inventory_sha256'])
    checks = job['compiler_results']
    require(isinstance(checks, dict) and set(checks) == {'compiler_1', 'compiler_2'})
    for name, receipt in checks.items():
        require(isinstance(receipt, dict) and receipt.get('compiler_id') == name and
                receipt.get('outcome') == 'PASS' and type(receipt.get('exit_code')) is int and receipt['exit_code'] == 0)
        require(receipt.get('binding') == binding and receipt.get('lean_executed') is True and
                receipt.get('simulation') is False)
        require(receipt.get('receipt_sha256') == digest({k: v for k, v in receipt.items() if k != 'receipt_sha256'}))
        require(lock[name + '_receipt_sha256'] == receipt['receipt_sha256'])
        audit = receipt.get('audit', {})
        require(audit.get('status') == 'PASS' and audit.get('target_is_theorem') is True and
                audit.get('target_name') == 'SimpleGraph.mulCayley_compl_singleton_one' and
                isinstance(audit.get('axioms'), list) and
                all(x in {'propext', 'Classical.choice', 'Quot.sound'} for x in audit['axioms']) and
                audit.get('target_type_sha256') == binding['target_type_sha256'] and
                audit.get('consumer_exit_code') == 0 and audit.get('origins_verified') is True)
    require(isinstance(checks['compiler_1'].get('job_id'), str) and
            isinstance(checks['compiler_2'].get('job_id'), str) and
            checks['compiler_1']['job_id'] != checks['compiler_2']['job_id'])
    selected_members(job)
    require(checks['compiler_1'].get('output_inventory') == job['selected_output_inventory'] and
            checks['compiler_1'].get('output_inventory_sha256') == job['selected_output_inventory_sha256'])
    require(isinstance(job['dependency_lock'], dict) and isinstance(job['environment'], dict))
    require(digest(job['dependency_lock']) == binding['dependency_lock_sha256'])
    require(digest({k: v for k, v in job['environment'].items() if k != 'environment_sha256'}) == binding['environment_sha256'])
    require(job['environment'].get('allowed_axioms') == ['propext', 'Classical.choice', 'Quot.sound'])
    require(isinstance(job['license_utf8'], str) and isinstance(job['provenance'], dict))
    stamp = datetime.datetime.fromisoformat(lock['snapped_at'].replace('Z', '+00:00'))
    require(stamp.tzinfo is not None and 0 <= stamp.timestamp() <= 4102444800)
    return job, int(stamp.timestamp())


def package_contents(job):
    contents = {'binaries/' + path: raw for path, raw in selected_members(job).items()}
    contents['source/' + SOURCE_PATH] = job['source_utf8'].encode('utf-8')
    contents['dependency-lock.json'] = canonical(job['dependency_lock']) + b'\n'
    contents['environment.json'] = canonical(job['environment']) + b'\n'
    contents['LICENSE.mathlib'] = job['license_utf8'].encode('utf-8')
    contents['provenance.json'] = canonical(job['provenance']) + b'\n'
    contents['build-evidence.json'] = canonical({'schema': 'test02-build-evidence-v1',
        'run_id': job['run_id'], 'base_branch': job['base_branch'],
        'common_binding': job['common_binding'], 'success_lock': job['success_lock'],
        'compiler_results': job['compiler_results'], 'provider_commit': job['provider_commit'],
        'selected_output_inventory': job['selected_output_inventory'],
        'selected_output_inventory_sha256': job['selected_output_inventory_sha256']}) + b'\n'
    manifest = {'schema': 'test02-package-manifest-v1', 'classification': 'UNVERIFIED',
        'run_id': job['run_id'], 'base_branch': job['base_branch'],
        'certified': False, 'eligible_for_supply': False, 'lean_executed': True, 'simulation': False,
        'success_lock_sha256': job['success_lock']['success_lock_sha256'],
        'common_binding': job['common_binding'],
        'selected_output_inventory_sha256': job['selected_output_inventory_sha256'],
        'compiler_receipt_sha256': {k: v['receipt_sha256'] for k, v in job['compiler_results'].items()},
        'members': [{'path': name, 'size_bytes': len(raw), 'sha256': 'sha256:' + checksum(raw)}
                    for name, raw in sorted(contents.items())]}
    contents['package-manifest.json'] = canonical(manifest) + b'\n'
    return contents, manifest


def archive_bytes(contents):
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode='w', format=tarfile.USTAR_FORMAT) as archive:
        for name, raw in sorted(contents.items()):
            item = tarfile.TarInfo(name)
            item.size, item.mode, item.mtime, item.uid, item.gid = len(raw), 0o644, 0, 0, 0
            item.uname = item.gname = ''
            archive.addfile(item, io.BytesIO(raw))
    return output.getvalue()


def make_package(job):
    contents, manifest = package_contents(job)
    raw = archive_bytes(contents)
    require(len(raw) <= MAX_PACKAGE, 'PACKAGE_TOO_LARGE')
    validate_package(raw, job)
    return raw, manifest


def validate_package(raw, job):
    require(isinstance(raw, bytes) and 0 < len(raw) <= MAX_PACKAGE, 'PACKAGE_TOO_LARGE')
    expected, manifest = package_contents(job)
    seen = {}
    try:
        with tarfile.open(fileobj=io.BytesIO(raw), mode='r:') as archive:
            for item in archive:
                path = valid_path(item.name)
                require(item.isfile() and path not in seen and path in expected and
                        item.size == len(expected[path]), 'ARTIFACT_INVALID')
                stream = archive.extractfile(item)
                require(stream is not None, 'ARTIFACT_INVALID')
                content = stream.read(MAX_PACKAGE + 1)
                require(content == expected[path], 'ARTIFACT_INVALID')
                seen[path] = content
    except (tarfile.TarError, OSError, EOFError):
        raise Obstruction('ARTIFACT_INVALID') from None
    require(set(seen) == set(expected) and raw == archive_bytes(expected), 'ARTIFACT_INVALID')
    return manifest


def read_config():
    config = decoded(read_root_file(ROOT / 'delivery-config.json', 16384))
    require(isinstance(config, dict) and set(config) == {'schema', 'run_id', 'provider_commit', 'image', 'toolchain_dir', 'environment_dir', 'shared_environment_dir', 'slot', 'base_branch'}, 'CONFIG_INVALID')
    require(config['schema'] == 'test03-execution-delivery-config-v1' and config['run_id'] == RUN_ID and HEX40.fullmatch(config['provider_commit']) and
            re.fullmatch(r'sha256:[0-9a-f]{64}', config['image']) and config['slot'] == SLOT and config['base_branch'] == BASE_BRANCH, 'CONFIG_INVALID')
    for name in ['toolchain_dir', 'environment_dir', 'shared_environment_dir']:
        path = Path(config[name])
        require(path.is_absolute() and path.resolve() == path and path.is_dir(), 'CONFIG_INVALID')
        require(',' not in str(path) and '\n' not in str(path), 'CONFIG_INVALID')
    require(Path(config['environment_dir']) == ROOT/'environment', 'CONFIG_INVALID')
    for name in ['deps', 'native']:
        path = Path(config['shared_environment_dir'])/name
        require(path.is_dir() and path.resolve() == path, 'CONFIG_INVALID')
    environment = decoded(read_root_file(Path(config['environment_dir'])/'environment.json', 1024*1024))
    require(isinstance(environment, dict) and environment.get('ready') is True and
            environment.get('image_digest') == config['image'] and
            environment.get('worker_instance_id') == 'test03-worker-'+SLOT and
            environment.get('environment_sha256') == digest({k:v for k,v in environment.items() if k != 'environment_sha256'}),
            'CONFIG_INVALID')
    try:
        inspected = subprocess.run(['docker', '--host', 'unix:///var/run/docker.sock', 'image', 'inspect', config['image']],
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=15, check=False)
    except (OSError, subprocess.TimeoutExpired):
        raise Obstruction('CONFIG_INVALID') from None
    require(inspected.returncode == 0 and len(inspected.stdout) <= 1024*1024, 'CONFIG_INVALID')
    images = decoded(inspected.stdout)
    require(isinstance(images, list) and len(images) == 1 and images[0].get('Id') == config['image'] and
            images[0].get('Config', {}).get('Labels', {}).get('io.spinal.source_revision') == config['provider_commit'],
            'CONFIG_INVALID')
    return config


def validate_reuse(receipt, job, artifact):
    require(isinstance(receipt, dict) and receipt.get('import_pass') is True and
            receipt.get('lean_executed') is True and receipt.get('simulation') is False and
            receipt.get('binding') == job['common_binding'], 'REUSE_FAILED')
    required = {'success_lock_sha256': job['success_lock']['success_lock_sha256'],
                'archive_sha256': 'sha256:' + artifact['object_sha256'],
                'imported_inventory_sha256': job['selected_output_inventory_sha256'],
                **{name: job['common_binding'][name] for name in
                   ['environment_sha256', 'dependency_lock_sha256', 'target_type_sha256']}}
    require(all(receipt.get(name) == expected for name, expected in required.items()), 'REUSE_FAILED')
    require(receipt.get('imported_inventory') == job['selected_output_inventory'], 'REUSE_FAILED')
    require(receipt.get('receipt_sha256') == digest({k: v for k, v in receipt.items() if k != 'receipt_sha256'}), 'REUSE_FAILED')
    audit = receipt.get('audit', {})
    require(receipt.get('target_rebuilt') is False and receipt.get('original_target_source_visible') is False, 'REUSE_FAILED')
    require(receipt.get('exit_code') == 0 and audit.get('status') == 'PASS' and
            audit.get('target_name') == 'SimpleGraph.mulCayley_compl_singleton_one' and
            isinstance(audit.get('axioms'), list) and
            all(x in {'propext', 'Classical.choice', 'Quot.sound'} for x in audit['axioms']) and
            audit.get('target_is_theorem') is True and audit.get('origins_verified') is True and
            audit.get('target_type_sha256') == job['common_binding']['target_type_sha256'], 'REUSE_FAILED')
    return receipt


def _run_reuse_in_slice(job, artifact, raw, directory, config=None):
    config = read_config() if config is None else config
    require(config['provider_commit'] == job['provider_commit'] and config['run_id'] == job['run_id'] == RUN_ID, 'CONFIG_INVALID')
    validate_package(raw, job)
    audit_lock = RUN_ROOT/'audit.lock'
    audit_info = audit_lock.lstat()
    require(stat.S_ISREG(audit_info.st_mode) and audit_info.st_uid == 0 and
            not audit_info.st_mode & 0o022 and audit_info.st_mode & 0o004, 'CONFIG_INVALID')
    with tempfile.TemporaryDirectory(prefix='reuse-', dir=directory) as temporary:
        root = Path(temporary)
        root.chmod(0o755)
        input_dir, output_dir = root/'input', root/'output'
        input_dir.mkdir(mode=0o755)
        input_dir.chmod(0o755)
        output_dir.mkdir(mode=0o777)
        output_dir.chmod(0o777)
        with tarfile.open(fileobj=io.BytesIO(raw), mode='r:') as archive:
            stored_members = {path: archive.extractfile('binaries/'+path).read() for path in selected_members(job)}
        for path, content in stored_members.items():
            destination = input_dir/'binaries'/path
            destination.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
            destination.write_bytes(content)
            destination.chmod(0o444)
        for path in input_dir.rglob('*'):
            if path.is_dir():
                path.chmod(0o755)
        request = {'schema': 'test02-reuse-request-v1', 'binding': job['common_binding'],
                   'success_lock_sha256': job['success_lock']['success_lock_sha256'],
                   'archive_sha256': 'sha256:' + artifact['object_sha256'],
                   'selected_inventory_sha256': job['selected_output_inventory_sha256'],
                   'selected_inventory': job['selected_output_inventory']}
        request_path = input_dir/'reuse.json'
        request_path.write_bytes(canonical(request) + b'\n')
        request_path.chmod(0o444)
        command = ['docker', '--host', 'unix:///var/run/docker.sock', 'run', '--rm', '--network', 'none',
                   '--cgroup-parent', 'spinal-test03.slice',
                   '--read-only', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges',
                   '--env', 'TEST02_EXECUTION_HOST='+HOST,
                   '--env', 'TEST03_AUDIT_LOCK=/coordination/audit.lock',
                   '--user', '10001:10001', '--pids-limit', '256', '--memory', '4g', '--cpus', '2',
                   '--tmpfs', '/tmp:rw,nosuid,nodev,size=1073741824,mode=1777',
                   '--mount', 'type=bind,src='+str(audit_lock)+',dst=/coordination/audit.lock,readonly',
                   '--mount', 'type=bind,src='+config['toolchain_dir']+',dst=/toolchain,readonly',
                   '--mount', 'type=bind,src='+config['environment_dir']+',dst=/environment,readonly',
                   '--mount', 'type=bind,src='+config['shared_environment_dir']+'/deps,dst=/environment/deps,readonly',
                   '--mount', 'type=bind,src='+config['shared_environment_dir']+'/native,dst=/environment/native,readonly',
                   '--mount', 'type=bind,src='+str(input_dir)+',dst=/input,readonly',
                   '--mount', 'type=bind,src='+str(output_dir)+',dst=/output',
                   '--entrypoint', 'python3', config['image'], '/app/compiler.py', 'reuse', '--binaries', '/input/binaries',
                   '--request', '/input/reuse.json', '--output', '/output/reuse.json']
        try:
            result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    timeout=150, check=False)
        except (OSError, subprocess.TimeoutExpired):
            raise Obstruction('REUSE_FAILED') from None
        require(result.returncode == 0, 'REUSE_FAILED')
        current_audit = audit_lock.lstat()
        require((current_audit.st_dev, current_audit.st_ino) == (audit_info.st_dev, audit_info.st_ino), 'CONFIG_INVALID')
        output = output_dir/'reuse.json'
        descriptor = os.open(output, os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(descriptor, 'rb') as stream:
            info = os.fstat(stream.fileno())
            data = stream.read(2 * 1024 * 1024 + 1)
        require(stat.S_ISREG(info.st_mode) and len(data) <= 2 * 1024 * 1024, 'REUSE_FAILED')
        receipt = validate_reuse(decoded(data), job, artifact)
        for path, content in stored_members.items():
            require((input_dir/'binaries'/path).read_bytes() == content, 'REUSE_FAILED')
        return receipt



def run_reuse(job, artifact, raw, directory, config=None):
    # Fresh consumers across Test03 runs share one budget. The execution daemon
    # additionally serializes the whole finalization after all six compiler locks.
    descriptor = os.open('/opt/spinal-test03/reuse.lock', os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW, 0o600)
    try:
        info = os.fstat(descriptor)
        require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o077, 'CONFIG_INVALID')
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        return _run_reuse_in_slice(job, artifact, raw, directory, config)
    finally:
        os.close(descriptor)


def git(directory, arguments, data=None, env=None, timeout=60):
    environment = os.environ.copy()
    environment.update(GIT_TERMINAL_PROMPT='0', GIT_OPTIONAL_LOCKS='0')
    if env:
        environment.update(env)
    try:
        result = subprocess.run(['/usr/bin/git', '-C', str(directory), '-c', 'core.hooksPath=/dev/null',
                                 '-c', 'commit.gpgsign=false', *arguments], input=data,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=environment,
                                timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired):
        raise Obstruction('PUBLISHER_RETRY', False) from None
    require(result.returncode == 0, 'PUBLISHER_RETRY', False)
    require(len(result.stdout) <= MAX_JSON, 'BINDING_MISMATCH')
    return result.stdout


def remote_ref(directory, branch):
    raw = git(directory, ['ls-remote', '--heads', 'origin', 'refs/heads/' + branch])
    if not raw.strip():
        return None
    pieces = raw.decode('ascii').strip().split('\t')
    require(len(pieces) == 2 and HEX40.fullmatch(pieces[0]) and pieces[1] == 'refs/heads/' + branch)
    return pieces[0]


def reserve(job, state_dir=STATE, remote=REMOTE):
    require(isinstance(job, dict) and job.get('repository') == REPOSITORY and
            UUID.fullmatch(job.get('registration_id', '')) and HEX40.fullmatch(job.get('base_commit', '')) and
            HEX40.fullmatch(job.get('provider_commit', '')) and
            job.get('base_branch') == BASE_BRANCH and job.get('run_id') == RUN_ID and
            job.get('branch') == RESULT_PREFIX + job['registration_id'])
    with tempfile.TemporaryDirectory(prefix='reserve-', dir=state_dir) as temporary:
        repository = Path(temporary)
        git(repository, ['init', '--bare', '-q'])
        git(repository, ['remote', 'add', 'origin', remote])
        try:
            git(repository, ['fetch', '--no-tags', '--depth=1', 'origin', job['base_commit']])
        except Obstruction:
            raise Obstruction('BASE_UNAVAILABLE', False) from None
        require(git(repository, ['rev-parse', 'FETCH_HEAD']).decode().strip() == job['base_commit'])
        require(remote_ref(repository, BASE_BRANCH) == job['base_commit'], 'BINDING_MISMATCH')
        require(remote_ref(repository, job['branch']) is None, 'BRANCH_COLLISION')
        require(remote_ref(repository, BASE_BRANCH) == job['base_commit'], 'BINDING_MISMATCH')
    return True


def publication_files(job, artifact, reuse, raw, payload_sha256):
    validate_package(raw, job)
    validate_reuse(reuse, job, artifact)
    require(checksum(raw) == artifact['object_sha256'] and len(raw) == artifact['size_bytes'], 'ARTIFACT_INVALID')
    root = 'test-results/' + job['registration_id'] + '/'
    manifest = {'schema': 'test02-github-manifest-v1', 'classification': 'UNVERIFIED',
                'certified': False, 'eligible_for_supply': False, 'simulation': False, 'lean_executed': True,
                'payload_sha256': payload_sha256, 'common_binding': job['common_binding'],
                'success_lock': job['success_lock'], 'compiler_results': job['compiler_results'],
                'artifact': artifact, 'reuse_receipt': reuse, 'repository': REPOSITORY,
                'base_commit': job['base_commit'], 'base_branch': job['base_branch'], 'run_id': job['run_id'],
                'branch': job['branch'], 'provider_commit': job['provider_commit'],
                'leaner': job['leaner'], 'source_file': root+'Target.lean',
                'source_sha256': job['source_sha256'], 'binary_file': root+'binary.tar',
                'binary_sha256': 'sha256:'+artifact['object_sha256'],
                'selected_output_inventory': job['selected_output_inventory'],
                'selected_output_inventory_sha256': job['selected_output_inventory_sha256']}
    return {root+'Target.lean': job['source_utf8'].encode('utf-8'), root+'binary.tar': raw,
            root+'manifest.json': canonical(manifest)+b'\n'}


def publish(job, artifact, reuse, raw, payload_sha256, *, state_dir=STATE, remote=REMOTE, after_push=None):
    files = publication_files(job, artifact, reuse, raw, payload_sha256)
    stamp = int(datetime.datetime.fromisoformat(job['success_lock']['snapped_at'].replace('Z', '+00:00')).timestamp())
    with tempfile.TemporaryDirectory(prefix='publish-', dir=state_dir) as temporary:
        repository = Path(temporary)
        git(repository, ['init', '--bare', '-q'])
        git(repository, ['remote', 'add', 'origin', remote])
        git(repository, ['fetch', '--no-tags', '--depth=1', 'origin', job['base_commit']])
        require(git(repository, ['rev-parse', 'FETCH_HEAD']).decode().strip() == job['base_commit'])
        require(not git(repository, ['ls-tree', job['base_commit'], '--', 'test-results/'+job['registration_id']]).strip())
        git(repository, ['read-tree', job['base_commit']])
        blobs = {}
        for path, content in sorted(files.items()):
            blob = git(repository, ['hash-object', '-w', '--stdin'], content).decode().strip()
            require(HEX40.fullmatch(blob))
            blobs[path] = blob
            git(repository, ['update-index', '--add', '--cacheinfo', '100644,'+blob+','+path])
        tree = git(repository, ['write-tree']).decode().strip()
        dates = {'GIT_AUTHOR_NAME': 'Spinal Test03 Publisher', 'GIT_AUTHOR_EMAIL': 'testboke@localhost',
                 'GIT_COMMITTER_NAME': 'Spinal Test03 Publisher', 'GIT_COMMITTER_EMAIL': 'testboke@localhost',
                 'GIT_AUTHOR_DATE': '@'+str(stamp)+' +0000', 'GIT_COMMITTER_DATE': '@'+str(stamp)+' +0000'}
        message = ('Test03 slot '+SLOT+' compiled Lean package '+job['registration_id']+'\n\n'
                   'Automatic lock, stored-binary, fresh-import and GitHub readback test.\n'
                   'UNVERIFIED integration artifact; no certified supply admission.\n').encode()
        commit = git(repository, ['commit-tree', tree, '-p', job['base_commit']], message, dates).decode().strip()
        require(HEX40.fullmatch(commit) and HEX40.fullmatch(tree))
        before = remote_ref(repository, job['branch'])
        require(before in {None, commit}, 'BRANCH_COLLISION')
        if before is None:
            try:
                git(repository, ['push', '--porcelain', '--force-with-lease=refs/heads/'+job['branch']+':',
                                 'origin', commit+':refs/heads/'+job['branch']])
            except Obstruction:
                observed = remote_ref(repository, job['branch'])
                require(observed in {None, commit}, 'BRANCH_COLLISION')
                require(observed == commit, 'PUBLISHER_RETRY', False)
        if after_push:
            after_push(commit)
        require(remote_ref(repository, job['branch']) == commit, 'BRANCH_COLLISION')
        # Use a separate empty repository: readback must fetch remote bytes, not trust local objects.
        with tempfile.TemporaryDirectory(prefix='readback-', dir=state_dir) as readback_temporary:
            readback = Path(readback_temporary)
            git(readback, ['init', '--bare', '-q'])
            git(readback, ['remote', 'add', 'origin', remote])
            git(readback, ['fetch', '--no-tags', '--depth=2', 'origin', 'refs/heads/'+job['branch']])
            require(git(readback, ['rev-parse', 'FETCH_HEAD']).decode().strip() == commit)
            header = git(readback, ['cat-file', '-p', commit]).split(b'\n\n', 1)[0].splitlines()
            require([x.decode() for x in header if x.startswith(b'parent ')] == ['parent '+job['base_commit']])
            require([x.decode() for x in header if x.startswith(b'tree ')] == ['tree '+tree])
            changes = git(readback, ['diff-tree', '--no-commit-id', '--name-only', '-r', job['base_commit'], commit]).decode().splitlines()
            require(set(changes) == set(files) and len(changes) == 3)
            for path, expected in files.items():
                require(git(readback, ['show', commit+':'+path]) == expected, 'ARTIFACT_INVALID')
            remote_binary = git(readback, ['show', commit+':test-results/'+job['registration_id']+'/binary.tar'])
            require(remote_binary == raw and checksum(remote_binary) == artifact['object_sha256'], 'ARTIFACT_INVALID')
            validate_package(remote_binary, job)
            require(remote_ref(readback, job['branch']) == commit, 'BRANCH_COLLISION')
        manifest_path = 'test-results/'+job['registration_id']+'/manifest.json'
        return {'repository': REPOSITORY, 'branch': job['branch'], 'base_commit': job['base_commit'],
                'base_branch': job['base_branch'], 'run_id': job['run_id'],
                'commit_sha': commit, 'tree_sha': tree, 'manifest_blob_sha': blobs[manifest_path],
                'artifact_id': artifact['artifact_id'], 'object_sha256': artifact['object_sha256'],
                'success_lock_sha256': job['success_lock']['success_lock_sha256'],
                'source_sha256': job['source_sha256'], 'binary_readback_verified': True,
                'readback_verified': True, 'binary_size_bytes': len(raw)}


def process_job(envelope, client, *, state_dir=STATE, reuser=run_reuse, publisher=publish):
    job, _ = validate_job(envelope)
    directory = secure_directory(Path(state_dir)/job['attempt_id'])
    atomic_json(directory/'job.json', job, immutable=True)
    raw, inner_manifest = make_package(job)
    atomic_bytes(directory/'binary.tar', raw, immutable=True)
    raw = (directory/'binary.tar').read_bytes()
    validate_package(raw, job)
    artifact = client.store_package(job, raw, inner_manifest)
    atomic_json(directory/'artifact.json', artifact, immutable=True)
    stored_raw = client.read_package(artifact)
    require(stored_raw == raw, 'ARTIFACT_INVALID')
    validate_package(stored_raw, job)
    raw = stored_raw
    client.result(envelope, 'STORED', artifact)
    reuse_path = directory/'reuse.json'
    if reuse_path.exists():
        reuse = validate_reuse(decoded(reuse_path.read_bytes()), job, artifact)
    else:
        reuse = reuser(job, artifact, raw, directory)
        validate_reuse(reuse, job, artifact)
        atomic_json(reuse_path, reuse, immutable=True)
    reuse_stage = {k: v for k, v in reuse.items() if k != 'receipt_sha256'}
    reuse_stage.update(artifact_id=artifact['artifact_id'], object_sha256=artifact['object_sha256'], compiler_receipt=reuse)
    reuse_stage['reuse_receipt_sha256'] = digest(reuse_stage)
    client.result(envelope, 'REUSE_PASS', reuse_stage)
    receipt = publisher(job, artifact, reuse, raw, envelope['payload_sha256'], state_dir=state_dir)
    atomic_json(directory/'publication.json', receipt, immutable=True)
    client.result(envelope, 'PUBLISHED', receipt)
    return receipt


def validate_ready(value, slot, provider):
    require(isinstance(value, dict) and set(value) == {
        'run_id', 'slot', 'registration_id', 'operation_id', 'payload_sha256',
        'provider_commit', 'compiler_inflight'})
    require(value['run_id'] == RUN_ID and value['slot'] == slot and
            value['provider_commit'] == provider and value['compiler_inflight'] is False)
    require(UUID.fullmatch(value['registration_id']) and UUID.fullmatch(value['operation_id']) and
            DIGEST.fullmatch(value['payload_sha256']))
    return value


def record_readiness(client, config):
    ready = client.readiness()
    if ready is not None:
        validate_ready(ready, SLOT, config['provider_commit'])
        atomic_json(READY_ROOT/(SLOT+'.json'), ready, immutable=True)
    return ready


def ready_barrier(config, client=None):
    """Only immutable, current-run compiler locks admit the six-slot finalizer."""
    values = {}
    for number in range(1, 7):
        slot = f'{number:02d}'
        try:
            value = decoded(read_root_file(READY_ROOT/(slot+'.json'), 4096))
        except FileNotFoundError:
            return None
        values[slot] = validate_ready(value, slot, config['provider_commit'])
    require(len({v['registration_id'] for v in values.values()}) == 6 and
            len({v['operation_id'] for v in values.values()}) == 6)
    if client is not None:
        for slot, expected in values.items():
            actual = client.readiness(slot)
            if actual is None:
                return None
            require(validate_ready(actual, slot, config['provider_commit']) == expected)
    return values


def finalizer_lock():
    descriptor = os.open(RUN_ROOT/'finalization.lock', os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW, 0o600)
    try:
        info = os.fstat(descriptor)
        require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o077, 'CONFIG_INVALID')
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            os.close(descriptor)
            return None
        return descriptor
    except Exception:
        os.close(descriptor)
        raise


def main():
    require(socket.gethostname().split('.')[0] == HOST and os.getuid() == 0, 'CONFIG_INVALID')
    config = read_config()
    secure_directory(STATE)
    secure_directory(READY_ROOT)
    descriptor = os.open(STATE/'delivery.lock', os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW, 0o600)
    require(stat.S_ISREG(os.fstat(descriptor).st_mode), 'CONFIG_INVALID')
    fcntl.flock(descriptor, fcntl.LOCK_EX|fcntl.LOCK_NB)
    client = Client()
    while True:
        envelope = None
        finalizer = None
        try:
            reservation = client.next_reservation()
            if reservation is not None:
                try:
                    require(reservation.get('provider_commit') == config['provider_commit'])
                    reserve(reservation)
                    client.reservation_result(reservation, 'RESERVED')
                except Obstruction as error:
                    if error.permanent:
                        client.reservation_result(reservation, 'BLOCKED', error.code)
                    else:
                        raise
            own_ready = record_readiness(client, config)
            atomic_json(STATE/'health.json', {'status':'ok', 'service':'test03-execution-delivery',
                        'run_id':RUN_ID, 'slot':SLOT, 'base_branch':BASE_BRANCH, 'api_origin':API, 'pid':os.getpid(),
                        'provider_commit':config['provider_commit'], 'api_authenticated':True,
                        'observed_at':datetime.datetime.now(datetime.timezone.utc).isoformat()})
            if own_ready is not None and ready_barrier(config) is not None:
                finalizer = finalizer_lock()
                if finalizer is not None:
                    barrier = ready_barrier(config, client)
                    if barrier is not None:
                        # Fetching/parsing the large dependency lock is serialized too.
                        envelope = client.next_job()
                        if envelope is not None:
                            require(envelope.get('operation_id') == own_ready['operation_id'] and
                                    envelope.get('payload_sha256') == own_ready['payload_sha256'] and
                                    envelope.get('payload', {}).get('registration_id') == own_ready['registration_id'] and
                                    envelope['payload'].get('provider_commit') == config['provider_commit'])
                            receipt = process_job(envelope, client)
                            print('TEST03_DELIVERY_EVENT='+json.dumps({'run_id':RUN_ID,
                                  'operation_id':envelope['operation_id'], 'slot':SLOT, 'stage':'PUBLISHED',
                                  'commit_sha':receipt['commit_sha']}, sort_keys=True), flush=True)
            time.sleep(0.5)
        except Obstruction as error:
            if isinstance(envelope, dict) and UUID.fullmatch(envelope.get('operation_id','')) and DIGEST.fullmatch(envelope.get('payload_sha256','')):
                try:
                    client.result(envelope, 'BLOCKED' if error.permanent else 'PENDING', error_code=error.code)
                except Exception:
                    pass
            time.sleep(1)
        except Exception:
            # Raw errors, Git output, compiler streams and credentials never enter service logs.
            if isinstance(envelope, dict) and UUID.fullmatch(envelope.get('operation_id','')) and DIGEST.fullmatch(envelope.get('payload_sha256','')):
                try:
                    client.result(envelope, 'BLOCKED', error_code='BINDING_MISMATCH')
                except Exception:
                    pass
            time.sleep(1)
        finally:
            # Drop the full dependency-lock payload before another slot is admitted.
            envelope = None
            if finalizer is not None:
                os.close(finalizer)


if __name__ == '__main__':
    try:
        main()
    except Exception:
        raise SystemExit('TEST03_DELIVERY_STOPPED: configuration or service lock unavailable') from None

#!/usr/bin/env python3
"""Publish API-authorized DUMMY snapshots to immutable Testboke test branches."""
import datetime
import fcntl
import hashlib
import json
import os
import re
import socket
import stat
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path


HOST = 'v2202607376101477840'
REPOSITORY = 'randogelist/Testboke'
REMOTE = 'https://github.com/randogelist/Testboke.git'
STATE = Path('/var/lib/spinal-testboke-publisher')
SECRETS = Path('/opt/spinal-dummy-lab/secrets')
API = 'http://127.0.0.1:19436'
STORE = 'http://127.0.0.1:19437'
MAX_JSON = 4 * 1024 * 1024
HEX40 = re.compile(r'[0-9a-f]{40}\Z')
HEX64 = re.compile(r'[0-9a-f]{64}\Z')
DIGEST = re.compile(r'sha256:[0-9a-f]{64}\Z')
UUID = re.compile(r'[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\Z')


class Obstruction(Exception):
    def __init__(self, code, permanent=False):
        self.code, self.permanent = code, permanent


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def require(condition, code='PUBLICATION_BINDING_MISMATCH', permanent=True):
    if not condition:
        raise Obstruction(code, permanent)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')


def checksum(raw):
    return hashlib.sha256(raw).hexdigest()


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate JSON field')
        result[key] = value
    return result


def decoded(raw):
    return json.loads(raw.decode('utf-8'), object_pairs_hook=unique_object)


def read_token(name):
    parent = SECRETS.lstat()
    require(stat.S_ISDIR(parent.st_mode) and parent.st_uid == 0 and not parent.st_mode & 0o077,
            'PUBLISHER_CONFIGURATION_INVALID')
    descriptor = os.open(SECRETS / name, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(descriptor, 'rb') as stream:
        info = os.fstat(stream.fileno())
        raw = stream.read(4097)
    require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o022 and
            len(raw) <= 4096 and re.fullmatch(rb'[0-9a-f]{64}\n?', raw), 'PUBLISHER_CONFIGURATION_INVALID')
    return raw.strip().decode('ascii')


class Client:
    def __init__(self):
        self.publisher_token = read_token('publisher_token')
        self.read_token = read_token('store_read_token')
        require(self.publisher_token != self.read_token, 'PUBLISHER_CONFIGURATION_INVALID')
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())

    def http(self, origin, method, path, token, body=None, limit=MAX_JSON):
        headers = {'Authorization': 'Bearer ' + token}
        if body is not None:
            headers['Content-Type'] = 'application/json'
        request = urllib.request.Request(origin + path, data=canonical(body) if body is not None else None,
                                         headers=headers, method=method)
        try:
            with self.opener.open(request, timeout=15) as response:
                require(response.status == 200, 'PUBLISHER_RETRY', False)
                raw = response.read(limit + 1)
                require(len(raw) <= limit, 'PUBLICATION_BINDING_MISMATCH')
                return raw
        except urllib.error.HTTPError as error:
            error.close()
            raise Obstruction('PUBLISHER_RETRY', False) from None
        except (OSError, urllib.error.URLError):
            raise Obstruction('PUBLISHER_RETRY', False) from None

    def next_job(self):
        value = decoded(self.http(API, 'GET', '/internal/publications/next', self.publisher_token))
        require(isinstance(value, dict) and set(value) == {'job'})
        require(value['job'] is None or isinstance(value['job'], dict))
        return value['job']

    def result(self, envelope, state, receipt=None, error_code=None):
        body = {'publication_id': envelope['publication_id'], 'payload_sha256': envelope['payload_sha256'],
                'state': state, 'receipt': receipt, 'error_code': error_code}
        value = decoded(self.http(API, 'POST', '/internal/publications/result', self.publisher_token, body))
        require(isinstance(value, dict) and value.get('publication_id') == envelope['publication_id'] and
                value.get('state') == state, 'PUBLISHER_RETRY', False)

    def verify_artifact(self, job):
        artifact = job['artifact']
        value = decoded(self.http(STORE, 'GET', '/v1/artifacts/' + artifact['artifact_id'], self.read_token))
        require(isinstance(value, dict) and value.get('artifact_id') == artifact['artifact_id'] and
                value.get('manifest') == artifact['manifest'] and value.get('certified') is False and
                value.get('eligible_for_supply') is False, 'ARTIFACT_INVALID')
        raw = self.http(STORE, 'GET', '/v1/objects/' + artifact['object_sha256'], self.read_token,
                        limit=artifact['size_bytes'])
        require(len(raw) == artifact['size_bytes'] and checksum(raw) == artifact['object_sha256'], 'ARTIFACT_INVALID')
        payload = decoded(raw)
        require(isinstance(payload, dict) and payload.get('schema') == 'dummy-compiler-artifact-v1' and
                payload.get('target_id') == 'CASE016' and payload.get('source_utf8') == job['source_utf8'] and
                payload.get('success_lock') == job['success_lock'] and
                payload.get('compiler_results') == job['compiler_results'] and
                all(payload.get(key) == job[key] for key in
                    ['registration_id', 'workspace_epoch', 'source_revision', 'attempt_id', 'source_sha256']) and
                payload.get('simulation') is True and payload.get('proof_verified') is False and
                payload.get('lean_executed') is False, 'ARTIFACT_INVALID')


def validate_job(envelope):
    require(isinstance(envelope, dict) and set(envelope) == {'publication_id', 'payload_sha256', 'payload'})
    require(isinstance(envelope['publication_id'], str) and UUID.fullmatch(envelope['publication_id']))
    job = envelope['payload']
    fields = {'schema', 'repository', 'base_branch', 'base_commit', 'branch', 'provider_commit',
              'registration_id', 'workspace_epoch', 'source_revision', 'attempt_id', 'source_sha256',
              'source_utf8', 'leaner', 'success_lock', 'compiler_results', 'artifact', 'created_at'}
    require(isinstance(job, dict) and set(job) == fields)
    require(envelope['payload_sha256'] == 'sha256:' + checksum(canonical(job)))
    require(job['schema'] == 'testboke-publication-job-v1' and job['repository'] == REPOSITORY and
            job['base_branch'] == 'main')
    for name in ['base_commit', 'provider_commit']:
        require(isinstance(job[name], str) and HEX40.fullmatch(job[name]))
    for name in ['registration_id', 'attempt_id']:
        require(isinstance(job[name], str) and UUID.fullmatch(job[name]))
    require(job['attempt_id'] == envelope['publication_id'] and
            job['branch'] == 'test/case016-' + job['registration_id'])
    require(type(job['workspace_epoch']) is int and job['workspace_epoch'] >= 1 and
            type(job['source_revision']) is int and job['source_revision'] == 12)
    require(isinstance(job['source_utf8'], str) and 0 < len(job['source_utf8'].encode('utf-8')) <= 1024 * 1024 and
            job['source_sha256'] == 'sha256:' + checksum(job['source_utf8'].encode('utf-8')))
    identity = job['leaner']
    require(isinstance(identity, dict) and set(identity) ==
            {'prompt_id', 'worker_id', 'registration_binding_sha256', 'identity'})
    require(isinstance(identity['prompt_id'], str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:-]{0,127}', identity['prompt_id']) and
            identity['worker_id'] == 'netcup-dummy-compiler-pair-v1')
    expected = {'schema': 'dummy-leaner-registration-v1', 'registration_id': job['registration_id'],
                'prompt_id': identity['prompt_id'], 'worker_id': identity['worker_id'], 'target_id': 'CASE016',
                **{name: job[name] for name in ['repository', 'base_branch', 'base_commit', 'branch', 'provider_commit']}}
    require(identity['identity'] == expected and
            identity['registration_binding_sha256'] == 'sha256:' + checksum(canonical(expected)))
    lock = job['success_lock']
    require(isinstance(lock, dict) and lock.get('state') == 'SNAPPED' and lock.get('simulation') is True and
            all(lock.get(name) == job[name] for name in
                ['registration_id', 'workspace_epoch', 'source_revision', 'source_sha256', 'attempt_id']))
    checks = job['compiler_results']
    require(isinstance(checks, dict) and set(checks) == {'compiler_1', 'compiler_2'} and lock.get('compiler_results') == checks)
    for value in checks.values():
        require(value == {'attempt_id': job['attempt_id'], 'source_sha256': job['source_sha256'], 'outcome': 'PASS'})
    require(isinstance(lock.get('snapped_at'), str) and isinstance(job['created_at'], str))
    stamp = datetime.datetime.fromisoformat(lock['snapped_at'].replace('Z', '+00:00'))
    require(stamp.tzinfo is not None and 0 <= stamp.timestamp() <= 4102444800)
    artifact = job['artifact']
    require(isinstance(artifact, dict) and set(artifact) == {'artifact_id', 'object_sha256', 'size_bytes', 'manifest'})
    require(all(isinstance(artifact[name], str) and HEX64.fullmatch(artifact[name]) for name in ['artifact_id', 'object_sha256']))
    require(type(artifact['size_bytes']) is int and 0 < artifact['size_bytes'] <= MAX_JSON)
    manifest = artifact['manifest']
    require(isinstance(manifest, dict) and manifest.get('schema') == 'binary-artifact-manifest-v1' and
            manifest.get('classification') == 'DUMMY' and manifest.get('object_sha256') == artifact['object_sha256'] and
            manifest.get('size_bytes') == artifact['size_bytes'] and manifest.get('media_type') == 'application/json' and
            checksum(canonical(manifest)) == artifact['artifact_id'], 'ARTIFACT_INVALID')
    metadata = manifest.get('metadata')
    require(isinstance(metadata, dict) and metadata.get('kind') == 'DUMMY_SUCCESS_SNAPSHOT' and
            metadata.get('target_id') == 'CASE016' and all(metadata.get(name) == job[name] for name in
                ['registration_id', 'workspace_epoch', 'source_revision', 'source_sha256', 'attempt_id']), 'ARTIFACT_INVALID')
    return job, int(stamp.timestamp())


def git(directory, arguments, data=None, env=None, timeout=45):
    environment = os.environ.copy()
    environment.update(GIT_TERMINAL_PROMPT='0', GIT_CONFIG_NOSYSTEM='0', GIT_OPTIONAL_LOCKS='0')
    if env:
        environment.update(env)
    try:
        result = subprocess.run(['/usr/bin/git', '-C', str(directory), '-c', 'core.hooksPath=/dev/null',
                                 '-c', 'commit.gpgsign=false', *arguments], input=data, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, env=environment, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired):
        raise Obstruction('PUBLISHER_RETRY', False) from None
    require(result.returncode == 0, 'PUBLISHER_RETRY', False)
    require(len(result.stdout) <= 8 * 1024 * 1024, 'PUBLICATION_BINDING_MISMATCH')
    return result.stdout


def remote_ref(directory, branch):
    raw = git(directory, ['ls-remote', '--heads', 'origin', 'refs/heads/' + branch])
    if not raw.strip():
        return None
    lines = raw.decode('ascii').splitlines()
    require(len(lines) == 1, 'PUBLICATION_BINDING_MISMATCH')
    pieces = lines[0].split('\t')
    require(len(pieces) == 2 and HEX40.fullmatch(pieces[0]) and pieces[1] == 'refs/heads/' + branch)
    return pieces[0]


def publish(job, payload_sha256, stamp):
    source_path = 'test-results/' + job['registration_id'] + '/Target.lean'
    manifest_path = 'test-results/' + job['registration_id'] + '/manifest.json'
    source = job['source_utf8'].encode('utf-8')
    # The manifest binds the earlier job, not its own Git commit or blob hash.
    manifest = {'schema': 'testboke-publication-manifest-v1', 'classification': 'DUMMY',
                'proof_verified': False, 'lean_executed': False, 'certified': False,
                'eligible_for_supply': False, 'payload_sha256': payload_sha256,
                'job': {name: value for name, value in job.items() if name != 'source_utf8'},
                'source_file': source_path, 'source_file_sha256': checksum(source)}
    manifest_raw = canonical(manifest) + b'\n'
    with tempfile.TemporaryDirectory(prefix='publish-', dir=STATE) as temporary:
        repository = Path(temporary)
        git(repository, ['init', '--bare', '-q'])
        git(repository, ['remote', 'add', 'origin', REMOTE])
        try:
            git(repository, ['fetch', '--no-tags', '--depth=1', 'origin', job['base_commit']])
        except Obstruction:
            raise Obstruction('BASE_UNAVAILABLE', False) from None
        require(git(repository, ['rev-parse', 'FETCH_HEAD']).decode().strip() == job['base_commit'])
        require(not git(repository, ['ls-tree', job['base_commit'], '--', 'test-results/' + job['registration_id']]).strip())
        git(repository, ['read-tree', job['base_commit']])
        blobs = {}
        for path, raw in [(source_path, source), (manifest_path, manifest_raw)]:
            blob = git(repository, ['hash-object', '-w', '--stdin'], raw).decode().strip()
            require(HEX40.fullmatch(blob))
            blobs[path] = blob
            git(repository, ['update-index', '--add', '--cacheinfo', '100644,' + blob + ',' + path])
        tree = git(repository, ['write-tree']).decode().strip()
        require(HEX40.fullmatch(tree))
        dates = {'GIT_AUTHOR_NAME': 'Spinal Testboke Publisher', 'GIT_AUTHOR_EMAIL': 'testboke@localhost',
                 'GIT_COMMITTER_NAME': 'Spinal Testboke Publisher', 'GIT_COMMITTER_EMAIL': 'testboke@localhost',
                 'GIT_AUTHOR_DATE': '@' + str(stamp) + ' +0000', 'GIT_COMMITTER_DATE': '@' + str(stamp) + ' +0000'}
        message = ('DUMMY CASE016 success_lock ' + job['registration_id'] + '\n\n'
                   'Automatic API publication after matching compiler checks and artifact storage.\n'
                   'No Lean certification or unconditional proof admission.\n').encode()
        commit = git(repository, ['commit-tree', tree, '-p', job['base_commit']], message, dates).decode().strip()
        require(HEX40.fullmatch(commit))
        before = remote_ref(repository, job['branch'])
        require(before in {None, commit}, 'BRANCH_COLLISION')
        if before is None:
            try:
                # Empty expected ref is an atomic create-only lease, never an overwrite.
                git(repository, ['push', '--porcelain', '--force-with-lease=refs/heads/' + job['branch'] + ':',
                                 'origin', commit + ':refs/heads/' + job['branch']])
            except Obstruction:
                observed = remote_ref(repository, job['branch'])
                if observed is not None and observed != commit:
                    raise Obstruction('BRANCH_COLLISION', True) from None
                if observed is None:
                    raise Obstruction('PUBLISHER_RETRY', False) from None
        require(remote_ref(repository, job['branch']) == commit, 'BRANCH_COLLISION')
        git(repository, ['fetch', '--no-tags', 'origin', 'refs/heads/' + job['branch']])
        require(git(repository, ['rev-parse', 'FETCH_HEAD']).decode().strip() == commit)
        header = git(repository, ['cat-file', '-p', commit]).split(b'\n\n', 1)[0].splitlines()
        require([line.decode() for line in header if line.startswith(b'parent ')] == ['parent ' + job['base_commit']])
        require([line.decode() for line in header if line.startswith(b'tree ')] == ['tree ' + tree])
        changes = git(repository, ['diff-tree', '--no-commit-id', '--name-only', '-r', job['base_commit'], commit]).decode().splitlines()
        require(set(changes) == {source_path, manifest_path} and len(changes) == 2)
        require(git(repository, ['show', commit + ':' + source_path]) == source)
        require(git(repository, ['show', commit + ':' + manifest_path]) == manifest_raw)
        require(remote_ref(repository, job['branch']) == commit, 'BRANCH_COLLISION')
        return {'repository': REPOSITORY, 'branch': job['branch'], 'base_commit': job['base_commit'],
                'commit_sha': commit, 'tree_sha': tree, 'source_sha256': job['source_sha256'],
                'artifact_id': job['artifact']['artifact_id'], 'readback_verified': True}


def atomic_json(path, value):
    fd, temporary = tempfile.mkstemp(prefix=path.name + '.', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(canonical(value) + b'\n'); stream.flush(); os.fsync(stream.fileno())
        os.replace(temporary, path)
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def main():
    if socket.gethostname().split('.')[0] != HOST or os.getuid() != 0:
        raise SystemExit('TESTBOKE_PUBLISHER_REFUSED: authorized Netcup root service required')
    revision = os.environ.get('TESTBOKE_PUBLISHER_REVISION', '')
    require(HEX40.fullmatch(revision), 'PUBLISHER_CONFIGURATION_INVALID')
    info = STATE.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o077,
            'PUBLISHER_CONFIGURATION_INVALID')
    lock = os.open(STATE/'publisher.lock', os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    lock_info = os.fstat(lock)
    require(stat.S_ISREG(lock_info.st_mode) and lock_info.st_uid == 0, 'PUBLISHER_CONFIGURATION_INVALID')
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    client = Client()
    authenticated = False
    while True:
        envelope = None
        try:
            envelope = client.next_job()
            authenticated = True
            atomic_json(STATE/'health.json', {'status': 'ok', 'service': 'testboke-publisher', 'pid': os.getpid(),
                        'source_revision': revision, 'api_authenticated': True, 'repository': REPOSITORY,
                        'observed_at': datetime.datetime.now(datetime.timezone.utc).isoformat()})
            if envelope is None:
                time.sleep(0.5)
                continue
            job, stamp = validate_job(envelope)
            client.verify_artifact(job)
            receipt = publish(job, envelope['payload_sha256'], stamp)
            client.result(envelope, 'PUBLISHED', receipt)
            print('TESTBOKE_PUBLISHER_EVENT=' + json.dumps({'publication_id': envelope['publication_id'],
                  'state': 'PUBLISHED', 'commit_sha': receipt['commit_sha']}, sort_keys=True), flush=True)
        except Obstruction as error:
            if envelope is not None and isinstance(envelope, dict) and isinstance(envelope.get('publication_id'), str) and UUID.fullmatch(envelope['publication_id']) and isinstance(envelope.get('payload_sha256'), str) and DIGEST.fullmatch(envelope['payload_sha256']):
                try:
                    client.result(envelope, 'BLOCKED' if error.permanent else 'PENDING', error_code=error.code)
                except Exception:
                    pass
            if not authenticated:
                print('TESTBOKE_PUBLISHER_WAITING_FOR_API', flush=True)
            time.sleep(1)
        except Exception:
            # No exception text, source bytes, Git output or credentials enter logs.
            if envelope is not None and isinstance(envelope, dict) and isinstance(envelope.get('publication_id'), str) and UUID.fullmatch(envelope['publication_id']) and isinstance(envelope.get('payload_sha256'), str) and DIGEST.fullmatch(envelope['payload_sha256']):
                try:
                    client.result(envelope, 'BLOCKED', error_code='PUBLICATION_BINDING_MISMATCH')
                except Exception:
                    pass
            time.sleep(1)


if __name__ == '__main__':
    try:
        main()
    except Exception:
        raise SystemExit('TESTBOKE_PUBLISHER_STOPPED: configuration or service lock unavailable') from None

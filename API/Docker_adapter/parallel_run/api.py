#!/usr/bin/env python3
"""Test03 execution API: isolated run/slot bindings and real compiler delivery.

Derived from lean_lab/api.py at 410c42874f5190621c570fe61872ce01f97b6afa.
Test02 wire and evidence schemas remain in use; setup state is never adopted.

This integration profile never admits certified or unconditional theorem supply.
The public Leaner has no compiler, publisher, GitHub or root-administration credential.
"""
import datetime
import hmac
import json
import os
import re
import sqlite3
import stat
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from shared import (COMPILERS, ERROR_CODES, MAX_BINARY_BYTES, PROFILE, WIRE, canonical,
                    identifier, inventory, is_digest, is_hex, object_sha, require, sha,
                    validate_compiler_result, validate_delivery_receipt, validate_selected_files)

MAX_BODY = 1024 * 1024
MAX_COMPILER_RESPONSE = 32 * 1024 * 1024
REPOSITORY = 'randogelist/Testboke'
SOURCE_PATH = 'Mathlib/Combinatorics/SimpleGraph/Cayley.lean'
STAGE_ORDER = {'PENDING': 0, 'STORED': 1, 'REUSE_PASS': 2, 'PUBLISHED': 3}
FLAGS = {'simulation': False, 'proof_verified': False, 'real_success_snap': False,
         'certified_admission': False, 'eligible_for_supply': False}


class APIError(Exception):
    def __init__(self, status, code):
        self.status, self.code = status, code
        super().__init__(code)


def reject(status, code):
    raise APIError(status, code)


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('DUPLICATE_JSON_FIELD')
        result[key] = value
    return result


def no_number(_):
    raise ValueError('EXACT_INTEGERS_REQUIRED')


def decode(raw):
    value = json.loads(raw.decode('utf-8'), object_pairs_hook=unique,
                       parse_float=no_number, parse_constant=no_number)
    canonical(value)
    return value


def fields(value, required, optional=()):
    if not isinstance(value, dict) or not set(required) <= set(value) or set(value) - set(required) - set(optional):
        reject(400, 'INVALID_REQUEST_SHAPE')


def token_file(variable, default):
    raw = Path(os.environ.get(variable, default)).read_bytes()
    require(32 <= len(raw.strip()) <= 4096 and all(33 <= x <= 126 for x in raw.strip()), 'CONFIG_INVALID')
    return raw.strip().decode('ascii')


def read_json(path, limit=4 * 1024 * 1024):
    with Path(path).open('rb') as stream:
        raw = stream.read(limit + 1)
    require(len(raw) <= limit, 'CONFIG_INVALID')
    return decode(raw)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class Manager:
    def __init__(self):
        self.api_token = token_file('API_TOKEN_FILE', '/run/secrets/api_token')
        self.compiler_token = token_file('COMPILER_TOKEN_FILE', '/run/secrets/compiler_token')
        self.publisher_token = token_file('PUBLISHER_TOKEN_FILE', '/run/secrets/publisher_token')
        require(len({self.api_token, self.compiler_token, self.publisher_token}) == 3, 'CONFIG_INVALID')
        self.slot = os.environ.get('TEST03_SLOT', '')
        self.run_id = os.environ.get('TEST03_RUN_ID', '')
        require(re.fullmatch(r'0[1-6]', self.slot) is not None and
                re.fullmatch(r'TEST03-RUN-[0-9]{8}-[0-9]{2}', self.run_id) is not None, 'CONFIG_INVALID')
        self.policy = read_json(os.environ.get('POLICY_PATH', '/run/secrets/test03_execution_policy'))
        require(self.policy.get('schema') == 'test03-execution-policy-v1' and
                self.policy.get('repository') == REPOSITORY and self.policy.get('run_id') == self.run_id and
                self.policy.get('base_branch') == 'Test_branches_' + self.slot and
                self.policy.get('worker_id') == 'test03-worker-' + self.slot and
                self.policy.get('execution_enabled') is True and
                is_hex(self.policy.get('base_commit'), 40) and
                is_hex(self.policy.get('provider_commit'), 40), 'CONFIG_INVALID')
        self.execution_enabled = True
        self.environment = read_json(os.environ.get('ENVIRONMENT_PATH', '/environment/environment.json'))
        # The pinned full dependency inventory observed on Netcup is 18,246,233
        # bytes. Keep a finite metadata cap above that verified inventory size.
        self.dependency_lock = read_json(os.environ.get('DEP_LOCK_PATH', '/environment/dependency-lock.json'), 32 * 1024 * 1024)
        require(self.environment.get('schema') == 'test02-environment-v1' and self.environment.get('ready') is True and
                self.environment.get('worker_instance_id') == self.policy['worker_id'] and
                self.environment.get('environment_sha256') == object_sha({k: v for k, v in self.environment.items() if k != 'environment_sha256'}) and
                self.environment.get('dependency_lock_sha256') == object_sha(self.dependency_lock) and
                is_digest(self.environment.get('target_type_sha256')) and
                set(self.environment.get('allowed_axioms', [])) == {'propext', 'Classical.choice', 'Quot.sound'}, 'CONFIG_INVALID')
        fixture_path = Path(os.environ.get('FIXTURE_PATH', '/fixtures/fixture.json'))
        fixture_raw = fixture_path.read_bytes()
        self.fixture = decode(fixture_raw)
        self.fixture_sha256 = sha(fixture_raw)
        require(self.fixture.get('source_case') == 'CASE016' and self.fixture.get('source_path') == SOURCE_PATH and
                self.fixture.get('batch_lines') == 25 and len(self.fixture.get('batches', [])) == 12 and
                sha(self.fixture['baseline_utf8']) == 'sha256:' + self.fixture['baseline_sha256'], 'CONFIG_INVALID')
        self.license_utf8 = Path(os.environ.get('LICENSE_PATH', '/fixtures/LICENSE.mathlib')).read_text()
        self.provenance = read_json(os.environ.get('PROVENANCE_PATH', '/fixtures/provenance.json'))
        self.compiler_url = os.environ.get('COMPILER_URL', 'http://compiler:8081')
        parsed = urllib.parse.urlsplit(self.compiler_url)
        require(parsed.scheme == 'http' and parsed.hostname in {'compiler', '127.0.0.1', 'localhost'} and
                parsed.port is not None and 1 <= parsed.port <= 65535 and not parsed.path and not parsed.query and
                not parsed.fragment and not parsed.username and not parsed.password, 'CONFIG_INVALID')
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
        self.lock = threading.RLock()
        self.wake = threading.Event()
        state = Path(os.environ.get('STATE_PATH', '/data/api.sqlite'))
        state.parent.mkdir(parents=True, exist_ok=True)
        self.staging_root = state.parent / 'staging'
        self.staging_root.mkdir(mode=0o700, exist_ok=True)
        self.db = sqlite3.connect(state, check_same_thread=False, timeout=20)
        self.db.row_factory = sqlite3.Row
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.execute('PRAGMA synchronous=FULL')
        self.db.executescript('''
          CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS runs(
            registration_id TEXT PRIMARY KEY, registration_request_id TEXT NOT NULL,
            state TEXT NOT NULL, current_revision INTEGER NOT NULL, source_utf8 TEXT NOT NULL,
            source_sha256 TEXT NOT NULL, data_json TEXT NOT NULL, reservation_json TEXT,
            created_at TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS requests(
            request_id TEXT PRIMARY KEY, request_sha256 TEXT NOT NULL, operation TEXT NOT NULL,
            registration_id TEXT NOT NULL, attempt_id TEXT, http_status INTEGER NOT NULL,
            accepted_json TEXT NOT NULL, created_at TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS attempts(
            attempt_id TEXT PRIMARY KEY, request_id TEXT UNIQUE NOT NULL, registration_id TEXT NOT NULL,
            source_revision INTEGER NOT NULL, source_utf8 TEXT NOT NULL, source_sha256 TEXT NOT NULL,
            binding_json TEXT NOT NULL, state TEXT NOT NULL, outcome TEXT NOT NULL,
            result_json TEXT, error_code TEXT, accepted_sequence INTEGER NOT NULL,
            first_status_sequence INTEGER, lock_json TEXT, created_at TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS events(
            sequence INTEGER PRIMARY KEY AUTOINCREMENT, registration_id TEXT NOT NULL,
            request_id TEXT NOT NULL, attempt_id TEXT, event TEXT NOT NULL,
            observed_at TEXT NOT NULL, details_json TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS finalizations(
            operation_id TEXT PRIMARY KEY, registration_id TEXT UNIQUE NOT NULL,
            payload_sha256 TEXT NOT NULL, payload_json TEXT NOT NULL,
            stage TEXT NOT NULL, receipts_json TEXT NOT NULL, error_code TEXT,
            retry_count INTEGER NOT NULL, next_retry_at REAL NOT NULL, created_at TEXT NOT NULL);
        ''')
        with self.lock, self.db:
            # Run and slot namespaces cannot adopt setup state or another run's
            # registrations. Matching state remains replayable after API restart.
            scope_sha256 = object_sha({'profile': PROFILE, 'run_id': self.run_id, 'slot': self.slot,
                                       'policy_sha256': object_sha(self.policy),
                                       'environment_sha256': self.environment['environment_sha256']})
            scoped = self.db.execute("SELECT value FROM meta WHERE key='execution_scope_sha256'").fetchone()
            require(scoped is not None or all(
                self.db.execute('SELECT COUNT(*) FROM ' + table).fetchone()[0] == 0
                for table in ('runs', 'requests', 'attempts', 'events', 'finalizations')), 'CONFIG_INVALID')
            for key, value in [('wire_version', WIRE), ('fixture_sha256', self.fixture_sha256),
                               ('execution_scope_sha256', scope_sha256)]:
                existing = self.db.execute('SELECT value FROM meta WHERE key=?', (key,)).fetchone()
                require(not existing or existing['value'] == value, 'CONFIG_INVALID')
                self.db.execute('INSERT OR IGNORE INTO meta VALUES (?,?)', (key, value))
            self.db.execute('INSERT OR IGNORE INTO meta VALUES (?,?)', ('ordering_domain', str(uuid.uuid4())))
            self.ordering_domain = self.db.execute("SELECT value FROM meta WHERE key='ordering_domain'").fetchone()['value']
            for item in self.db.execute("SELECT * FROM attempts WHERE state='RUNNING'").fetchall():
                self.db.execute("UPDATE attempts SET state='BLOCKED',outcome='UNKNOWN',error_code='API_RESTARTED_DURING_ATTEMPT' WHERE attempt_id=?", (item['attempt_id'],))
                self.event(item['registration_id'], item['request_id'], 'ATTEMPT_BLOCKED', item['attempt_id'], {'error_code': 'API_RESTARTED_DURING_ATTEMPT'})
        self.worker = threading.Thread(target=self.work_loop, name='test03-compilation-queue', daemon=True)
        self.worker.start()

    def event(self, registration_id, request_id, name, attempt_id=None, details=None):
        row = self.db.execute('INSERT INTO events(registration_id,request_id,attempt_id,event,observed_at,details_json) VALUES (?,?,?,?,?,?)',
                              (registration_id, request_id, attempt_id, name, now(), canonical(details or {}).decode()))
        return row.lastrowid

    def compiler_health(self):
        request = urllib.request.Request(self.compiler_url + '/healthz', headers={'Accept': 'application/json'})
        with self.opener.open(request, timeout=5) as response:
            require(response.status == 200, 'COMPILER_UNAVAILABLE')
            raw = response.read(16385)
            require(len(raw) <= 16384, 'COMPILER_UNAVAILABLE')
            value = decode(raw)
        require(value.get('schema') == 'test02-compiler-health-v1' and value.get('service') == 'test02-lean-compiler' and
                value.get('status') == 'ok' and value.get('ready') is True and
                all(value.get(k) == self.environment[k] for k in ['environment_sha256', 'dependency_lock_sha256', 'target_type_sha256', 'worker_instance_id']) and
                identifier(value.get('container_identity')), 'COMPILER_UNAVAILABLE')
        return value

    def run(self, registration_id):
        return self.db.execute('SELECT * FROM runs WHERE registration_id=?', (registration_id,)).fetchone()

    def active(self):
        item = self.db.execute("SELECT value FROM meta WHERE key='active_registration'").fetchone()
        return self.run(item['value']) if item else None

    def registration_view(self, row):
        data = json.loads(row['data_json'])
        return {'state': row['state'], 'registration_id': row['registration_id'], 'workspace_epoch': 1,
                'profile': PROFILE, 'run_id': self.run_id, 'worker_id': self.policy['worker_id'],
                'admission_branch': self.policy['base_branch'], 'base_branch': self.policy['base_branch'],
                'execution_enabled': self.execution_enabled,
                'lease_id': data['lease_id'], 'lease_generation': 1, 'source_revision': row['current_revision'],
                'source_sha256': row['source_sha256'], 'leaner': data['leaner'],
                'environment': data['environment'], 'publication': {**data['publication'], 'state': 'WAITING_LOCK'},
                'autonomy_policy': data['autonomy'], **FLAGS, 'lean_executed': False}

    def remember(self, body, operation, registration_id, status, value, attempt_id=None):
        result = {'wire_version': WIRE, 'request_id': body['request_id'],
                  'request_sha256': object_sha(body), **value, **FLAGS}
        self.db.execute('INSERT INTO requests VALUES (?,?,?,?,?,?,?,?)',
                        (body['request_id'], object_sha(body), operation, registration_id, attempt_id,
                         status, canonical(result).decode(), now()))
        return status, result

    def mutate(self, operation, body):
        if not isinstance(body, dict) or body.get('wire_version') != WIRE or not identifier(body.get('request_id')):
            reject(400, 'INVALID_REQUEST')
        with self.lock, self.db:
            previous = self.db.execute('SELECT * FROM requests WHERE request_id=?', (body['request_id'],)).fetchone()
            if previous:
                if previous['request_sha256'] != object_sha(body) or previous['operation'] != operation:
                    reject(409, 'IDEMPOTENCY_CONFLICT')
                return previous['http_status'], json.loads(previous['accepted_json'])
            if operation == 'RESET_TARGET':
                result = self.register(body)
            elif operation == 'FEED':
                result = self.feed(body)
            else:
                reject(409, 'TEST_PROFILE_OPERATION_UNSUPPORTED')
        self.wake.set()
        return result

    def register(self, body):
        fields(body, {'wire_version', 'request_id', 'target_id', 'mode', 'leaner', 'publication', 'autonomy'})
        fields(body['leaner'], {'prompt_id'})
        fields(body['publication'], {'repository', 'base_branch', 'base_commit'})
        fields(body['autonomy'], {'no_poll_seconds', 'deadline_seconds', 'recovery_deadline_seconds'})
        if body['target_id'] != 'CASE016' or body['mode'] != 'REAL_LEAN_TEST' or not identifier(body['leaner']['prompt_id']):
            reject(422, 'TEST_PROFILE_MISMATCH')
        if body['autonomy'] != {'no_poll_seconds': 360, 'deadline_seconds': 600, 'recovery_deadline_seconds': 180}:
            reject(422, 'AUTONOMY_POLICY_MISMATCH')
        if any(body['publication'][k] != self.policy[k] for k in body['publication']):
            reject(409, 'PUBLICATION_POLICY_MISMATCH')
        # A run names one six-worker cohort. Exact request replay is handled
        # by mutate before this guard; no second registration may reopen a
        # completed slot after its immutable finalization-ready marker exists.
        if self.db.execute('SELECT 1 FROM runs LIMIT 1').fetchone():
            reject(409, 'RUN_ALREADY_REGISTERED')
        try:
            health = self.compiler_health()
        except Exception:
            reject(503, 'COMPILER_UNAVAILABLE')
        registration_id, lease_id = str(uuid.uuid4()), str(uuid.uuid4())
        branch = self.policy['base_branch'] + '_result_' + registration_id
        publication = {'repository': REPOSITORY, 'base_branch': self.policy['base_branch'],
                       'base_commit': self.policy['base_commit'], 'branch': branch,
                       'provider_commit': self.policy['provider_commit'], 'run_id': self.run_id}
        identity = {'schema': 'test02-leaner-registration-v1', 'registration_id': registration_id,
                    'prompt_id': body['leaner']['prompt_id'], 'worker_id': health['worker_instance_id'],
                    'lease_id': lease_id, 'lease_generation': 1, 'workspace_epoch': 1, 'target_id': 'CASE016',
                    **publication, 'environment_sha256': health['environment_sha256'],
                    'dependency_lock_sha256': health['dependency_lock_sha256'],
                    'target_type_sha256': health['target_type_sha256'], 'autonomy': body['autonomy'],
                    'execution_enabled': self.execution_enabled}
        leaner = {'identity': identity, 'registration_binding_sha256': object_sha(identity),
                  'prompt_id': identity['prompt_id'], 'worker_id': identity['worker_id']}
        data = {'lease_id': lease_id, 'leaner': leaner, 'publication': publication, 'autonomy': body['autonomy'],
                'environment': {**self.environment, 'container_identity': health['container_identity']}}
        self.db.execute('INSERT INTO runs VALUES (?,?,?,?,?,?,?,?,?)',
                        (registration_id, body['request_id'], 'REGISTERING', 0, self.fixture['baseline_utf8'],
                         'sha256:' + self.fixture['baseline_sha256'], canonical(data).decode(), None, now()))
        self.db.execute('INSERT OR REPLACE INTO meta VALUES (?,?)', ('active_registration', registration_id))
        self.event(registration_id, body['request_id'], 'REGISTRATION_REQUESTED')
        return self.remember(body, 'RESET_TARGET', registration_id, 202, self.registration_view(self.run(registration_id)))

    def binding(self, run, attempt_id, revision, source_sha256):
        data = json.loads(run['data_json'])
        env = data['environment']
        return {'registration_id': run['registration_id'], 'lease_id': data['lease_id'], 'lease_generation': 1,
                'workspace_epoch': 1, 'attempt_id': attempt_id, 'source_revision': revision,
                'source_sha256': source_sha256, 'target_type_sha256': env['target_type_sha256'],
                'environment_sha256': env['environment_sha256'], 'dependency_lock_sha256': env['dependency_lock_sha256'],
                'worker_instance_id': env['worker_instance_id'], 'container_identity': env['container_identity']}

    def feed(self, body):
        fields(body, {'wire_version', 'request_id', 'registration_id', 'workspace_epoch', 'source_revision',
                      'source_sha256', 'submission_index', 'patch', 'microgoals'})
        run = self.active()
        if not run or run['registration_id'] != body['registration_id'] or type(body['workspace_epoch']) is not int or body['workspace_epoch'] != 1:
            reject(409, 'STALE_FENCE')
        if run['state'] != 'ARMED':
            reject(409, 'RUN_NOT_OPEN')
        if self.db.execute("SELECT 1 FROM attempts WHERE registration_id=? AND state IN ('QUEUED','RUNNING')", (run['registration_id'],)).fetchone():
            reject(409, 'BUSY')
        revision = run['current_revision'] + 1
        if type(body['source_revision']) is not int or body['source_revision'] != run['current_revision'] or body['source_sha256'] != run['source_sha256']:
            reject(409, 'STALE_SOURCE')
        if type(body['submission_index']) is not int or body['submission_index'] != revision or not 1 <= revision <= 12:
            reject(409, 'FIXTURE_SEQUENCE_MISMATCH')
        batch = self.fixture['batches'][revision - 1]
        expected = {'path': SOURCE_PATH, 'start_line': batch['line_start_1based'], 'line_count': 25,
                    'replacement_utf8': batch['replacement_utf8'], 'replacement_sha256': 'sha256:' + batch['replacement_sha256'],
                    'expected_result_sha256': 'sha256:' + batch['expected_after_source_sha256']}
        if body['patch'] != expected:
            reject(422, 'FIXTURE_PATCH_MISMATCH')
        goals = body['microgoals']
        if not isinstance(goals, list) or len(goals) != 3:
            reject(422, 'THREE_MICROGOALS_REQUIRED')
        for index, goal in enumerate(goals, 1):
            fields(goal, {'id', 'goal'})
            if goal['id'] != 'M' + str(index) or not isinstance(goal['goal'], str) or not 1 <= len(goal['goal']) <= 1000:
                reject(422, 'MICROGOAL_INVALID')
        lines = run['source_utf8'].splitlines(keepends=True)
        start = expected['start_line'] - 1
        lines[start:start + 25] = expected['replacement_utf8'].splitlines(keepends=True)
        source = ''.join(lines)
        if sha(source) != expected['expected_result_sha256']:
            reject(409, 'SOURCE_INTEGRITY_MISMATCH')
        attempt_id = str(uuid.uuid4())
        binding = self.binding(run, attempt_id, revision, sha(source))
        sequence = self.event(run['registration_id'], body['request_id'], 'FEED_ACCEPTED', attempt_id,
                              {'source_revision': revision, 'source_sha256': sha(source)})
        self.db.execute('INSERT INTO attempts VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                        (attempt_id, body['request_id'], run['registration_id'], revision, source, sha(source),
                         canonical(binding).decode(), 'QUEUED', 'UNKNOWN', None, None, sequence, None, None, now()))
        self.db.execute('UPDATE runs SET current_revision=?,source_utf8=?,source_sha256=? WHERE registration_id=?',
                        (revision, source, sha(source), run['registration_id']))
        return self.remember(body, 'FEED', run['registration_id'], 202,
                             {'state': 'QUEUED', 'attempt_id': attempt_id, **binding,
                              'accepted_sequence': sequence, 'lean_executed': False}, attempt_id)

    def stage(self, attempt, result):
        selected_inventory = inventory(result['selected_files'])
        files = validate_selected_files(result['selected_files'], selected_inventory)
        path = self.staging_root / attempt['attempt_id']
        if path.exists():
            require(path.is_dir() and not path.is_symlink(), 'STAGING_FAILED')
        else:
            path.mkdir(mode=0o700)
        items = [('source/' + SOURCE_PATH, attempt['source_utf8'].encode()),
                 ('selected-inventory.json', canonical(selected_inventory)),
                 ('compiler-results.json', canonical(result['compiler_results']))]
        items += [('binaries/' + name, raw) for name, raw in files]
        directories = {path, self.staging_root}
        for name, raw in items:
            target = path / name
            target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            current = target.parent
            while current != path.parent:
                directories.add(current)
                current = current.parent
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
            try:
                fd = os.open(target, flags, 0o400)
            except FileExistsError:
                require(target.is_file() and not target.is_symlink() and target.read_bytes() == raw, 'STAGING_FAILED')
            else:
                with os.fdopen(fd, 'wb') as stream:
                    stream.write(raw)
                    stream.flush()
                    os.fsync(stream.fileno())
            require(target.read_bytes() == raw, 'STAGING_FAILED')
        for directory in sorted(directories, key=lambda p: len(p.parts), reverse=True):
            descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
        return selected_inventory

    def finalize_compilation(self, attempt_id, result=None, error_code=None):
        with self.lock, self.db:
            attempt = self.db.execute('SELECT * FROM attempts WHERE attempt_id=?', (attempt_id,)).fetchone()
            if not attempt or attempt['state'] != 'RUNNING':
                return
            run = self.run(attempt['registration_id'])
            binding = json.loads(attempt['binding_json'])
            if run['state'] != 'ARMED' or run['current_revision'] != attempt['source_revision'] or run['source_sha256'] != attempt['source_sha256']:
                error_code = 'BINDING_MISMATCH'
            passed = False
            if not error_code:
                try:
                    passed = validate_compiler_result(result, binding)
                    if passed:
                        selected_inventory = self.stage(attempt, result)
                except (ValueError, OSError, KeyError, TypeError):
                    error_code = 'COMPILER_RESPONSE_INVALID'
            if error_code:
                self.db.execute("UPDATE attempts SET state='BLOCKED',outcome='UNKNOWN',error_code=? WHERE attempt_id=?", (error_code, attempt_id))
                self.event(run['registration_id'], attempt['request_id'], 'ATTEMPT_BLOCKED', attempt_id, {'error_code': error_code})
                return
            # Selected bytes are durable before this transaction can persist the lock.
            result_summary = {k: v for k, v in result.items() if k != 'selected_files'}
            outcome = 'PASS' if passed else ('FAIL' if any(x['outcome'] == 'FAIL' for x in result['compiler_results'].values()) else 'UNKNOWN')
            self.db.execute("UPDATE attempts SET state='FINISHED',outcome=?,result_json=? WHERE attempt_id=?",
                            (outcome, canonical(result_summary).decode(), attempt_id))
            self.event(run['registration_id'], attempt['request_id'], 'COMPILER_PAIR_FINISHED', attempt_id, {'outcome': outcome})
            if not passed:
                return
            sequence = self.event(run['registration_id'], attempt['request_id'], 'SUCCESS_LOCK_SNAPPED', attempt_id)
            lock = {'state': 'SNAPPED', 'common_binding': binding,
                    'compiler_1_receipt_sha256': result['compiler_results']['compiler_1']['receipt_sha256'],
                    'compiler_2_receipt_sha256': result['compiler_results']['compiler_2']['receipt_sha256'],
                    'selected_output_inventory_sha256': object_sha(selected_inventory),
                    'snapped_sequence': sequence, 'snapped_at': now(), 'registration_id': run['registration_id'],
                    'attempt_id': attempt_id, 'workspace_epoch': 1, 'source_revision': attempt['source_revision'],
                    'source_sha256': attempt['source_sha256']}
            lock['success_lock_sha256'] = object_sha(lock)
            data = json.loads(run['data_json'])
            payload = {'schema': 'test02-finalization-job-v1', 'registration_id': run['registration_id'],
                       'attempt_id': attempt_id, 'workspace_epoch': 1, 'source_revision': attempt['source_revision'],
                       'source_sha256': attempt['source_sha256'], 'source_utf8': attempt['source_utf8'],
                       **data['publication'], 'leaner': data['leaner'], 'common_binding': binding,
                       'success_lock': lock, 'compiler_results': result['compiler_results'],
                       'selected_files': result['selected_files'], 'selected_output_inventory': selected_inventory,
                       'selected_output_inventory_sha256': object_sha(selected_inventory),
                       'dependency_lock': self.dependency_lock, 'environment': self.environment,
                       'license_utf8': self.license_utf8, 'provenance': self.provenance}
            self.db.execute('UPDATE attempts SET lock_json=? WHERE attempt_id=?', (canonical(lock).decode(), attempt_id))
            self.db.execute("UPDATE runs SET state='SNAPPED' WHERE registration_id=?", (run['registration_id'],))
            self.db.execute('INSERT INTO finalizations VALUES (?,?,?,?,?,?,?,?,?,?)',
                            (attempt_id, run['registration_id'], object_sha(payload), canonical(payload).decode(),
                             'PENDING', '{}', None, 0, 0, now()))
            self.event(run['registration_id'], attempt['request_id'], 'FINALIZATION_QUEUED', attempt_id)

    def work_loop(self):
        while True:
            try:
                with self.lock, self.db:
                    attempt = self.db.execute("SELECT * FROM attempts WHERE state='QUEUED' ORDER BY accepted_sequence LIMIT 1").fetchone()
                    if attempt:
                        self.db.execute("UPDATE attempts SET state='RUNNING' WHERE attempt_id=?", (attempt['attempt_id'],))
                        self.event(attempt['registration_id'], attempt['request_id'], 'COMPILER_PAIR_STARTED', attempt['attempt_id'])
                if not attempt:
                    self.wake.wait(0.5)
                    self.wake.clear()
                    continue
                body = {'schema': 'test02-compile-request-v1', 'binding': json.loads(attempt['binding_json']),
                        'source_utf8': attempt['source_utf8']}
                request = urllib.request.Request(self.compiler_url + '/compile', data=canonical(body), method='POST',
                                                 headers={'Authorization': 'Bearer ' + self.compiler_token,
                                                          'Content-Type': 'application/json', 'Accept': 'application/json'})
                with self.opener.open(request, timeout=180) as response:
                    require(response.status == 200, 'COMPILER_UNAVAILABLE')
                    raw = response.read(MAX_COMPILER_RESPONSE + 1)
                    require(len(raw) <= MAX_COMPILER_RESPONSE, 'COMPILER_RESPONSE_INVALID')
                    result = decode(raw)
                self.finalize_compilation(attempt['attempt_id'], result)
            except Exception:
                if 'attempt' in locals() and attempt:
                    self.finalize_compilation(attempt['attempt_id'], error_code='COMPILER_UNAVAILABLE')
                time.sleep(0.2)

    def next_reservation(self):
        with self.lock:
            row = self.db.execute("SELECT * FROM runs WHERE state='REGISTERING' ORDER BY created_at LIMIT 1").fetchone()
            if not row:
                return {'job': None}
            data = json.loads(row['data_json'])
            return {'job': {'registration_id': row['registration_id'], **data['publication']}}

    def reservation_result(self, body):
        fields(body, {'registration_id', 'state', 'base_commit', 'branch', 'remote_base_present', 'branch_absent', 'error_code'})
        with self.lock, self.db:
            row = self.run(body['registration_id'])
            if not row:
                reject(404, 'NOT_FOUND')
            data = json.loads(row['data_json'])
            if body['base_commit'] != data['publication']['base_commit'] or body['branch'] != data['publication']['branch']:
                reject(409, 'BINDING_MISMATCH')
            if row['reservation_json']:
                if json.loads(row['reservation_json']) != body:
                    reject(409, 'IDEMPOTENCY_CONFLICT')
                return {'state': row['state'], 'registration_id': row['registration_id'], 'replayed': True}
            if row['state'] != 'REGISTERING' or body['state'] not in {'RESERVED', 'BLOCKED'}:
                reject(409, 'RESERVATION_STATE_INVALID')
            if body['state'] == 'RESERVED':
                if body['remote_base_present'] is not True or body['branch_absent'] is not True or body['error_code'] is not None:
                    reject(422, 'RESERVATION_READBACK_REQUIRED')
                # Ensure the compiler instance did not change while reservation waited.
                try:
                    health = self.compiler_health()
                    require(health['container_identity'] == data['environment']['container_identity'], 'COMPILER_UNAVAILABLE')
                except Exception:
                    reject(503, 'COMPILER_UNAVAILABLE')
                state = 'ARMED'
            else:
                if body['error_code'] not in ERROR_CODES:
                    reject(422, 'INVALID_ERROR_CODE')
                state = 'REGISTRATION_BLOCKED'
            self.db.execute('UPDATE runs SET state=?,reservation_json=? WHERE registration_id=?', (state, canonical(body).decode(), row['registration_id']))
            self.event(row['registration_id'], row['registration_request_id'], 'LEANER_REGISTERED' if state == 'ARMED' else 'REGISTRATION_BLOCKED',
                       details={'state': state, 'remote_base_present': body['remote_base_present'], 'branch_absent': body['branch_absent']})
            return {'state': state, 'registration_id': row['registration_id'], 'replayed': False}

    def finalization_ready(self):
        # Read-only publisher observation; it neither drives compilation nor
        # counts as a public STATUS arrival in the autonomy chronology.
        with self.lock:
            row = self.active()
            if not row or row['state'] not in {'SNAPPED', 'PUBLISHED'}:
                return {'ready': None}
            if self.db.execute("SELECT 1 FROM attempts WHERE state IN ('QUEUED','RUNNING') LIMIT 1").fetchone():
                return {'ready': None}
            final = self.db.execute('SELECT operation_id,payload_sha256 FROM finalizations WHERE registration_id=?', (row['registration_id'],)).fetchone()
            if not final:
                return {'ready': None}
            attempt = self.db.execute('SELECT * FROM attempts WHERE attempt_id=? AND registration_id=?',
                                      (final['operation_id'], row['registration_id'])).fetchone()
            if not attempt or attempt['state'] != 'FINISHED' or attempt['outcome'] != 'PASS' or not attempt['lock_json']:
                return {'ready': None}
            lock = json.loads(attempt['lock_json'])
            if (lock.get('state') != 'SNAPPED' or lock.get('registration_id') != row['registration_id'] or
                    lock.get('attempt_id') != final['operation_id'] or
                    lock.get('source_revision') != row['current_revision'] or
                    lock.get('source_sha256') != row['source_sha256']):
                return {'ready': None}
            return {'ready': {'run_id': self.run_id, 'slot': self.slot,
                              'registration_id': row['registration_id'], 'operation_id': final['operation_id'],
                              'payload_sha256': final['payload_sha256'],
                              'provider_commit': self.policy['provider_commit'], 'compiler_inflight': False}}

    def next_finalization(self):
        with self.lock, self.db:
            row = self.db.execute("SELECT * FROM finalizations WHERE stage NOT IN ('PUBLISHED','BLOCKED') AND next_retry_at<=? ORDER BY next_retry_at,created_at LIMIT 1", (time.time(),)).fetchone()
            if not row:
                return {'job': None}
            payload = json.loads(row['payload_json'])
            try:
                staged = self.staging_root / row['operation_id']
                require((staged / ('source/' + SOURCE_PATH)).read_bytes() == payload['source_utf8'].encode(), 'STAGING_FAILED')
                require((staged / 'selected-inventory.json').read_bytes() == canonical(payload['selected_output_inventory']), 'STAGING_FAILED')
                for member in payload['selected_output_inventory']:
                    raw = (staged / 'binaries' / member['path']).read_bytes()
                    require(len(raw) == member['size_bytes'] and sha(raw) == member['sha256'], 'STAGING_FAILED')
            except (ValueError, OSError, KeyError):
                self.db.execute("UPDATE finalizations SET stage='BLOCKED',error_code='STAGING_FAILED' WHERE operation_id=?", (row['operation_id'],))
                attempt = self.db.execute('SELECT request_id FROM attempts WHERE attempt_id=?', (row['operation_id'],)).fetchone()
                self.event(row['registration_id'], attempt['request_id'], 'FINALIZATION_BLOCKED', row['operation_id'], {'error_code': 'STAGING_FAILED'})
                return {'job': None}
            return {'job': {'operation_id': row['operation_id'], 'payload_sha256': row['payload_sha256'],
                            'payload': payload, 'stage': row['stage'],
                            'receipts': json.loads(row['receipts_json']), 'error_code': row['error_code']}}

    def finalization_result(self, body):
        fields(body, {'operation_id', 'payload_sha256', 'stage', 'receipt', 'error_code'})
        with self.lock, self.db:
            row = self.db.execute('SELECT * FROM finalizations WHERE operation_id=?', (body['operation_id'],)).fetchone()
            if not row:
                reject(404, 'NOT_FOUND')
            if body['payload_sha256'] != row['payload_sha256']:
                reject(409, 'BINDING_MISMATCH')
            stage = body['stage']
            payload, receipts = json.loads(row['payload_json']), json.loads(row['receipts_json'])
            if stage in receipts:
                if body['receipt'] != receipts[stage] or body['error_code'] is not None:
                    reject(409, 'IDEMPOTENCY_CONFLICT')
                return {'state': row['stage'], 'operation_id': row['operation_id'], 'replayed': True}
            if row['stage'] in {'PUBLISHED', 'BLOCKED'}:
                if stage == 'BLOCKED' and row['stage'] == 'BLOCKED' and body['error_code'] == row['error_code'] and body['receipt'] is None:
                    return {'state': row['stage'], 'operation_id': row['operation_id'], 'replayed': True}
                reject(409, 'TERMINAL_DELIVERY_STATE')
            attempt = self.db.execute('SELECT * FROM attempts WHERE attempt_id=?', (row['operation_id'],)).fetchone()
            if stage in {'PENDING', 'BLOCKED'}:
                if body['receipt'] is not None or body['error_code'] not in ERROR_CODES:
                    reject(422, 'INVALID_ERROR_CODE')
                updated = 'BLOCKED' if stage == 'BLOCKED' else row['stage']
                self.db.execute('UPDATE finalizations SET stage=?,error_code=?,retry_count=retry_count+1,next_retry_at=? WHERE operation_id=?',
                                (updated, body['error_code'], time.time() + 1, row['operation_id']))
                self.event(row['registration_id'], attempt['request_id'], 'FINALIZATION_' + stage, row['operation_id'], {'error_code': body['error_code']})
                return {'state': updated, 'operation_id': row['operation_id'], 'replayed': False}
            if stage not in STAGE_ORDER or body['error_code'] is not None or STAGE_ORDER[stage] != STAGE_ORDER[row['stage']] + 1:
                reject(409, 'DELIVERY_STAGE_ORDER')
            try:
                validate_delivery_receipt(stage, body['receipt'], payload, receipts)
            except (ValueError, TypeError, KeyError):
                reject(422, 'DELIVERY_RECEIPT_INVALID')
            receipts[stage] = body['receipt']
            self.db.execute('UPDATE finalizations SET stage=?,receipts_json=?,error_code=NULL,next_retry_at=0 WHERE operation_id=?',
                            (stage, canonical(receipts).decode(), row['operation_id']))
            self.event(row['registration_id'], attempt['request_id'], {'STORED': 'BINARY_STORED', 'REUSE_PASS': 'BINARY_REUSE_VERIFIED', 'PUBLISHED': 'GITHUB_BINARY_PUBLISHED'}[stage], row['operation_id'])
            if stage == 'REUSE_PASS':
                self.event(row['registration_id'], attempt['request_id'], 'PUBLICATION_QUEUED', row['operation_id'])
            if stage == 'PUBLISHED':
                self.db.execute("UPDATE runs SET state='PUBLISHED' WHERE registration_id=?", (row['registration_id'],))
            return {'state': stage, 'operation_id': row['operation_id'], 'replayed': False}

    def status(self, request_id):
        with self.lock, self.db:
            request = self.db.execute('SELECT * FROM requests WHERE request_id=?', (request_id,)).fetchone()
            if not request:
                reject(404, 'NOT_FOUND')
            row = self.run(request['registration_id'])
            sequence = self.event(row['registration_id'], request_id, 'STATUS_ARRIVED', request['attempt_id'])
            # ANY STATUS for this registration counts, including a historical request.
            self.db.execute('UPDATE attempts SET first_status_sequence=? WHERE registration_id=? AND first_status_sequence IS NULL AND accepted_sequence<?',
                            (sequence, row['registration_id'], sequence))
            data = json.loads(row['data_json'])
            view = self.registration_view(row)
            result = {'wire_version': WIRE, 'request_id': request_id, 'request_sha256': request['request_sha256'],
                      'operation': request['operation'], 'state': row['state'], 'registration': view,
                      'leaner': data['leaner'], 'environment': data['environment'],
                      'ordering_domain': self.ordering_domain, 'status_arrival_sequence': sequence,
                      'attempt': None, 'success_lock': {'state': 'OPEN'}, 'artifact': None, 'reuse_receipt': None,
                      'publication': {**data['publication'], 'state': 'WAITING_LOCK'},
                      **FLAGS, 'lean_executed': False, 'binary_published': False, 'github_published': False}
            attempt = self.db.execute('SELECT * FROM attempts WHERE attempt_id=?', (request['attempt_id'],)).fetchone() if request['attempt_id'] else None
            if attempt:
                result['state'] = attempt['state']
                result['registration_state'] = row['state']
                compiler = json.loads(attempt['result_json']) if attempt['result_json'] else None
                pair = compiler['compiler_results'] if compiler else {}
                result['attempt'] = {'attempt_id': attempt['attempt_id'], 'registration_id': attempt['registration_id'],
                                     'workspace_epoch': 1, 'source_revision': attempt['source_revision'],
                                     'source_sha256': attempt['source_sha256'], 'state': attempt['state'], 'outcome': attempt['outcome'],
                                     'binding': json.loads(attempt['binding_json']), 'compiler_results': pair,
                                     'compiler_1_tail': pair.get('compiler_1', {}).get('tail', []),
                                     'compiler_2_tail': pair.get('compiler_2', {}).get('tail', []),
                                     'error_code': attempt['error_code']}
                result['lean_executed'] = bool(compiler and compiler.get('lean_executed'))
                if attempt['lock_json']:
                    result['success_lock'] = json.loads(attempt['lock_json'])
                final = self.db.execute('SELECT * FROM finalizations WHERE operation_id=?', (attempt['attempt_id'],)).fetchone()
                if final:
                    receipts = json.loads(final['receipts_json'])
                    result['artifact'] = ({**receipts['STORED'], 'state': 'STORED', 'classification': 'UNVERIFIED',
                                           'certified': False, 'eligible_for_supply': False} if 'STORED' in receipts else None)
                    result['reuse_receipt'] = receipts.get('REUSE_PASS')
                    result['publication'] = {**data['publication'], 'state': final['stage'],
                                             'operation_id': final['operation_id'], 'payload_sha256': final['payload_sha256'],
                                             'receipt': receipts.get('PUBLISHED'), 'error_code': final['error_code'],
                                             'retry_count': final['retry_count']}
                    result['binary_published'] = result['github_published'] = final['stage'] == 'PUBLISHED'
                published = self.db.execute("SELECT sequence FROM events WHERE attempt_id=? AND event='GITHUB_BINARY_PUBLISHED' ORDER BY sequence LIMIT 1", (attempt['attempt_id'],)).fetchone()
                first = attempt['first_status_sequence']
                pub_sequence = published['sequence'] if published else None
                verdict = 'NOT_OBSERVED' if first is None else ('ESTABLISHED' if pub_sequence is not None and pub_sequence < first else 'NOT_ESTABLISHED')
                result['autonomy'] = {'ordering_domain': self.ordering_domain,
                                      'final_feed_accepted_sequence': attempt['accepted_sequence'],
                                      'first_status_arrival_after_final_feed_sequence': first,
                                      'published_sequence': pub_sequence, 'verdict': verdict}
            result['events'] = [{'sequence': e['sequence'], 'event': e['event'], 'attempt_id': e['attempt_id'],
                                 'request_id': e['request_id'], 'observed_at': e['observed_at'],
                                 'details': json.loads(e['details_json'])}
                                for e in self.db.execute('SELECT * FROM events WHERE registration_id=? ORDER BY sequence', (row['registration_id'],))]
            return result

    def health(self):
        return {'schema': 'test03-execution-api-health-v1', 'service': 'test03-execution-api', 'status': 'ok',
                'run_id': self.run_id, 'slot': self.slot, 'worker_id': self.policy['worker_id'],
                'base_branch': self.policy['base_branch'], 'admission_branch': self.policy['base_branch'],
                'base_commit': self.policy['base_commit'], 'execution_enabled': self.execution_enabled,
                'wire_version': WIRE, 'profile': PROFILE, 'provider_commit': self.policy['provider_commit'],
                'environment_sha256': self.environment['environment_sha256'], **FLAGS}


class Handler(BaseHTTPRequestHandler):
    server_version = 'Test03ExecutionAPI/1'

    def log_message(self, *args):
        pass

    @property
    def manager(self):
        return self.server.manager

    def send_json(self, status, value):
        raw = canonical(value)
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(raw)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(raw)

    def authenticate(self, publisher=False):
        expected = 'Bearer ' + (self.manager.publisher_token if publisher else self.manager.api_token)
        if not hmac.compare_digest(self.headers.get('Authorization', ''), expected):
            reject(401, 'AUTHENTICATION_REQUIRED')

    def body(self):
        if self.headers.get('Content-Type', '').split(';')[0].strip() != 'application/json':
            reject(415, 'JSON_REQUIRED')
        try:
            size = int(self.headers.get('Content-Length', '-1'))
        except ValueError:
            reject(400, 'CONTENT_LENGTH_REQUIRED')
        if not 0 < size <= MAX_BODY:
            reject(413, 'REQUEST_TOO_LARGE')
        try:
            return decode(self.rfile.read(size))
        except (ValueError, UnicodeError, TypeError, RecursionError):
            reject(400, 'INVALID_JSON')

    def do_GET(self):
        try:
            if self.path == '/healthz':
                self.send_json(200, self.manager.health())
                return
            if self.path in {'/internal/reservations/next', '/internal/finalizations/next', '/internal/finalizations/ready'}:
                self.authenticate(publisher=True)
                if self.path.endswith('finalizations/ready'):
                    value = self.manager.finalization_ready()
                else:
                    value = self.manager.next_reservation() if self.path.endswith('reservations/next') else self.manager.next_finalization()
                self.send_json(200, value)
                return
            self.authenticate()
            prefix = '/api/v1/status/'
            if not self.path.startswith(prefix) or not identifier(self.path[len(prefix):]):
                reject(404, 'NOT_FOUND')
            self.send_json(200, self.manager.status(self.path[len(prefix):]))
        except APIError as exc:
            self.send_json(exc.status, {'error': {'code': exc.code}, **FLAGS})
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            self.send_json(500, {'error': {'code': 'INTERNAL_OBSTRUCTION'}, **FLAGS})

    def do_POST(self):
        try:
            if self.path in {'/internal/reservations/result', '/internal/finalizations/result'}:
                self.authenticate(publisher=True)
                body = self.body()
                value = self.manager.reservation_result(body) if self.path.endswith('reservations/result') else self.manager.finalization_result(body)
                self.send_json(200, value)
                return
            self.authenticate()
            operations = {'/api/v1/reset_target': 'RESET_TARGET', '/api/v1/feed': 'FEED',
                          '/api/v1/reset_local': 'RESET_LOCAL', '/api/v1/supply_identity': 'SUPPLY_IDENTITY'}
            if self.path not in operations:
                reject(404, 'NOT_FOUND')
            status, value = self.manager.mutate(operations[self.path], self.body())
            self.send_json(status, value)
        except APIError as exc:
            self.send_json(exc.status, {'error': {'code': exc.code}, **FLAGS})
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            self.send_json(500, {'error': {'code': 'INTERNAL_OBSTRUCTION'}, **FLAGS})


def main():
    manager = Manager()
    server = ThreadingHTTPServer((os.environ.get('BIND_HOST', '0.0.0.0'), int(os.environ.get('PORT', '8080'))), Handler)
    server.manager = manager
    server.serve_forever(poll_interval=0.2)


if __name__ == '__main__':
    main()

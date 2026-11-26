#!/usr/bin/env python3
"""Persistent HTTP test API. Simulates workflow only; never verifies Lean proofs."""
import datetime
import hashlib
import hmac
import json
import os
import re
import sqlite3
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

WIRE = 'system-joint-dummy-api-v1'
MAX_BODY = 1024 * 1024
FLAGS = {'simulation': True, 'proof_verified': False, 'lean_executed': False,
         'binary_published': False, 'github_published': False}
COMMON = {'wire_version', 'request_id'}
FENCE = {'registration_id', 'workspace_epoch'}
TERMINAL = 'DUMMY_SUCCESS_SNAP_SIMULATED'
COMPILERS = ('compiler_1', 'compiler_2')
TEST_REPOSITORY = 'randogelist/Testboke'
TEST_WORKER = 'netcup-dummy-compiler-pair-v1'


class APIError(Exception):
    def __init__(self, status, code, message):
        self.status, self.code, self.message = status, code, message
        super().__init__(code)


def reject(status, code, message):
    raise APIError(status, code, message)


def timestamp():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def sha(text):
    return 'sha256:' + hashlib.sha256(text.encode('utf-8')).hexdigest()


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            reject(400, 'INVALID_REQUEST', 'Duplicate JSON keys are not allowed.')
        result[key] = value
    return result


def no_float(_):
    reject(400, 'INVALID_REQUEST', 'Only exact integers are supported.')


def decode(raw):
    try:
        value = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_object,
                           parse_float=no_float, parse_constant=no_float)
        canonical(value)
        return value
    except (UnicodeError, ValueError, TypeError, RecursionError):
        reject(400, 'INVALID_REQUEST', 'Invalid restricted UTF-8 JSON.')


def canonical(value):
    def validate(item):
        if item is None or isinstance(item, bool):
            return
        if type(item) is int and abs(item) <= 9007199254740991:
            return
        if isinstance(item, str):
            item.encode('utf-8')
            return
        if isinstance(item, list):
            for child in item:
                validate(child)
            return
        if isinstance(item, dict):
            for key, child in item.items():
                if not isinstance(key, str) or not key.isascii():
                    raise ValueError('field names must be ASCII')
                validate(child)
            return
        raise ValueError('unsupported value')
    validate(value)
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'), sort_keys=True)


def fields(body, names):
    if not isinstance(body, dict) or set(body) != set(names):
        reject(400, 'INVALID_REQUEST', 'Missing or unsupported request fields.')


def positive_integer(value, minimum=0, maximum=9007199254740991):
    return type(value) is int and minimum <= value <= maximum


def identifier(value):
    return isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}', value)


def digest(value):
    return isinstance(value, str) and re.fullmatch(r'sha256:[0-9a-f]{64}', value)


def git_sha(value):
    return isinstance(value, str) and re.fullmatch(r'[0-9a-f]{40}', value)


def publication_policy():
    path = os.environ.get('TESTBOKE_POLICY_FILE')
    if not path:
        return None
    with Path(path).open('rb') as stream:
        raw = stream.read(4097)
    if len(raw) > 4096:
        raise ValueError('Oversized Testboke policy')
    policy = decode(raw)
    allowed = {'schema', 'enabled', 'repository', 'base_branch', 'base_commit', 'provider_commit'}
    if (not isinstance(policy, dict) or not set(policy) <= allowed or
            policy.get('schema') != 'testboke-publication-policy-v1' or type(policy.get('enabled')) is not bool):
        raise ValueError('Invalid Testboke policy')
    if not policy['enabled']:
        return None
    if (set(policy) != allowed or policy['repository'] != TEST_REPOSITORY or
            policy['base_branch'] != 'main' or not git_sha(policy['base_commit']) or
            not git_sha(policy['provider_commit'])):
        raise ValueError('Invalid enabled Testboke policy')
    return policy


def token_file(variable, default):
    with Path(os.environ.get(variable, default)).open('rb') as stream:
        raw = stream.read(4097)
    if len(raw) > 4096:
        raise ValueError('Oversized secret file')
    value = raw.decode('ascii').strip()
    if len(value) < 32 or any(not 33 <= ord(ch) <= 126 for ch in value):
        raise ValueError('A scoped token of at least 32 ASCII characters is required')
    return value


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Lab:
    def __init__(self):
        self.api_token = token_file('API_TOKEN_FILE', '/run/secrets/api_token')
        self.compiler_token = token_file('COMPILER_TOKEN_FILE', '/run/secrets/compiler_token')
        self.store_token = token_file('STORE_WRITE_TOKEN_FILE', '/run/secrets/store_write_token')
        self.publication_policy = publication_policy()
        self.publisher_token = (token_file('PUBLISHER_TOKEN_FILE', '/run/secrets/publisher_token')
                                if os.environ.get('PUBLISHER_TOKEN_FILE') else None)
        if self.publication_policy and not self.publisher_token:
            raise ValueError('Enabled Testboke publication requires its separate publisher credential')
        if self.publisher_token in {self.api_token, self.compiler_token, self.store_token}:
            raise ValueError('Publisher credential must be separate from worker credentials')
        self.store_url = os.environ.get('STORE_URL', '')
        store = urllib.parse.urlsplit(self.store_url)
        if (store.scheme != 'http' or store.hostname not in {'binary-store', '127.0.0.1', 'localhost', '::1'} or
                store.username is not None or store.password is not None or store.path or
                store.query or store.fragment or '?' in self.store_url or '#' in self.store_url or
                store.netloc.endswith(':') or any(ch.isspace() for ch in self.store_url) or
                store.port is None or not 1 <= store.port <= 65535 or
                (store.hostname == 'binary-store' and store.port != 8082)):
            raise ValueError('STORE_URL must be the fixed internal or loopback HTTP store origin')
        self.compiler_url = os.environ.get('COMPILER_URL', 'http://compiler:8081/compile')
        parsed = urllib.parse.urlsplit(self.compiler_url)
        if (parsed.scheme != 'http' or parsed.hostname not in {'compiler', '127.0.0.1', 'localhost', '::1'} or
                parsed.path != '/compile' or parsed.query or parsed.fragment or parsed.username or parsed.password):
            raise ValueError('Compiler URL must be the fixed internal or loopback compile route')
        if parsed.port is not None and not 1 <= parsed.port <= 65535:
            raise ValueError('Invalid compiler port')
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
        raw = Path(os.environ.get('FIXTURE_PATH', '/fixtures/fixture.json')).read_bytes()
        if len(raw) > 1024 * 1024:
            raise ValueError('Fixture too large')
        self.fixture = decode(raw)
        self.fixture_sha = 'sha256:' + hashlib.sha256(raw).hexdigest()
        self.validate_fixture()
        self.lock = threading.RLock()
        self.wake = threading.Event()
        self.archive_wake = threading.Event()
        state_path = Path(os.environ.get('STATE_PATH', '/data/lab.sqlite'))
        state_path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(state_path, check_same_thread=False, timeout=15)
        self.db.row_factory = sqlite3.Row
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.execute('PRAGMA synchronous=FULL')
        self.db.executescript('''
          CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS runs (
            registration_id TEXT PRIMARY KEY, workspace_epoch INTEGER NOT NULL,
            source_revision INTEGER NOT NULL, submission_index INTEGER NOT NULL,
            state TEXT NOT NULL, source_utf8 TEXT NOT NULL, source_sha256 TEXT NOT NULL,
            terminal_event TEXT, created_at TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS requests (
            request_id TEXT PRIMARY KEY, request_sha256 TEXT NOT NULL, operation TEXT NOT NULL,
            registration_id TEXT, workspace_epoch INTEGER, http_status INTEGER NOT NULL,
            accepted_json TEXT NOT NULL, request_state TEXT NOT NULL, snapshot_json TEXT NOT NULL,
            attempt_id TEXT, created_at TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS attempts (
            attempt_id TEXT PRIMARY KEY, request_id TEXT UNIQUE NOT NULL,
            registration_id TEXT NOT NULL, workspace_epoch INTEGER NOT NULL,
            source_revision INTEGER NOT NULL, submission_index INTEGER NOT NULL,
            source_utf8 TEXT NOT NULL, source_sha256 TEXT NOT NULL,
            state TEXT NOT NULL, outcome TEXT NOT NULL,
            compiler_1_tail TEXT NOT NULL, compiler_2_tail TEXT NOT NULL, error_code TEXT);
          CREATE TABLE IF NOT EXISTS events (
            sequence INTEGER PRIMARY KEY AUTOINCREMENT, registration_id TEXT NOT NULL,
            workspace_epoch INTEGER NOT NULL, request_id TEXT NOT NULL, attempt_id TEXT,
            event TEXT NOT NULL, observed_at TEXT NOT NULL, details_json TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS artifact_outbox (
            attempt_id TEXT PRIMARY KEY, request_id TEXT NOT NULL,
            registration_id TEXT NOT NULL, workspace_epoch INTEGER NOT NULL,
            source_revision INTEGER NOT NULL, payload_json TEXT NOT NULL,
            manifest_json TEXT NOT NULL, object_sha256 TEXT NOT NULL,
            expected_artifact_id TEXT NOT NULL, artifact_id TEXT,
            state TEXT NOT NULL, retry_count INTEGER NOT NULL,
            next_retry_at REAL NOT NULL, error_code TEXT, created_at TEXT NOT NULL,
            stored_at TEXT);
          CREATE TABLE IF NOT EXISTS attempt_compiler_results (
            attempt_id TEXT PRIMARY KEY, results_json TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS success_locks (
            attempt_id TEXT PRIMARY KEY, registration_id TEXT NOT NULL,
            workspace_epoch INTEGER NOT NULL, source_revision INTEGER NOT NULL,
            source_sha256 TEXT NOT NULL, lock_json TEXT NOT NULL,
            UNIQUE(registration_id,workspace_epoch));
          CREATE TABLE IF NOT EXISTS publication_registrations (
            registration_id TEXT PRIMARY KEY, leaner_json TEXT NOT NULL, destination_json TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS publication_outbox (
            publication_id TEXT PRIMARY KEY, request_id TEXT NOT NULL,
            registration_id TEXT NOT NULL, workspace_epoch INTEGER NOT NULL,
            source_revision INTEGER NOT NULL, payload_sha256 TEXT NOT NULL,
            payload_json TEXT NOT NULL, state TEXT NOT NULL,
            retry_count INTEGER NOT NULL, next_retry_at REAL NOT NULL,
            error_code TEXT, receipt_json TEXT, created_at TEXT NOT NULL, published_at TEXT);
        ''')
        with self.lock, self.db:
            for key, value in [('wire_version', WIRE), ('fixture_sha256', self.fixture_sha)]:
                old = self.db.execute('SELECT value FROM meta WHERE key=?', (key,)).fetchone()
                if old and old['value'] != value:
                    raise ValueError('Persistent state belongs to a different lab contract or fixture')
                self.db.execute('INSERT OR IGNORE INTO meta VALUES (?,?)', (key, value))
            self.db.execute('INSERT OR IGNORE INTO meta VALUES (?,?)', ('ordering_domain', str(uuid.uuid4())))
            self.ordering_domain = self.db.execute('SELECT value FROM meta WHERE key=?', ('ordering_domain',)).fetchone()['value']
            interrupted = self.db.execute("SELECT * FROM attempts WHERE state='RUNNING'").fetchall()
            for attempt in interrupted:
                self.block_attempt(attempt, 'API_RESTARTED_DURING_ATTEMPT')
            # A remote request may have completed before a crash. Replay the same
            # content/manifest identities instead of creating a different record.
            self.db.execute("UPDATE artifact_outbox SET state='PENDING',next_retry_at=0,error_code='API_RESTARTED_DURING_ARCHIVE' WHERE state='STORING'")
        self.worker = threading.Thread(target=self.work_loop, name='dummy-work-queue', daemon=True)
        self.archive_worker = threading.Thread(target=self.archive_loop, name='dummy-artifact-outbox', daemon=True)
        self.worker.start()
        self.archive_worker.start()

    def validate_fixture(self):
        f = self.fixture
        if (f['source_case'] != 'CASE016' or f['source_path'] != 'Mathlib/Combinatorics/SimpleGraph/Cayley.lean' or
                f['batch_lines'] != 25 or len(f['batches']) != 12 or
                sha(f['baseline_utf8']) != 'sha256:' + f['baseline_sha256']):
            raise ValueError('Unexpected fixture')
        source = f['baseline_utf8']
        for index, batch in enumerate(f['batches'], 1):
            if (batch['sequence'] != index or batch['line_count'] != 25 or
                    sha(source) != 'sha256:' + batch['expected_before_source_sha256'] or
                    sha(batch['replacement_utf8']) != 'sha256:' + batch['replacement_sha256']):
                raise ValueError('Invalid fixture source chain')
            lines = source.split('\n')
            if len(lines) != 151 or lines[-1] != '':
                raise ValueError('Fixture must contain 150 LF-terminated physical lines')
            start = batch['line_start_1based'] - 1
            replacement = batch['replacement_utf8'].split('\n')
            if len(replacement) != 26 or replacement[-1] != '' or '\r' in batch['replacement_utf8']:
                raise ValueError('Invalid fixture replacement')
            lines[start:start + 25] = replacement[:-1]
            source = '\n'.join(lines)
            if sha(source) != 'sha256:' + batch['expected_after_source_sha256']:
                raise ValueError('Invalid fixture result')
        if sha(source) != 'sha256:' + f['final_source_sha256']:
            raise ValueError('Fixture does not restore original bytes')

    def event(self, run, request_id, name, attempt_id=None, details=None):
        cur = self.db.execute('INSERT INTO events(registration_id,workspace_epoch,request_id,attempt_id,event,observed_at,details_json) VALUES (?,?,?,?,?,?,?)',
                              (run['registration_id'], run['workspace_epoch'], request_id, attempt_id,
                               name, timestamp(), canonical(details or {})))
        return cur.lastrowid

    def snapshot(self, run):
        return {key: run[key] for key in ['registration_id', 'workspace_epoch', 'source_revision',
                                          'submission_index', 'state', 'source_sha256', 'terminal_event']} | FLAGS

    def active(self):
        row = self.db.execute("SELECT value FROM meta WHERE key='active_registration'").fetchone()
        return self.db.execute('SELECT * FROM runs WHERE registration_id=?', (row['value'],)).fetchone() if row else None

    def guard(self, body, allow_blocked=True):
        if not identifier(body.get('registration_id')) or not positive_integer(body.get('workspace_epoch'), 1):
            reject(400, 'INVALID_REQUEST', 'An exact registration and integer workspace epoch are required.')
        run = self.active()
        if (not run or run['registration_id'] != body['registration_id'] or
                run['workspace_epoch'] != body['workspace_epoch']):
            reject(409, 'STALE_FENCE', 'Registration or workspace epoch is stale.')
        if run['state'] == 'DUMMY_COMPLETE':
            reject(409, 'DUMMY_CLOSED', 'This simulated run is closed.')
        if run['state'] == 'DUMMY_CLEARED':
            reject(409, 'STALE_FENCE', 'This simulated run was cleared.')
        busy = self.db.execute("SELECT 1 FROM attempts WHERE registration_id=? AND state IN ('QUEUED','RUNNING')", (run['registration_id'],)).fetchone()
        if busy:
            reject(409, 'BUSY', 'One simulated attempt is already queued or running.')
        if not allow_blocked and run['state'] == 'DUMMY_BLOCKED':
            reject(409, 'DUMMY_BLOCKED', 'Reset the blocked simulation before submitting new work.')
        return run

    def remember(self, body, request_hash, operation, run, status, result, attempt_id=None):
        result = {'wire_version': WIRE, 'request_id': body['request_id'],
                  'request_sha256': request_hash, **result, **FLAGS}
        self.db.execute('INSERT INTO requests VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                        (body['request_id'], request_hash, operation,
                         run['registration_id'] if run else None, run['workspace_epoch'] if run else None,
                         status, canonical(result), 'QUEUED' if attempt_id else 'FINISHED',
                         canonical(self.snapshot(run)) if run else '{}', attempt_id, timestamp()))
        return status, result

    def mutate(self, operation, body):
        if not isinstance(body, dict) or body.get('wire_version') != WIRE or not identifier(body.get('request_id')):
            reject(400, 'INVALID_REQUEST', 'The dummy wire version and a valid request ID are required.')
        request_hash = sha(canonical(body))
        with self.lock, self.db:
            previous = self.db.execute('SELECT * FROM requests WHERE request_id=?', (body['request_id'],)).fetchone()
            if previous:
                if previous['request_sha256'] != request_hash or previous['operation'] != operation:
                    reject(409, 'IDEMPOTENCY_CONFLICT', 'Request ID already binds a different request.')
                return previous['http_status'], json.loads(previous['accepted_json'])
            if operation == 'RESET_TARGET':
                return self.reset_target(body, request_hash)
            if operation == 'FEED':
                response = self.feed(body, request_hash)
            elif operation == 'RESET_LOCAL':
                response = self.reset_local(body, request_hash)
            elif operation == 'SUPPLY_IDENTITY':
                reject(409, 'DUMMY_SUPPLY_DISABLED', 'The dummy lab cannot admit or supply certified binaries.')
            else:
                reject(404, 'NOT_FOUND', 'Unknown operation.')
        # Durable acceptance commits before the worker is notified.
        self.wake.set()
        return response

    def reset_target(self, body, request_hash):
        if body.get('mode') != 'DUMMY':
            reject(422, 'MODE_NOT_SUPPORTED', 'Only the explicit DUMMY simulation mode is available.')
        if body.get('target_id') is None:
            fields(body, COMMON | FENCE | {'target_id', 'mode'})
            run = self.guard(body)
            self.db.execute("UPDATE runs SET state='DUMMY_CLEARED' WHERE registration_id=?", (run['registration_id'],))
            run = self.db.execute('SELECT * FROM runs WHERE registration_id=?', (run['registration_id'],)).fetchone()
            self.event(run, body['request_id'], 'DUMMY_TARGET_CLEARED')
            self.db.execute("DELETE FROM meta WHERE key='active_registration'")
            return self.remember(body, request_hash, 'RESET_TARGET', run, 200, self.snapshot(run))
        opt_in = 'leaner' in body or 'publication' in body
        fields(body, COMMON | {'target_id', 'mode'} | ({'leaner', 'publication'} if opt_in else set()))
        if body['target_id'] != 'CASE016':
            reject(422, 'TARGET_NOT_SUPPORTED', 'Only the pinned CASE016 fixture is available.')
        if opt_in:
            fields(body['leaner'], {'prompt_id'})
            fields(body['publication'], {'repository', 'base_branch', 'base_commit'})
            if not identifier(body['leaner']['prompt_id']):
                reject(400, 'INVALID_REQUEST', 'The Leaner prompt identity must be a bounded safe identifier.')
            if not self.publication_policy:
                reject(409, 'PUBLICATION_DISABLED', 'Testboke publication is not enabled by the installed policy.')
            if any(body['publication'][key] != self.publication_policy[key]
                   for key in ['repository', 'base_branch', 'base_commit']):
                reject(409, 'PUBLICATION_POLICY_MISMATCH', 'The requested destination must match the frozen Testboke policy.')
        active = self.active()
        if active and active['state'] not in {'DUMMY_COMPLETE', 'DUMMY_CLEARED'}:
            reject(409, 'TARGET_ALREADY_REGISTERED', 'A dummy target is already active; reset or clear it explicitly.')
        registration_id = str(uuid.uuid4())
        self.db.execute('INSERT INTO runs VALUES (?,?,?,?,?,?,?,?,?)',
                        (registration_id, 1, 0, 0, 'DUMMY_ARMED', self.fixture['baseline_utf8'],
                         'sha256:' + self.fixture['baseline_sha256'], None, timestamp()))
        self.db.execute('INSERT OR REPLACE INTO meta VALUES (?,?)', ('active_registration', registration_id))
        extra = {}
        if opt_in:
            destination = {key: self.publication_policy[key]
                           for key in ['repository', 'base_branch', 'base_commit', 'provider_commit']}
            destination['branch'] = 'test/case016-' + registration_id
            identity = {'schema': 'dummy-leaner-registration-v1', 'registration_id': registration_id,
                        'prompt_id': body['leaner']['prompt_id'], 'worker_id': TEST_WORKER,
                        'target_id': 'CASE016', **destination}
            leaner = {'prompt_id': identity['prompt_id'], 'worker_id': TEST_WORKER,
                      'registration_binding_sha256': sha(canonical(identity)), 'identity': identity}
            self.db.execute('INSERT INTO publication_registrations VALUES (?,?,?)',
                            (registration_id, canonical(leaner), canonical(destination)))
            extra = {'leaner': leaner, 'publication': {**destination, 'state': 'WAITING_LOCK'}}
        run = self.active()
        sequence = self.event(run, body['request_id'], 'DUMMY_REGISTERED')
        return self.remember(body, request_hash, 'RESET_TARGET', run, 201,
                             self.snapshot(run) | {'target_id': 'CASE016', 'mode': 'DUMMY',
                                                   'fixture_sha256': self.fixture_sha,
                                                   'event_sequence': sequence, 'ordering_domain': self.ordering_domain,
                                                   **extra})

    def feed(self, body, request_hash):
        fields(body, COMMON | FENCE | {'source_revision', 'source_sha256', 'submission_index', 'patch', 'microgoals'})
        if (not positive_integer(body['source_revision']) or not digest(body['source_sha256']) or
                not positive_integer(body['submission_index'], 1, 12)):
            reject(400, 'INVALID_REQUEST', 'Invalid source fence or submission index.')
        goals = body['microgoals']
        if not isinstance(goals, list) or len(goals) != 3:
            reject(400, 'INVALID_REQUEST', 'Exactly M1, M2 and M3 are required.')
        for expected, goal in zip(['M1', 'M2', 'M3'], goals):
            fields(goal, {'id', 'goal'})
            if goal['id'] != expected or not isinstance(goal['goal'], str) or not 1 <= len(goal['goal']) <= 2000:
                reject(400, 'INVALID_REQUEST', 'Microgoals must have ordered distinct IDs and bounded descriptions.')
        patch = body['patch']
        fields(patch, {'path', 'start_line', 'line_count', 'replacement_utf8', 'replacement_sha256', 'expected_result_sha256'})
        replacement = patch['replacement_utf8']
        if (patch['path'] != self.fixture['source_path'] or not positive_integer(patch['start_line'], 1, 150) or
                type(patch['line_count']) is not int or patch['line_count'] != 25 or
                not isinstance(replacement, str) or '\r' in replacement or
                not replacement.endswith('\n') or replacement.count('\n') != 25 or
                not digest(patch['replacement_sha256']) or not digest(patch['expected_result_sha256'])):
            reject(400, 'INVALID_REQUEST', 'A fixed target path and exactly 25 LF-terminated replacement lines are required.')
        if sha(replacement) != patch['replacement_sha256']:
            reject(409, 'SOURCE_HASH_MISMATCH', 'Replacement bytes do not match their digest.')
        run = self.guard(body, allow_blocked=False)
        if run['source_revision'] != body['source_revision'] or run['source_sha256'] != body['source_sha256']:
            reject(409, 'STALE_FENCE', 'The source revision or digest is stale.')
        if body['submission_index'] != run['submission_index'] + 1:
            reject(409, 'FIXTURE_SEQUENCE', 'The next exact fixture submission is required.')
        batch = self.fixture['batches'][body['submission_index'] - 1]
        if (patch['start_line'] != batch['line_start_1based'] or replacement != batch['replacement_utf8'] or
                patch['expected_result_sha256'] != 'sha256:' + batch['expected_after_source_sha256'] or
                run['source_sha256'] != 'sha256:' + batch['expected_before_source_sha256']):
            reject(422, 'FIXTURE_MISMATCH', 'The patch does not match the authorized dummy fixture sequence.')
        lines = run['source_utf8'].split('\n')
        start = patch['start_line'] - 1
        lines[start:start + 25] = replacement.split('\n')[:-1]
        source = '\n'.join(lines)
        after_hash = sha(source)
        if after_hash != patch['expected_result_sha256']:
            reject(409, 'SOURCE_HASH_MISMATCH', 'The resulting source digest does not match.')
        revision = run['source_revision'] + 1
        attempt_id = str(uuid.uuid4())
        self.db.execute("UPDATE runs SET source_utf8=?,source_sha256=?,source_revision=?,submission_index=?,state='DUMMY_ACTIVE' WHERE registration_id=?",
                        (source, after_hash, revision, body['submission_index'], run['registration_id']))
        self.db.execute('INSERT INTO attempts VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
                        (attempt_id, body['request_id'], run['registration_id'], run['workspace_epoch'],
                         revision, body['submission_index'], source, after_hash, 'QUEUED', 'PENDING', '[]', '[]', None))
        run = self.active()
        sequence = self.event(run, body['request_id'], 'DUMMY_FEED_ACCEPTED', attempt_id,
                              {'source_sha256': after_hash, 'source_revision': revision,
                               'submission_index': body['submission_index']})
        return self.remember(body, request_hash, 'FEED', run, 202,
                             self.snapshot(run) | {'state': 'QUEUED', 'attempt_id': attempt_id,
                                                   'accepted_sequence': sequence, 'ordering_domain': self.ordering_domain,
                                                   'microgoals': goals}, attempt_id)

    def reset_local(self, body, request_hash):
        fields(body, COMMON | FENCE)
        run = self.guard(body)
        self.event(run, body['request_id'], 'DUMMY_EPOCH_RETIRED')
        self.db.execute("UPDATE runs SET workspace_epoch=workspace_epoch+1,source_revision=0,submission_index=0,state='DUMMY_ARMED',source_utf8=?,source_sha256=?,terminal_event=NULL WHERE registration_id=?",
                        (self.fixture['baseline_utf8'], 'sha256:' + self.fixture['baseline_sha256'], run['registration_id']))
        run = self.active()
        self.event(run, body['request_id'], 'DUMMY_LOCAL_RESET')
        return self.remember(body, request_hash, 'RESET_LOCAL', run, 200, self.snapshot(run))

    def status(self, request_id):
        if not identifier(request_id):
            reject(404, 'NOT_FOUND', 'No accessible request exists.')
        with self.lock, self.db:
            request = self.db.execute('SELECT * FROM requests WHERE request_id=?', (request_id,)).fetchone()
            if not request:
                reject(404, 'NOT_FOUND', 'No accessible request exists.')
            snapshot = json.loads(request['snapshot_json'])
            # This sequence orders manager processing under the database lock.
            # It is not the HTTP socket/header arrival time.
            observed = self.event(snapshot, request_id, 'DUMMY_STATUS_OBSERVED')
            attempt = None
            artifact = None
            if request['attempt_id']:
                row = self.db.execute('SELECT * FROM attempts WHERE attempt_id=?', (request['attempt_id'],)).fetchone()
                attempt = {key: row[key] for key in ['attempt_id', 'request_id', 'registration_id',
                                                     'workspace_epoch', 'source_revision', 'source_sha256',
                                                     'submission_index', 'state', 'outcome', 'error_code']}
                attempt.update(compiler_1_tail=json.loads(row['compiler_1_tail']),
                               compiler_2_tail=json.loads(row['compiler_2_tail']), **FLAGS)
                result_row = self.db.execute('SELECT results_json FROM attempt_compiler_results WHERE attempt_id=?',
                                             (row['attempt_id'],)).fetchone()
                attempt['compiler_results'] = json.loads(result_row['results_json']) if result_row else None
                job = self.db.execute('SELECT * FROM artifact_outbox WHERE attempt_id=?', (request['attempt_id'],)).fetchone()
                if job:
                    artifact = self.artifact_status(job)
            rows = self.db.execute('SELECT * FROM events WHERE registration_id=? AND workspace_epoch=? ORDER BY sequence',
                                   (request['registration_id'], request['workspace_epoch'])).fetchall()
            events = [{'sequence': row['sequence'], 'event': row['event'], 'request_id': row['request_id'],
                       'attempt_id': row['attempt_id'], 'observed_at': row['observed_at'],
                       'details': json.loads(row['details_json'])} for row in rows]
            publication = self.publication_status(request['registration_id'], request['attempt_id'])
            registration = self.db.execute('SELECT leaner_json FROM publication_registrations WHERE registration_id=?',
                                           (request['registration_id'],)).fetchone()
            return {'wire_version': WIRE, 'request_id': request_id, 'operation': request['operation'],
                    'request_state': request['request_state'], 'accepted': json.loads(request['accepted_json']),
                    'run': snapshot, 'attempt': attempt, 'artifact': artifact, 'events': events,
                    'success_lock': self.success_lock_status(snapshot, attempt),
                    'leaner': json.loads(registration['leaner_json']) if registration else None,
                    'publication': publication,
                    'status_processing_sequence': observed, 'ordering_domain': self.ordering_domain,
                    'ordering_semantics': 'MANAGER_PROCESSING_ORDER_NOT_HTTP_INGRESS', **FLAGS,
                    'github_published': bool(publication and publication['state'] == 'PUBLISHED')}

    def publication_status(self, registration_id, attempt_id):
        registration = self.db.execute('SELECT * FROM publication_registrations WHERE registration_id=?',
                                       (registration_id,)).fetchone()
        if not registration:
            return None
        result = {**json.loads(registration['destination_json']), 'publication_id': attempt_id,
                  'state': 'WAITING_LOCK', 'payload_sha256': None, 'receipt': None,
                  'retry_count': 0, 'error_code': None}
        if attempt_id is None:
            return result
        job = self.db.execute('SELECT * FROM publication_outbox WHERE publication_id=? AND registration_id=?',
                              (attempt_id, registration_id)).fetchone()
        if job:
            result.update(state=job['state'], payload_sha256=job['payload_sha256'],
                          receipt=json.loads(job['receipt_json']) if job['receipt_json'] else None,
                          retry_count=job['retry_count'], error_code=job['error_code'])
        elif self.db.execute('SELECT 1 FROM success_locks WHERE attempt_id=? AND registration_id=?',
                              (attempt_id, registration_id)).fetchone():
            result['state'] = 'WAITING_ARTIFACT'
        return result

    def success_lock_status(self, snapshot, attempt):
        binding = {key: snapshot.get(key) for key in
                   ['registration_id', 'workspace_epoch', 'source_revision', 'source_sha256']}
        binding['attempt_id'] = attempt['attempt_id'] if attempt else None
        if attempt:
            row = self.db.execute('SELECT lock_json FROM success_locks WHERE attempt_id=?',
                                  (attempt['attempt_id'],)).fetchone()
            if row:
                lock = json.loads(row['lock_json'])
                if any(lock.get(key) != value for key, value in binding.items()):
                    raise ValueError('Stored success lock does not match historical request')
                return lock
            # Older completed runs retain their historical outcome, but have no
            # evidence for the new two-compiler gate. Never invent a lock for them.
            if attempt['state'] == 'FINISHED' and attempt['outcome'] == 'PASS' and attempt['compiler_results'] is None:
                return {'state': 'UNKNOWN', **binding, 'simulation': True,
                        'reason': 'LEGACY_COMPILER_EVIDENCE_UNAVAILABLE'}
        return {'state': 'OPEN', **binding, 'simulation': True}

    def snap_success_lock(self, run, attempt, result):
        # The worker holds the database lock/transaction and has rechecked the
        # exact attempt fence. A lock, terminal event and archive job commit once.
        if not all(result['compiler_results'][name]['outcome'] == 'PASS' for name in COMPILERS):
            raise ValueError('Both compiler passes are required')
        lock = {'state': 'SNAPPED', 'registration_id': run['registration_id'],
                'workspace_epoch': run['workspace_epoch'], 'source_revision': run['source_revision'],
                'source_sha256': run['source_sha256'], 'attempt_id': attempt['attempt_id'],
                'compiler_results': result['compiler_results'], 'snapped_at': timestamp(), 'simulation': True}
        self.db.execute('INSERT INTO success_locks VALUES (?,?,?,?,?,?)',
                        (attempt['attempt_id'], run['registration_id'], run['workspace_epoch'],
                         run['source_revision'], run['source_sha256'], canonical(lock)))
        self.event(run, attempt['request_id'], 'DUMMY_SUCCESS_LOCK_SNAPPED', attempt['attempt_id'], lock)
        return lock

    def block_attempt(self, attempt, code):
        if self.db.execute('SELECT 1 FROM success_locks WHERE attempt_id=?', (attempt['attempt_id'],)).fetchone():
            return  # A retained successful lock is immutable, including on late callbacks.
        self.db.execute("UPDATE attempts SET state='BLOCKED',outcome='UNKNOWN',error_code=? WHERE attempt_id=?", (code, attempt['attempt_id']))
        self.db.execute("UPDATE requests SET request_state='BLOCKED' WHERE request_id=?", (attempt['request_id'],))
        run = self.db.execute('SELECT * FROM runs WHERE registration_id=?', (attempt['registration_id'],)).fetchone()
        if (run and run['workspace_epoch'] == attempt['workspace_epoch'] and
                run['source_revision'] == attempt['source_revision'] and run['source_sha256'] == attempt['source_sha256']):
            self.db.execute("UPDATE runs SET state='DUMMY_BLOCKED' WHERE registration_id=?", (run['registration_id'],))
            run = self.db.execute('SELECT * FROM runs WHERE registration_id=?', (run['registration_id'],)).fetchone()
            self.db.execute('UPDATE requests SET snapshot_json=? WHERE request_id=?', (canonical(self.snapshot(run)), attempt['request_id']))
            self.event(run, attempt['request_id'], 'DUMMY_ATTEMPT_BLOCKED', attempt['attempt_id'], {'error_code': code})

    def call_compiler(self, attempt):
        body = {'attempt_id': attempt['attempt_id'], 'source_utf8': attempt['source_utf8'],
                'source_sha256': attempt['source_sha256'],
                'expected_final_sha256': 'sha256:' + self.fixture['final_source_sha256']}
        request = urllib.request.Request(self.compiler_url, data=canonical(body).encode('utf-8'), method='POST',
                                         headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + self.compiler_token})
        try:
            with self.opener.open(request, timeout=10) as response:
                if response.status != 200:
                    return None, 'COMPILER_TRANSPORT'
                raw = response.read(MAX_BODY + 1)
            if len(raw) > MAX_BODY:
                return None, 'INVALID_COMPILER_RESPONSE'
            result = decode(raw)
            if (not isinstance(result, dict) or result.get('attempt_id') != attempt['attempt_id'] or
                    result.get('source_sha256') != attempt['source_sha256'] or
                    result.get('simulation') is not True or result.get('lean_executed') is not False or
                    not isinstance(result.get('outcome'), str) or
                    result.get('outcome') not in {'PASS', 'FAIL'}):
                return None, 'INVALID_COMPILER_RESPONSE'
            results = result.get('compiler_results')
            if not isinstance(results, dict) or set(results) != set(COMPILERS):
                return None, 'INVALID_COMPILER_RESPONSE'
            for name in COMPILERS:
                item = results[name]
                if (not isinstance(item, dict) or set(item) != {'attempt_id', 'source_sha256', 'outcome'} or
                        item['attempt_id'] != attempt['attempt_id'] or
                        item['source_sha256'] != attempt['source_sha256'] or
                        not isinstance(item['outcome'], str) or
                        item['outcome'] not in {'PASS', 'FAIL'}):
                    return None, 'INVALID_COMPILER_RESPONSE'
            expected_outcome = 'PASS' if all(results[name]['outcome'] == 'PASS' for name in COMPILERS) else 'FAIL'
            if result['outcome'] != expected_outcome:
                return None, 'INVALID_COMPILER_RESPONSE'
            for key in ['compiler_1_tail', 'compiler_2_tail']:
                tail = result.get(key)
                if (not isinstance(tail, list) or len(tail) > 15 or
                        any(not isinstance(line, str) or len(line) > 2000 or '\n' in line or '\r' in line for line in tail)):
                    return None, 'INVALID_COMPILER_RESPONSE'
            return result, None
        except (APIError, OSError, ValueError, urllib.error.URLError):
            return None, 'COMPILER_UNAVAILABLE_OR_INVALID'

    def enqueue_artifact(self, run, attempt, result, success_lock):
        # Called inside the same transaction as the simulated terminal event.
        # This is a JSON evidence/source artifact, never a compiled Lean binary.
        payload = {
            'schema': 'dummy-compiler-artifact-v1', 'target_id': 'CASE016',
            'registration_id': run['registration_id'], 'workspace_epoch': run['workspace_epoch'],
            'source_revision': run['source_revision'], 'source_sha256': run['source_sha256'],
            'attempt_id': attempt['attempt_id'], 'source_utf8': run['source_utf8'],
            'compiler_1_tail': result['compiler_1_tail'], 'compiler_2_tail': result['compiler_2_tail'],
            'compiler_results': result['compiler_results'], 'success_lock': success_lock,
            **FLAGS}
        payload_json = canonical(payload)
        payload_bytes = payload_json.encode('utf-8')
        object_sha = hashlib.sha256(payload_bytes).hexdigest()
        manifest = {
            'schema': 'binary-artifact-manifest-v1', 'classification': 'DUMMY',
            'object_sha256': object_sha, 'size_bytes': len(payload_bytes), 'media_type': 'application/json',
            'metadata': {
                'kind': 'DUMMY_SUCCESS_SNAPSHOT', 'target_id': 'CASE016',
                'registration_id': run['registration_id'], 'workspace_epoch': run['workspace_epoch'],
                'source_revision': run['source_revision'], 'source_sha256': run['source_sha256'],
                'attempt_id': attempt['attempt_id'], 'fixture_sha256': self.fixture_sha}}
        manifest_json = canonical(manifest)
        artifact_id = hashlib.sha256(manifest_json.encode('utf-8')).hexdigest()
        self.db.execute('INSERT INTO artifact_outbox VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                        (attempt['attempt_id'], attempt['request_id'], run['registration_id'],
                         run['workspace_epoch'], run['source_revision'], payload_json, manifest_json,
                         object_sha, artifact_id, None, 'PENDING', 0, 0, None, timestamp(), None))
        self.archive_wake.set()

    def artifact_status(self, job):
        return {'state': job['state'], 'object_sha256': job['object_sha256'],
                'artifact_id': job['artifact_id'], 'attempt_id': job['attempt_id'],
                'classification': 'DUMMY', 'size_bytes': len(job['payload_json'].encode('utf-8')),
                'retry_count': job['retry_count'], 'error_code': job['error_code'],
                'certified': False, 'eligible_for_supply': False}

    def enqueue_publication(self, artifact):
        # Called only in the same transaction as verified artifact STORED. A
        # registration without an explicit Testboke destination cannot publish.
        registration = self.db.execute('SELECT * FROM publication_registrations WHERE registration_id=?',
                                       (artifact['registration_id'],)).fetchone()
        if not registration:
            return
        if self.db.execute('SELECT 1 FROM publication_outbox WHERE publication_id=?',
                           (artifact['attempt_id'],)).fetchone():
            return
        attempt = self.db.execute('SELECT * FROM attempts WHERE attempt_id=?', (artifact['attempt_id'],)).fetchone()
        lock_row = self.db.execute('SELECT lock_json FROM success_locks WHERE attempt_id=?',
                                  (artifact['attempt_id'],)).fetchone()
        if not attempt or not lock_row or attempt['state'] != 'FINISHED' or attempt['outcome'] != 'PASS':
            raise ValueError('Publication requires the retained successful attempt and lock')
        lock = json.loads(lock_row['lock_json'])
        if (lock.get('state') != 'SNAPPED' or any(lock.get(key) != attempt[key] for key in
                ['registration_id', 'workspace_epoch', 'source_revision', 'source_sha256', 'attempt_id']) or
                any(artifact[key] != attempt[key] for key in
                    ['registration_id', 'workspace_epoch', 'source_revision', 'attempt_id']) or
                sha(attempt['source_utf8']) != lock['source_sha256']):
            raise ValueError('Publication source and lock bindings do not match')
        created_at = timestamp()
        payload = {'schema': 'testboke-publication-job-v1',
                   **json.loads(registration['destination_json']),
                   **{key: attempt[key] for key in ['registration_id', 'workspace_epoch', 'source_revision',
                                                   'attempt_id', 'source_sha256', 'source_utf8']},
                   'leaner': json.loads(registration['leaner_json']),
                   'success_lock': lock, 'compiler_results': lock['compiler_results'],
                   'artifact': {'artifact_id': artifact['expected_artifact_id'],
                                'object_sha256': artifact['object_sha256'],
                                'size_bytes': len(artifact['payload_json'].encode('utf-8')),
                                'manifest': json.loads(artifact['manifest_json'])},
                   'created_at': created_at}
        encoded = canonical(payload)
        checksum = sha(encoded)
        self.db.execute('''INSERT INTO publication_outbox
          (publication_id,request_id,registration_id,workspace_epoch,source_revision,payload_sha256,
           payload_json,state,retry_count,next_retry_at,error_code,receipt_json,created_at,published_at)
          VALUES (?,?,?,?,?,?,?,'PENDING',0,0,NULL,NULL,?,NULL)''',
          (attempt['attempt_id'], attempt['request_id'], attempt['registration_id'], attempt['workspace_epoch'],
           attempt['source_revision'], checksum, encoded, created_at))
        self.event(attempt, attempt['request_id'], 'DUMMY_PUBLICATION_QUEUED', attempt['attempt_id'],
                   {'publication_id': attempt['attempt_id'], 'payload_sha256': checksum,
                    'repository': payload['repository'], 'branch': payload['branch']})

    def next_publication(self):
        # Read-only observation. The external single publisher owns execution;
        # deterministic create-only commits make crash/retry safe without leases.
        with self.lock:
            job = self.db.execute('''SELECT p.* FROM publication_outbox p
              JOIN artifact_outbox a ON a.attempt_id=p.publication_id
              WHERE p.state='PENDING' AND p.next_retry_at<=? AND a.state='STORED'
              ORDER BY p.rowid LIMIT 1''', (time.time(),)).fetchone()
            if not job:
                return {'job': None}
            if sha(job['payload_json']) != job['payload_sha256']:
                raise ValueError('Publication payload digest mismatch')
            return {'job': {'publication_id': job['publication_id'], 'payload_sha256': job['payload_sha256'],
                            'payload': json.loads(job['payload_json'])}}

    def publication_result(self, body):
        fields(body, {'publication_id', 'payload_sha256', 'state', 'receipt', 'error_code'})
        if (not identifier(body['publication_id']) or not digest(body['payload_sha256']) or
                not isinstance(body['state'], str) or body['state'] not in {'PUBLISHED', 'PENDING', 'BLOCKED'}):
            reject(400, 'INVALID_REQUEST', 'Invalid publication result shape.')
        with self.lock, self.db:
            job = self.db.execute('SELECT * FROM publication_outbox WHERE publication_id=?',
                                  (body['publication_id'],)).fetchone()
            if not job:
                reject(404, 'PUBLICATION_NOT_FOUND', 'No queued publication matches this result.')
            if body['payload_sha256'] != job['payload_sha256'] or sha(job['payload_json']) != job['payload_sha256']:
                reject(409, 'PUBLICATION_BINDING_MISMATCH', 'The result must bind the exact immutable publication job.')
            payload = json.loads(job['payload_json'])
            if body['state'] == 'PUBLISHED':
                receipt = body['receipt']
                expected_fields = {'repository', 'branch', 'base_commit', 'commit_sha', 'tree_sha',
                                   'source_sha256', 'artifact_id', 'readback_verified'}
                if (not isinstance(receipt, dict) or set(receipt) != expected_fields or
                        body['error_code'] is not None or receipt.get('readback_verified') is not True or
                        not git_sha(receipt.get('commit_sha')) or not git_sha(receipt.get('tree_sha')) or
                        receipt['commit_sha'] == payload['base_commit'] or
                        any(receipt.get(key) != payload[key] for key in
                            ['repository', 'branch', 'base_commit', 'source_sha256']) or
                        receipt.get('artifact_id') != payload['artifact']['artifact_id']):
                    reject(409, 'PUBLICATION_RECEIPT_MISMATCH', 'The publisher receipt does not match the frozen job.')
            else:
                errors = ({'PUBLISHER_RETRY', 'BASE_UNAVAILABLE'} if body['state'] == 'PENDING' else
                          {'BRANCH_COLLISION', 'PUBLICATION_BINDING_MISMATCH', 'ARTIFACT_INVALID'})
                if (body['receipt'] is not None or not isinstance(body['error_code'], str) or
                        body['error_code'] not in errors):
                    reject(400, 'INVALID_REQUEST', 'Invalid publication obstruction code.')
            if job['state'] in {'PUBLISHED', 'BLOCKED'}:
                identical = (body['state'] == job['state'] and body['error_code'] == job['error_code'] and
                             canonical(body['receipt']) == (job['receipt_json'] or 'null'))
                if not identical:
                    reject(409, 'PUBLICATION_ALREADY_TERMINAL', 'A terminal publication receipt is immutable.')
                return {'publication_id': job['publication_id'], 'state': job['state'],
                        'receipt': json.loads(job['receipt_json']) if job['receipt_json'] else None}
            if body['state'] == 'PUBLISHED':
                self.db.execute("UPDATE publication_outbox SET state='PUBLISHED',receipt_json=?,error_code=NULL,published_at=? WHERE publication_id=?",
                                (canonical(body['receipt']), timestamp(), job['publication_id']))
                self.event(job, job['request_id'], 'DUMMY_GITHUB_TEST_PUBLISHED', job['publication_id'],
                           {'publication_id': job['publication_id'], 'payload_sha256': job['payload_sha256'],
                            'receipt': body['receipt'], 'proof_verified': False, 'lean_executed': False})
            elif body['state'] == 'BLOCKED':
                self.db.execute("UPDATE publication_outbox SET state='BLOCKED',error_code=? WHERE publication_id=?",
                                (body['error_code'], job['publication_id']))
                self.event(job, job['request_id'], 'DUMMY_PUBLICATION_BLOCKED', job['publication_id'],
                           {'publication_id': job['publication_id'], 'error_code': body['error_code']})
            else:
                delay = min(30, 2 ** min(job['retry_count'] + 1, 5))
                self.db.execute('UPDATE publication_outbox SET retry_count=retry_count+1,next_retry_at=?,error_code=? WHERE publication_id=?',
                                (time.time() + delay, body['error_code'], job['publication_id']))
            return {'publication_id': job['publication_id'], 'state': body['state'], 'receipt': body['receipt']}

    def store_request(self, method, path, body=None, media_type=None, limit=65536):
        headers = {'Authorization': 'Bearer ' + self.store_token}
        if media_type:
            headers['Content-Type'] = media_type
        request = urllib.request.Request(self.store_url + path, data=body, method=method, headers=headers)
        with self.opener.open(request, timeout=8) as response:
            status = response.status
            raw = response.read(limit + 1)
        if len(raw) > limit:
            raise ValueError('Oversized store response')
        return status, raw

    def archive(self, job):
        raw = job['payload_json'].encode('utf-8')
        manifest_raw = job['manifest_json'].encode('utf-8')
        if (hashlib.sha256(raw).hexdigest() != job['object_sha256'] or
                hashlib.sha256(manifest_raw).hexdigest() != job['expected_artifact_id']):
            return 'ARCHIVE_LOCAL_DIGEST_MISMATCH'
        try:
            status, response = self.store_request('PUT', '/v1/objects/' + job['object_sha256'],
                                                  raw, 'application/octet-stream')
            value = decode(response)
            if (status not in {200, 201} or not isinstance(value, dict) or
                    value.get('sha256') != job['object_sha256'] or
                    type(value.get('size_bytes')) is not int or value['size_bytes'] != len(raw) or
                    value.get('certified') is not False or value.get('eligible_for_supply') is not False):
                return 'ARCHIVE_OBJECT_RESPONSE_MISMATCH'
            status, response = self.store_request('POST', '/v1/artifacts', manifest_raw, 'application/json')
            value = decode(response)
            if status not in {200, 201} or not self.matches_manifest(value, job):
                return 'ARCHIVE_MANIFEST_RESPONSE_MISMATCH'
            # Read back both immutable identities before acknowledging persistence.
            status, retrieved = self.store_request('GET', '/v1/objects/' + job['object_sha256'], limit=len(raw))
            if (status != 200 or len(retrieved) != len(raw) or
                    hashlib.sha256(retrieved).hexdigest() != job['object_sha256']):
                return 'ARCHIVE_OBJECT_READBACK_MISMATCH'
            status, response = self.store_request('GET', '/v1/artifacts/' + job['expected_artifact_id'])
            if status != 200 or not self.matches_manifest(decode(response), job):
                return 'ARCHIVE_MANIFEST_READBACK_MISMATCH'
            return None
        except (APIError, OSError, ValueError, TypeError, urllib.error.URLError):
            return 'STORE_UNAVAILABLE_OR_INVALID'

    @staticmethod
    def matches_manifest(value, job):
        return (isinstance(value, dict) and value.get('artifact_id') == job['expected_artifact_id'] and
                value.get('certified') is False and value.get('eligible_for_supply') is False and
                canonical(value.get('manifest')) == job['manifest_json'])

    def archive_loop(self):
        while True:
            job = None
            try:
                with self.lock, self.db:
                    job = self.db.execute("SELECT * FROM artifact_outbox WHERE state='PENDING' AND next_retry_at<=? ORDER BY rowid LIMIT 1", (time.time(),)).fetchone()
                    if job:
                        self.db.execute("UPDATE artifact_outbox SET state='STORING',retry_count=retry_count+1 WHERE attempt_id=?", (job['attempt_id'],))
                        job = self.db.execute('SELECT * FROM artifact_outbox WHERE attempt_id=?', (job['attempt_id'],)).fetchone()
                if not job:
                    self.archive_wake.wait(0.25)
                    self.archive_wake.clear()
                    continue
                obstruction = self.archive(job)
                with self.lock, self.db:
                    current = self.db.execute('SELECT * FROM artifact_outbox WHERE attempt_id=?', (job['attempt_id'],)).fetchone()
                    if current['state'] != 'STORING':
                        continue
                    if obstruction:
                        delay = min(5, 0.5 * 2 ** min(current['retry_count'], 4))
                        self.db.execute("UPDATE artifact_outbox SET state='PENDING',next_retry_at=?,error_code=? WHERE attempt_id=?",
                                        (time.time() + delay, obstruction, job['attempt_id']))
                        continue
                    self.db.execute("UPDATE artifact_outbox SET state='STORED',artifact_id=expected_artifact_id,error_code=NULL,stored_at=? WHERE attempt_id=?",
                                    (timestamp(), job['attempt_id']))
                    # Use the job's original epoch, even if another target is now active.
                    self.event(job, job['request_id'], 'DUMMY_ARTIFACT_STORED', job['attempt_id'],
                               {'object_sha256': job['object_sha256'], 'artifact_id': job['expected_artifact_id'],
                                'classification': 'DUMMY', 'certified': False, 'eligible_for_supply': False})
                    self.enqueue_publication(job)
            except Exception:
                # Preserve pending work and never print source, credentials or upstream bodies.
                if job:
                    try:
                        with self.lock, self.db:
                            self.db.execute("UPDATE artifact_outbox SET state='PENDING',next_retry_at=?,error_code='ARCHIVE_INTERNAL_ERROR' WHERE attempt_id=? AND state='STORING'",
                                            (time.time() + 5, job['attempt_id']))
                    except Exception:
                        print('DUMMY_ARCHIVE_STATE_UNAVAILABLE', flush=True)
                        return
                else:
                    print('DUMMY_ARCHIVE_QUEUE_UNAVAILABLE', flush=True)
                    return
                time.sleep(0.25)

    def work_loop(self):
        while True:
            attempt = None
            try:
                with self.lock, self.db:
                    attempt = self.db.execute("SELECT * FROM attempts WHERE state='QUEUED' ORDER BY rowid LIMIT 1").fetchone()
                    if attempt:
                        run = self.db.execute('SELECT * FROM runs WHERE registration_id=?', (attempt['registration_id'],)).fetchone()
                        active = self.active()
                        if (not run or not active or active['registration_id'] != attempt['registration_id'] or
                                run['state'] != 'DUMMY_ACTIVE' or run['workspace_epoch'] != attempt['workspace_epoch'] or
                                run['source_revision'] != attempt['source_revision'] or run['source_sha256'] != attempt['source_sha256']):
                            self.block_attempt(attempt, 'STALE_ATTEMPT')
                            attempt = None
                        else:
                            self.db.execute("UPDATE attempts SET state='RUNNING' WHERE attempt_id=?", (attempt['attempt_id'],))
                            self.db.execute("UPDATE requests SET request_state='RUNNING' WHERE request_id=?", (attempt['request_id'],))
                            self.event(run, attempt['request_id'], 'DUMMY_ATTEMPT_STARTED', attempt['attempt_id'])
                if not attempt:
                    self.wake.wait(0.25)
                    self.wake.clear()
                    continue
                result, obstruction = self.call_compiler(attempt)
                with self.lock, self.db:
                    current = self.db.execute('SELECT * FROM attempts WHERE attempt_id=?', (attempt['attempt_id'],)).fetchone()
                    run = self.db.execute('SELECT * FROM runs WHERE registration_id=?', (attempt['registration_id'],)).fetchone()
                    active = self.active()
                    if (not current or not run or not active or active['registration_id'] != attempt['registration_id'] or
                            current['state'] != 'RUNNING' or run['state'] != 'DUMMY_ACTIVE' or
                            run['workspace_epoch'] != attempt['workspace_epoch'] or
                            run['source_revision'] != attempt['source_revision'] or run['source_sha256'] != attempt['source_sha256']):
                        self.block_attempt(attempt, 'STALE_ATTEMPT_RESULT')
                        continue
                    if obstruction:
                        self.block_attempt(attempt, obstruction)
                        continue
                    self.db.execute("UPDATE attempts SET state='FINISHED',outcome=?,compiler_1_tail=?,compiler_2_tail=? WHERE attempt_id=?",
                                    (result['outcome'], canonical(result['compiler_1_tail']), canonical(result['compiler_2_tail']), attempt['attempt_id']))
                    self.db.execute('INSERT INTO attempt_compiler_results VALUES (?,?)',
                                    (attempt['attempt_id'], canonical(result['compiler_results'])))
                    self.db.execute("UPDATE requests SET request_state='FINISHED' WHERE request_id=?", (attempt['request_id'],))
                    self.event(run, attempt['request_id'], 'DUMMY_ATTEMPT_FINISHED', attempt['attempt_id'],
                               {'outcome': result['outcome'], 'compiler_results': result['compiler_results']})
                    if all(result['compiler_results'][name]['outcome'] == 'PASS' for name in COMPILERS):
                        if (run['submission_index'] == 12 and run['source_sha256'] == 'sha256:' + self.fixture['final_source_sha256']):
                            success_lock = self.snap_success_lock(run, attempt, result)
                            self.db.execute("UPDATE runs SET state='DUMMY_COMPLETE',terminal_event=? WHERE registration_id=?", (TERMINAL, run['registration_id']))
                            self.event(run, attempt['request_id'], TERMINAL, attempt['attempt_id'],
                                       {'source_sha256': run['source_sha256'], 'source_revision': run['source_revision'],
                                        'success_lock': success_lock, **FLAGS})
                            self.enqueue_artifact(run, attempt, result, success_lock)
                        else:
                            self.db.execute("UPDATE runs SET state='DUMMY_BLOCKED' WHERE registration_id=?", (run['registration_id'],))
                            self.db.execute("UPDATE requests SET request_state='BLOCKED' WHERE request_id=?", (attempt['request_id'],))
                            self.event(run, attempt['request_id'], 'DUMMY_UNEXPECTED_EARLY_PASS', attempt['attempt_id'])
                    run = self.db.execute('SELECT * FROM runs WHERE registration_id=?', (attempt['registration_id'],)).fetchone()
                    self.db.execute('UPDATE requests SET snapshot_json=? WHERE request_id=?', (canonical(self.snapshot(run)), attempt['request_id']))
            except Exception:
                # Do not print requests, credentials, source or arbitrary upstream errors.
                print('DUMMY_QUEUE_INTERNAL_ERROR', flush=True)
                if attempt:
                    try:
                        with self.lock, self.db:
                            self.block_attempt(attempt, 'QUEUE_INTERNAL_ERROR')
                    except Exception:
                        print('DUMMY_QUEUE_STATE_UNAVAILABLE', flush=True)
                        return
                time.sleep(0.25)


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    server_version = 'DummyLabAPI/1'
    sys_version = ''

    def log_message(self, *_):
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(15)

    @property
    def lab(self):
        return self.server.lab

    def send_json(self, status, value):
        raw = canonical(value).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(raw)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Connection', 'close')
        self.end_headers()
        self.close_connection = True
        try:
            self.wfile.write(raw)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def authenticate(self, publisher=False):
        values = self.headers.get_all('Authorization', [])
        token = self.lab.publisher_token if publisher else self.lab.api_token
        expected = 'Bearer ' + (token or '')
        if not token or len(values) != 1 or not hmac.compare_digest(values[0].encode('utf-8'), expected.encode('ascii')):
            reject(401, 'UNAUTHENTICATED', 'A valid scoped dummy API bearer token is required.')

    def body(self):
        if self.headers.get_all('Transfer-Encoding'):
            reject(400, 'INVALID_REQUEST', 'Transfer encoding is unsupported.')
        sizes = self.headers.get_all('Content-Length', [])
        if len(sizes) != 1 or not re.fullmatch(r'[0-9]{1,10}', sizes[0]):
            reject(400, 'INVALID_REQUEST', 'Exactly one bounded Content-Length is required.')
        size = int(sizes[0])
        if not 1 <= size <= MAX_BODY:
            reject(413, 'PAYLOAD_TOO_LARGE', 'The request must fit the 1 MiB limit.')
        types = self.headers.get_all('Content-Type', [])
        if len(types) != 1 or types[0].split(';', 1)[0].strip().lower() != 'application/json':
            reject(415, 'UNSUPPORTED_MEDIA', 'Content-Type application/json is required.')
        raw = self.rfile.read(size)
        if len(raw) != size:
            reject(400, 'INVALID_REQUEST', 'Incomplete request body.')
        return decode(raw)

    def dispatch(self, method):
        try:
            if method == 'GET' and self.path == '/healthz':
                archive_alive = self.lab.archive_worker.is_alive()
                alive = self.lab.worker.is_alive() and archive_alive
                self.send_json(200 if alive else 503, {'status': 'ok' if alive else 'blocked',
                                                     'service': 'dummy-api', 'worker_alive': alive,
                                                     'archive_worker_alive': archive_alive, **FLAGS})
                return
            if self.path.startswith('/internal/publications/'):
                self.authenticate(publisher=True)
                if method == 'GET' and self.path == '/internal/publications/next':
                    self.send_json(200, self.lab.next_publication())
                elif method == 'POST' and self.path == '/internal/publications/result':
                    self.send_json(200, self.lab.publication_result(self.body()))
                else:
                    reject(404, 'NOT_FOUND', 'Unknown internal publication route.')
                return
            self.authenticate()
            routes = {'/api/v1/reset_target': 'RESET_TARGET', '/api/v1/feed': 'FEED',
                      '/api/v1/reset_local': 'RESET_LOCAL', '/api/v1/supply_identity': 'SUPPLY_IDENTITY'}
            if method == 'POST' and self.path in routes:
                status, result = self.lab.mutate(routes[self.path], self.body())
                self.send_json(status, result)
            elif method == 'GET' and self.path.startswith('/api/v1/status/'):
                self.send_json(200, self.lab.status(self.path[len('/api/v1/status/'):]))
            else:
                reject(404, 'NOT_FOUND', 'Unknown dummy API route.')
        except APIError as error:
            self.send_json(error.status, {'wire_version': WIRE, 'error': {'code': error.code, 'message': error.message}, **FLAGS})
        except (TimeoutError, OSError):
            self.close_connection = True
        except Exception:
            self.send_json(503, {'wire_version': WIRE, 'error': {'code': 'API_UNAVAILABLE',
                                                               'message': 'The dummy API could not reconcile this request; retry the same request ID.'}, **FLAGS})

    def do_GET(self):
        self.dispatch('GET')

    def do_POST(self):
        self.dispatch('POST')


class Server(ThreadingHTTPServer):
    daemon_threads = True


def main():
    lab = Lab()
    bind = os.environ.get('API_BIND', '0.0.0.0')
    port = int(os.environ.get('API_PORT', '8080'))
    server = Server((bind, port), Handler)
    server.lab = lab
    print('DUMMY_API_STARTED: simulation only; no Lean, certificates or binary publication', flush=True)
    server.serve_forever(poll_interval=0.25)


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""Netcup-only HTTP regression for optional FEED metadata; no Lean or deployed service access."""
import argparse
import copy
import json
import os
import re
import secrets
import socket
import subprocess
import tempfile
import threading
import urllib.error
import urllib.request
import uuid
from contextlib import contextmanager
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import api
from shared import WIRE, canonical, object_sha, sha

HOST = 'v2202607376101477840'
OMITTED = object()
LEGACY = [{'id': 'M' + str(index), 'goal': 'Optional reasoning note ' + str(index)}
          for index in range(1, 4)]
BINDING_FIELDS = {'registration_id', 'lease_id', 'lease_generation', 'workspace_epoch',
                  'attempt_id', 'source_revision', 'source_sha256', 'target_type_sha256',
                  'environment_sha256', 'dependency_lock_sha256', 'worker_instance_id',
                  'container_identity'}
REAL_WORK_LOOP = api.Manager.work_loop


class StopIsolatedWorker(BaseException):
    """Stop after one intercepted compiler transport failure, without a real compiler."""


class Checks:
    def __init__(self):
        self.rows = []

    def check(self, name, value):
        self.rows.append({'check': name, 'passed': bool(value)})
        if not value:
            raise AssertionError(name)


def write_json(path, value):
    path.write_bytes(canonical(value))


def synthetic_fixture():
    baseline = ''.join('-- contract baseline ' + str(line) + '\n' for line in range(25))
    batches = []
    for revision in range(1, 13):
        source = ''.join('-- contract revision ' + str(revision) + ' line ' + str(line) + '\n'
                         for line in range(25))
        batches.append({'line_start_1based': 1, 'replacement_utf8': source,
                        'replacement_sha256': sha(source)[7:],
                        'expected_after_source_sha256': sha(source)[7:]})
    return {'source_case': 'CASE016', 'source_path': api.SOURCE_PATH, 'batch_lines': 25,
            'baseline_utf8': baseline, 'baseline_sha256': sha(baseline)[7:], 'batches': batches}


@contextmanager
def isolated_api(root, provider):
    root.mkdir()
    tokens = {name: secrets.token_hex(32) for name in ['api', 'compiler', 'publisher']}
    for name, value in tokens.items():
        path = root / (name + '.token')
        path.write_text(value)
        path.chmod(0o600)
    dependency_lock = {'schema': 'contract-test-double-dependency-lock-v1', 'members': []}
    environment = {'schema': 'test02-environment-v1', 'ready': True,
        'worker_instance_id': 'test03-worker-01', 'dependency_lock_sha256': object_sha(dependency_lock),
        'target_type_sha256': sha('contract-test-double-target-type'),
        'allowed_axioms': ['propext', 'Classical.choice', 'Quot.sound']}
    environment['environment_sha256'] = object_sha(environment)
    policy = {'schema': 'test03-execution-policy-v1', 'repository': api.REPOSITORY,
        'run_id': 'TEST03-RUN-20990101-01', 'base_branch': 'Test_branches_01',
        'worker_id': 'test03-worker-01', 'execution_enabled': True,
        'base_commit': '1' * 40, 'provider_commit': provider}
    fixture = synthetic_fixture()
    for name, value in [('environment.json', environment), ('dependency-lock.json', dependency_lock),
                        ('policy.json', policy), ('fixture.json', fixture),
                        ('provenance.json', {'uses_test_doubles': True})]:
        write_json(root / name, value)
    (root / 'LICENSE.mathlib').write_text('Synthetic contract fixture; no proof or binary.\n')
    settings = {'API_TOKEN_FILE': str(root / 'api.token'),
        'COMPILER_TOKEN_FILE': str(root / 'compiler.token'),
        'PUBLISHER_TOKEN_FILE': str(root / 'publisher.token'),
        'TEST03_SLOT': '01', 'TEST03_RUN_ID': policy['run_id'],
        'POLICY_PATH': str(root / 'policy.json'), 'ENVIRONMENT_PATH': str(root / 'environment.json'),
        'DEP_LOCK_PATH': str(root / 'dependency-lock.json'), 'FIXTURE_PATH': str(root / 'fixture.json'),
        'LICENSE_PATH': str(root / 'LICENSE.mathlib'), 'PROVENANCE_PATH': str(root / 'provenance.json'),
        'STATE_PATH': str(root / 'api.sqlite'), 'COMPILER_URL': 'http://127.0.0.1:1'}

    def compiler_health(manager):
        return {**manager.environment, 'container_identity': 'contract-test-double-compiler'}

    # No compilation thread or compiler transport is used. The real HTTP handler,
    # request transaction, registration, source CAS and idempotency code all run.
    with patch.dict(os.environ, settings), patch.object(api.Manager, 'compiler_health', compiler_health), \
            patch.object(api.Manager, 'work_loop', lambda manager: None):
        manager = api.Manager()
        server = ThreadingHTTPServer(('127.0.0.1', 0), api.Handler)
        server.manager = manager
        thread = threading.Thread(target=server.serve_forever, kwargs={'poll_interval': 0.05}, daemon=True)
        thread.start()
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

        def post(path, body, publisher=False, authenticated=True):
            headers = {'Content-Type': 'application/json'}
            if authenticated:
                headers['Authorization'] = 'Bearer ' + tokens['publisher' if publisher else 'api']
            request = urllib.request.Request('http://127.0.0.1:' + str(server.server_port) + path,
                                             data=canonical(body), method='POST', headers=headers)
            try:
                response = opener.open(request, timeout=5)
            except urllib.error.HTTPError as error:
                response = error
            with response:
                return response.status, json.loads(response.read())

        try:
            yield manager, post, policy, fixture
        finally:
            server.shutdown()
            thread.join(timeout=5)
            server.server_close()
            manager.worker.join(timeout=5)
            manager.db.close()


def register(post, policy, check):
    request = {'wire_version': WIRE, 'request_id': str(uuid.uuid4()), 'target_id': 'CASE016',
        'mode': 'REAL_LEAN_TEST', 'leaner': {'prompt_id': 'contract-test-prompt'},
        'publication': {key: policy[key] for key in ['repository', 'base_branch', 'base_commit']},
        'autonomy': {'no_poll_seconds': 360, 'deadline_seconds': 600, 'recovery_deadline_seconds': 180}}
    status, result = post('/api/v1/reset_target', request)
    check('registration_accepted', status == 202 and result.get('state') == 'REGISTERING')
    reservation = {'registration_id': result['registration_id'], 'state': 'RESERVED',
        'base_commit': policy['base_commit'], 'branch': result['publication']['branch'],
        'remote_base_present': True, 'branch_absent': True, 'error_code': None}
    status, armed = post('/internal/reservations/result', reservation, publisher=True)
    check('isolated_registration_armed', status == 200 and armed.get('state') == 'ARMED')
    return result['registration_id']


def feed_body(manager, fixture, registration, revision, metadata=OMITTED):
    current = manager.active()
    batch = fixture['batches'][revision - 1]
    body = {'wire_version': WIRE, 'request_id': str(uuid.uuid4()), 'registration_id': registration,
        'workspace_epoch': 1, 'source_revision': current['current_revision'],
        'source_sha256': current['source_sha256'], 'submission_index': revision,
        'patch': {'path': api.SOURCE_PATH, 'start_line': batch['line_start_1based'], 'line_count': 25,
                  'replacement_utf8': batch['replacement_utf8'],
                  'replacement_sha256': 'sha256:' + batch['replacement_sha256'],
                  'expected_result_sha256': 'sha256:' + batch['expected_after_source_sha256']}}
    if metadata is not OMITTED:
        body['microgoals'] = copy.deepcopy(metadata)
    return body


def scenario(root, provider, name, metadata, checks):
    def check(label, value):
        checks.check(name + ':' + label, value)

    with isolated_api(root / name, provider) as (manager, post, policy, fixture):
        registration = register(post, policy, check)
        body = feed_body(manager, fixture, registration, 1, metadata)
        status, denied = post('/api/v1/feed', body, authenticated=False)
        check('authentication_preserved', status == 401 and
              denied.get('error', {}).get('code') == 'AUTHENTICATION_REQUIRED')
        status, accepted = post('/api/v1/feed', body)
        check('feed_accepted', status == 202 and accepted.get('state') == 'QUEUED')
        check('request_hash_preserved', accepted.get('request_sha256') == object_sha(body))
        attempt = manager.db.execute('SELECT * FROM attempts').fetchone()
        binding = json.loads(attempt['binding_json'])
        check('compiler_binding_excludes_metadata', set(binding) == BINDING_FIELDS and
              binding['source_sha256'] == sha(fixture['batches'][0]['replacement_utf8']))
        check('source_transition_matches_patch', manager.active()['current_revision'] == 1 and
              manager.active()['source_utf8'] == fixture['batches'][0]['replacement_utf8'])
        check('metadata_does_not_snap_lock', manager.active()['state'] == 'ARMED' and
              attempt['state'] == 'QUEUED' and attempt['outcome'] == 'UNKNOWN' and
              attempt['result_json'] is None and attempt['lock_json'] is None and
              manager.db.execute('SELECT COUNT(*) FROM finalizations').fetchone()[0] == 0)
        status, replay = post('/api/v1/feed', body)
        check('exact_retry_replays', status == 202 and replay == accepted)
        altered = copy.deepcopy(body)
        altered['microgoals'] = {'changed_client_metadata': True}
        status, conflict = post('/api/v1/feed', altered)
        check('changed_request_idempotency_conflict', status == 409 and
              conflict.get('error', {}).get('code') == 'IDEMPOTENCY_CONFLICT')
        check('retries_do_not_duplicate_attempt', manager.db.execute('SELECT COUNT(*) FROM attempts').fetchone()[0] == 1)
        # Execute one real worker iteration with a failing transport double.
        # Inspect the actual outbound body without contacting any compiler.
        compiler_requests = []

        class UnavailableCompiler:
            def open(self, request, timeout):
                compiler_requests.append(api.decode(request.data))
                raise urllib.error.URLError('isolated transport double')

        original_finalize = manager.finalize_compilation

        def finalize_and_stop(*args, **kwargs):
            original_finalize(*args, **kwargs)
            raise StopIsolatedWorker()

        with patch.object(manager, 'opener', UnavailableCompiler()), \
                patch.object(manager, 'finalize_compilation', finalize_and_stop):
            try:
                REAL_WORK_LOOP(manager)
            except StopIsolatedWorker:
                pass
        check('compiler_transport_excludes_metadata', compiler_requests == [{
            'schema': 'test02-compile-request-v1', 'binding': binding,
            'source_utf8': fixture['batches'][0]['replacement_utf8']}])
        blocked = manager.db.execute('SELECT * FROM attempts').fetchone()
        check('unavailable_compiler_cannot_snap', blocked['state'] == 'BLOCKED' and
              blocked['outcome'] == 'UNKNOWN' and blocked['lock_json'] is None and
              manager.active()['state'] == 'ARMED')
        second = feed_body(manager, fixture, registration, 2)
        stale_cases = [('stale_source_revision', 'source_revision', 0, 'STALE_SOURCE'),
                       ('stale_source_digest', 'source_sha256', sha('wrong source'), 'STALE_SOURCE'),
                       ('stale_workspace_epoch', 'workspace_epoch', 2, 'STALE_FENCE'),
                       ('stale_registration', 'registration_id', str(uuid.uuid4()), 'STALE_FENCE')]
        for label, key, value, expected_error in stale_cases:
            invalid = copy.deepcopy(second)
            invalid['request_id'] = str(uuid.uuid4())
            invalid[key] = value
            status, rejected = post('/api/v1/feed', invalid)
            check(label, status == 409 and rejected.get('error', {}).get('code') == expected_error)
        bad_patch = copy.deepcopy(second)
        bad_patch['request_id'] = str(uuid.uuid4())
        bad_patch['patch']['replacement_sha256'] = sha('wrong replacement')
        status, rejected = post('/api/v1/feed', bad_patch)
        check('patch_digest_protection_preserved', status == 422 and
              rejected.get('error', {}).get('code') == 'FIXTURE_PATCH_MISMATCH')
        check('rejections_preserve_source_and_attempt_count', manager.active()['current_revision'] == 1 and
              manager.db.execute('SELECT COUNT(*) FROM attempts').fetchone()[0] == 1)
        status, next_accepted = post('/api/v1/feed', second)
        check('next_source_cas_without_metadata_accepted', status == 202 and
              next_accepted.get('source_revision') == 2 and manager.active()['current_revision'] == 2)
        check('no_success_lock_events', manager.db.execute(
            "SELECT COUNT(*) FROM events WHERE event='SUCCESS_LOCK_SNAPPED'").fetchone()[0] == 0)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--provider', required=True)
    args = parser.parse_args()
    report = {'schema': 'feed-contract-regression-v1', 'source_revision': args.provider, 'status': 'FAIL',
        'checks': 0, 'checks_passed': 0, 'lean_executed': False, 'runtime_changed': False,
        'isolated_state': True, 'uses_test_doubles': True, 'deployed_api_contacted': False}
    checks = Checks()
    try:
        checks.check('authorized_netcuptest_host', socket.gethostname().split('.')[0] == HOST and os.geteuid() == 0)
        checks.check('exact_provider_pin_format', re.fullmatch('[0-9a-f]{40}', args.provider) is not None)
        repository = Path(__file__).resolve().parents[3]
        observed = subprocess.check_output(['git', '-C', str(repository), 'rev-parse', 'HEAD'], text=True).strip()
        checks.check('exact_provider_checkout', observed == args.provider)
        variants = [('omitted', OMITTED), ('legacy_three', LEGACY), ('empty', []),
                    ('single', LEGACY[:1]), ('four', LEGACY + [{'id': 'extra', 'goal': 'Optional'}]),
                    ('opaque_metadata', {'reasoning_note': 'Client-only optional metadata'})]
        with tempfile.TemporaryDirectory(prefix='test03-feed-contract-') as temporary:
            for name, metadata in variants:
                scenario(Path(temporary), args.provider, name, metadata, checks)
        report.update(status='PASS', scenarios=[name for name, _ in variants],
                      microgoals_optional=True, legacy_metadata_accepted=True,
                      source_cas_enforced=True, idempotency_enforced=True)
    except Exception as error:
        report['failure_type'] = type(error).__name__
        if checks.rows and not checks.rows[-1]['passed']:
            report['failed_check'] = checks.rows[-1]['check']
    report['checks'] = len(checks.rows)
    report['checks_passed'] = sum(row['passed'] for row in checks.rows)
    print('FEED_CONTRACT_REGRESSION=' + canonical(report).decode(), flush=True)
    return 0 if report['status'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())

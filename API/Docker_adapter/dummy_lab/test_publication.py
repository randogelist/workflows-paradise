#!/usr/bin/env python3
"""Test the API publication protocol on isolated Netcup state, without GitHub.

The compiler and binary store are real local test processes. Publisher completion
receipts are deliberately simulated; this harness never opens a remote Git URL,
creates a branch or claims that its mock commit was published.
"""
import copy
import datetime
import hashlib
import json
import os
import pwd
import secrets
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path


HERE = Path(__file__).resolve().parent
WIRE = 'system-joint-dummy-api-v1'
MAX_RESPONSE = 2 * 1024 * 1024
QUEUED_EVENT = 'DUMMY_PUBLICATION_QUEUED'
PUBLISHED_EVENT = 'DUMMY_GITHUB_TEST_PUBLISHED'
BLOCKED_EVENT = 'DUMMY_PUBLICATION_BLOCKED'
POLICY = {'schema': 'testboke-publication-policy-v1', 'enabled': True,
          'repository': 'randogelist/Testboke', 'base_branch': 'main',
          'base_commit': '1' * 40, 'provider_commit': '2' * 40}


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':')).encode('utf-8')


def sha(raw):
    return 'sha256:' + hashlib.sha256(raw).hexdigest()


class CheckFailure(Exception):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class Harness:
    def __init__(self, report):
        self.report = report
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())

    def check(self, name, passed):
        self.report['checks'].append({'check': name, 'passed': bool(passed)})
        if not passed:
            raise CheckFailure(name)

    def raw(self, origin, token, method, path, body=None):
        headers = {}
        if token is not None:
            headers['Authorization'] = 'Bearer ' + token
        if body is not None:
            headers['Content-Type'] = 'application/json'
        request = urllib.request.Request(origin + path,
            data=canonical(body) if body is not None else None, headers=headers, method=method)
        try:
            response = self.opener.open(request, timeout=3)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            raw = response.read(MAX_RESPONSE + 1)
            if len(raw) > MAX_RESPONSE:
                raise CheckFailure('bounded_http_response')
            return response.status, raw

    def http(self, origin, token, method, path, body=None):
        status, raw = self.raw(origin, token, method, path, body)
        return status, json.loads(raw)

    def ready(self, origin, process, service):
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise CheckFailure('isolated_' + service.replace('-', '_') + '_startup')
            try:
                code, value = self.http(origin, None, 'GET', '/healthz')
                if code == 200 and value.get('status') == 'ok' and value.get('service') == service:
                    return
            except (OSError, ValueError, urllib.error.URLError):
                pass
            time.sleep(0.05)
        raise CheckFailure('isolated_' + service.replace('-', '_') + '_health_deadline')

    def status(self, origin, token, request_id):
        code, value = self.http(origin, token, 'GET', '/api/v1/status/' + request_id)
        if code != 200:
            raise CheckFailure('isolated_status_http')
        return value

    def finished(self, origin, token, request_id):
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            value = self.status(origin, token, request_id)
            if isinstance(value.get('attempt'), dict) and value['attempt'].get('state') in {'FINISHED', 'BLOCKED'}:
                return value
            time.sleep(0.02)
        raise CheckFailure('isolated_attempt_deadline')

    def next_job(self, origin, token):
        code, value = self.http(origin, token, 'GET', '/internal/publications/next')
        if code != 200 or not isinstance(value, dict) or set(value) != {'job'}:
            raise CheckFailure('internal_job_response_shape')
        return value['job']

    def wait_job(self, origin, token, timeout=15):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            job = self.next_job(origin, token)
            if job is not None:
                return job
            time.sleep(0.05)
        raise CheckFailure('publication_job_deadline')

    def wait_stored(self, origin, token, request_id):
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            status = self.status(origin, token, request_id)
            if isinstance(status.get('artifact'), dict) and status['artifact'].get('state') == 'STORED':
                return status
            time.sleep(0.05)
        raise CheckFailure('artifact_storage_deadline')


def free_port():
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        return listener.getsockname()[1]


def stop(process):
    if process is not None and process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=3)


def feed_request(fixture, registration, batch, prefix):
    return {'wire_version': WIRE, 'request_id': prefix + '-feed-' + str(batch['sequence']),
            'registration_id': registration['registration_id'],
            'workspace_epoch': registration['workspace_epoch'],
            'source_revision': batch['sequence'] - 1,
            'source_sha256': 'sha256:' + batch['expected_before_source_sha256'],
            'submission_index': batch['sequence'],
            'patch': {'path': fixture['source_path'], 'start_line': batch['line_start_1based'],
                      'line_count': 25, 'replacement_utf8': batch['replacement_utf8'],
                      'replacement_sha256': 'sha256:' + batch['replacement_sha256'],
                      'expected_result_sha256': 'sha256:' + batch['expected_after_source_sha256']},
            'microgoals': [{'id': 'M1', 'goal': 'Submit the bound fixture patch.'},
                          {'id': 'M2', 'goal': 'Observe both compiler checks.'},
                          {'id': 'M3', 'goal': 'Observe publication state without triggering it.'}]}


def registration_request(prefix, publication=True):
    body = {'wire_version': WIRE, 'request_id': prefix + '-register',
            'target_id': 'CASE016', 'mode': 'DUMMY'}
    if publication:
        body['leaner'] = {'prompt_id': 'gpt-' + prefix}
        body['publication'] = {key: POLICY[key] for key in ['repository', 'base_branch', 'base_commit']}
    return body


def count_events(status, event):
    return sum(item.get('event') == event for item in status.get('events', []))


def callback(job, state='PUBLISHED', error=None):
    payload = job['payload']
    receipt = None
    if state == 'PUBLISHED':
        receipt = {'repository': payload['repository'], 'branch': payload['branch'],
                   'base_commit': payload['base_commit'], 'commit_sha': 'b' * 40,
                   'tree_sha': 'c' * 40, 'source_sha256': payload['source_sha256'],
                   'artifact_id': payload['artifact']['artifact_id'], 'readback_verified': True}
    return {'publication_id': job['publication_id'], 'payload_sha256': job['payload_sha256'],
            'state': state, 'receipt': receipt, 'error_code': error}


def run(harness, fixture, fixture_path):
    processes = []
    with tempfile.TemporaryDirectory(prefix='spinal-publication-test-') as temporary:
        root = Path(temporary)
        tokens = {name: secrets.token_hex(32) for name in ['api', 'compiler', 'publisher', 'store_write', 'store_read']}
        for name, token in tokens.items():
            path = root / (name + '.token')
            path.write_text(token + '\n')
            path.chmod(0o600)
        policy = root / 'policy.json'
        policy.write_bytes(canonical(POLICY))
        policy.chmod(0o600)
        ports = set()
        while len(ports) < 3:
            ports.add(free_port())
        api_port, compiler_port, store_port = sorted(ports)
        origin = 'http://127.0.0.1:' + str(api_port)
        store_origin = 'http://127.0.0.1:' + str(store_port)
        compiler_origin = 'http://127.0.0.1:' + str(compiler_port)
        env = os.environ.copy()
        env.update(API_BIND='127.0.0.1', API_PORT=str(api_port),
                   COMPILER_BIND='127.0.0.1', COMPILER_PORT=str(compiler_port),
                   COMPILER_URL=compiler_origin + '/compile', DUMMY_COMPILE_DELAY_SECONDS='0.01',
                   API_TOKEN_FILE=str(root/'api.token'), COMPILER_TOKEN_FILE=str(root/'compiler.token'),
                   STORE_BIND='127.0.0.1', STORE_PORT=str(store_port), STORE_DATA_DIR=str(root/'store'),
                   STORE_URL=store_origin, STORE_WRITE_TOKEN_FILE=str(root/'store_write.token'),
                   STORE_READ_TOKEN_FILE=str(root/'store_read.token'),
                   PUBLISHER_TOKEN_FILE=str(root/'publisher.token'), TESTBOKE_POLICY_FILE=str(policy),
                   FIXTURE_PATH=str(fixture_path), STATE_PATH=str(root/'lab.sqlite'),
                   PYTHONDONTWRITEBYTECODE='1')
        with (root/'private-service.log').open('wb') as log:
            def start(script, endpoint, service):
                process = subprocess.Popen([sys.executable, str(HERE/script)], env=env, stdout=log, stderr=log)
                processes.append(process)
                harness.ready(endpoint, process, service)
                return process

            def register(prefix, publication=True):
                body = registration_request(prefix, publication)
                code, value = harness.http(origin, tokens['api'], 'POST', '/api/v1/reset_target', body)
                harness.check(prefix + '_registered', code == 201 and value.get('state') == 'DUMMY_ARMED')
                return body, value

            def submit_fixture(prefix, registration, check_empty=True):
                for batch in fixture['batches']:
                    body = feed_request(fixture, registration, batch, prefix)
                    code, accepted = harness.http(origin, tokens['api'], 'POST', '/api/v1/feed', body)
                    harness.check(prefix + '_accepted_' + str(batch['sequence']), code == 202)
                    status = harness.finished(origin, tokens['api'], body['request_id'])
                    expected = 'PASS' if batch['sequence'] == 12 else 'FAIL'
                    harness.check(prefix + '_compiler_outcome_' + str(batch['sequence']),
                                  status['attempt'].get('outcome') == expected)
                    if batch['sequence'] < 12 and check_empty:
                        harness.check(prefix + '_no_job_before_dual_pass_' + str(batch['sequence']),
                                      harness.next_job(origin, tokens['publisher']) is None and
                                      status.get('success_lock', {}).get('state') == 'OPEN' and
                                      status.get('github_published') is False)
                return body, accepted, status

            try:
                store = start('binary_store.py', store_origin, 'binary-store')
                start('compiler.py', compiler_origin, 'dummy-compiler')
                api = start('api.py', origin, 'dummy-api')

                for credential, name in [(None, 'unauthenticated'), (tokens['api'], 'worker_token')]:
                    code, _ = harness.http(origin, credential, 'GET', '/internal/publications/next')
                    harness.check(name + '_cannot_read_internal_jobs', code == 401)
                    code, _ = harness.http(origin, credential, 'POST', '/internal/publications/result', {})
                    harness.check(name + '_cannot_complete_internal_jobs', code == 401)
                code, _ = harness.http(origin, tokens['publisher'], 'POST', '/api/v1/reset_target',
                                       registration_request('publisher-as-worker'))
                harness.check('publisher_token_cannot_register_worker', code == 401)

                for field, wrong in [('repository', 'randogelist/not-authorized'),
                                     ('base_branch', 'wrong-branch'), ('base_commit', '3' * 40)]:
                    body = registration_request('wrong-' + field)
                    body['publication'][field] = wrong
                    code, value = harness.http(origin, tokens['api'], 'POST', '/api/v1/reset_target', body)
                    harness.check('reject_wrong_' + field,
                                  code == 409 and value.get('error', {}).get('code') == 'PUBLICATION_POLICY_MISMATCH')
                harness.check('no_job_after_registration_rejections', harness.next_job(origin, tokens['publisher']) is None)

                register_body, registration = register('success')
                destination = registration.get('publication', {})
                identity = registration.get('leaner', {})
                harness.check('registration_freezes_destination',
                              destination.get('repository') == POLICY['repository'] and
                              destination.get('base_branch') == 'main' and
                              destination.get('base_commit') == POLICY['base_commit'] and
                              destination.get('branch') == 'test/case016-' + registration['registration_id'] and
                              destination.get('provider_commit') == POLICY['provider_commit'])
                harness.check('registration_binds_prompt_and_worker',
                              identity.get('prompt_id') == 'gpt-success' and
                              identity.get('worker_id') == 'netcup-dummy-compiler-pair-v1' and
                              isinstance(identity.get('identity'), dict) and
                              identity.get('registration_binding_sha256') == sha(canonical(identity['identity'])) and
                              identity['identity'].get('registration_id') == registration['registration_id'])
                code, replay = harness.http(origin, tokens['api'], 'POST', '/api/v1/reset_target', register_body)
                harness.check('registration_replay_is_identical', code == 201 and replay == registration)
                stop(store)
                final_body, accepted, status = submit_fixture('success', registration)
                lock = copy.deepcopy(status.get('success_lock'))
                harness.check('final_dual_pass_snaps_without_publishing',
                              lock.get('state') == 'SNAPPED' and
                              all(item.get('outcome') == 'PASS' for item in lock.get('compiler_results', {}).values()) and
                              status.get('publication', {}).get('state') == 'WAITING_ARTIFACT' and
                              status.get('github_published') is False)
                for number in range(3):
                    status = harness.status(origin, tokens['api'], final_body['request_id'])
                    harness.check('store_outage_prevents_publication_' + str(number),
                                  status.get('artifact', {}).get('state') != 'STORED' and
                                  harness.next_job(origin, tokens['publisher']) is None and
                                  count_events(status, QUEUED_EVENT) == 0)
                stop(api)
                api = start('api.py', origin, 'dummy-api')
                status = harness.status(origin, tokens['api'], final_body['request_id'])
                harness.check('restart_preserves_waiting_artifact_gate',
                              status.get('success_lock') == lock and
                              status.get('publication', {}).get('state') == 'WAITING_ARTIFACT' and
                              harness.next_job(origin, tokens['publisher']) is None)
                store = start('binary_store.py', store_origin, 'binary-store')
                job = harness.wait_job(origin, tokens['publisher'])
                status = harness.wait_stored(origin, tokens['api'], final_body['request_id'])
                payload = job['payload']
                harness.check('publication_job_has_canonical_digest',
                              job['payload_sha256'] == sha(canonical(payload)) and
                              job['publication_id'] == accepted['attempt_id'])
                harness.check('publication_job_keeps_frozen_registration',
                              all(payload.get(name) == destination.get(name) for name in
                                  ['repository', 'base_branch', 'base_commit', 'branch', 'provider_commit']) and
                              payload.get('registration_id') == registration['registration_id'] and
                              payload.get('leaner') == identity)
                harness.check('publication_job_binds_exact_lock_source_and_artifact',
                              payload.get('success_lock') == lock and
                              payload.get('compiler_results') == lock['compiler_results'] and
                              payload.get('attempt_id') == accepted['attempt_id'] and
                              payload.get('source_sha256') == sha(payload['source_utf8'].encode('utf-8')) and
                              payload.get('source_sha256') == 'sha256:' + fixture['final_source_sha256'] and
                              payload.get('artifact', {}).get('artifact_id') == status['artifact']['artifact_id'])
                artifact = payload['artifact']
                code, raw = harness.raw(store_origin, tokens['store_read'], 'GET',
                                        '/v1/objects/' + artifact['object_sha256'])
                stored = json.loads(raw)
                harness.check('publication_uses_stored_verified_snapshot',
                              code == 200 and len(raw) == artifact['size_bytes'] and
                              hashlib.sha256(raw).hexdigest() == artifact['object_sha256'] and
                              hashlib.sha256(canonical(artifact['manifest'])).hexdigest() == artifact['artifact_id'] and
                              stored.get('success_lock') == lock and stored.get('source_utf8') == payload['source_utf8'])
                stored_events = [event['sequence'] for event in status['events'] if event['event'] == 'DUMMY_ARTIFACT_STORED']
                queued_events = [event['sequence'] for event in status['events'] if event['event'] == QUEUED_EVENT]
                harness.check('storage_precedes_one_publication_job',
                              len(stored_events) == len(queued_events) == 1 and stored_events[0] < queued_events[0])
                harness.check('internal_get_is_read_only_and_stable',
                              harness.next_job(origin, tokens['publisher']) == job and
                              harness.next_job(origin, tokens['publisher']) == job)
                success = callback(job)
                bad_digest = copy.deepcopy(success)
                bad_digest['payload_sha256'] = 'sha256:' + '0' * 64
                code, value = harness.http(origin, tokens['publisher'], 'POST', '/internal/publications/result', bad_digest)
                harness.check('reject_callback_wrong_digest',
                              code == 409 and value.get('error', {}).get('code') == 'PUBLICATION_BINDING_MISMATCH')
                bad_branch = copy.deepcopy(success)
                bad_branch['receipt']['branch'] = 'test/case016-wrong'
                code, value = harness.http(origin, tokens['publisher'], 'POST', '/internal/publications/result', bad_branch)
                harness.check('reject_callback_wrong_branch',
                              code == 409 and value.get('error', {}).get('code') == 'PUBLICATION_RECEIPT_MISMATCH')
                status = harness.status(origin, tokens['api'], final_body['request_id'])
                harness.check('invalid_callbacks_do_not_publish',
                              status.get('publication', {}).get('state') == 'PENDING' and
                              status.get('github_published') is False and count_events(status, PUBLISHED_EVENT) == 0)
                code, _ = harness.http(origin, tokens['publisher'], 'POST', '/internal/publications/result',
                                        callback(job, 'PENDING', 'PUBLISHER_RETRY'))
                harness.check('transient_failure_retains_immutable_job',
                              code == 200 and harness.wait_job(origin, tokens['publisher']) == job)
                code, completion = harness.http(origin, tokens['publisher'], 'POST', '/internal/publications/result', success)
                harness.check('simulated_completion_accepted', code == 200)
                status = harness.status(origin, tokens['api'], final_body['request_id'])
                publication = copy.deepcopy(status.get('publication'))
                harness.check('published_status_retains_exact_receipt',
                              publication.get('state') == 'PUBLISHED' and publication.get('receipt') == success['receipt'] and
                              publication.get('payload_sha256') == job['payload_sha256'] and
                              status.get('github_published') is True and count_events(status, PUBLISHED_EVENT) == 1)
                harness.check('published_state_does_not_promote_proof',
                              status.get('simulation') is True and status.get('proof_verified') is False and
                              status.get('lean_executed') is False and status.get('binary_published') is False)
                code, replay = harness.http(origin, tokens['publisher'], 'POST', '/internal/publications/result', success)
                harness.check('completion_replay_is_identical', code == 200 and replay == completion)
                conflict = copy.deepcopy(success)
                conflict['receipt']['commit_sha'] = 'd' * 40
                code, value = harness.http(origin, tokens['publisher'], 'POST', '/internal/publications/result', conflict)
                harness.check('terminal_completion_cannot_change',
                              code == 409 and value.get('error', {}).get('code') == 'PUBLICATION_ALREADY_TERMINAL')
                for number in range(3):
                    status = harness.status(origin, tokens['api'], final_body['request_id'])
                    harness.check('status_cannot_republish_' + str(number),
                                  status.get('publication') == publication and count_events(status, PUBLISHED_EVENT) == 1 and
                                  harness.next_job(origin, tokens['publisher']) is None)
                earlier = harness.status(origin, tokens['api'], 'success-feed-1')
                harness.check('historical_failed_attempt_not_promoted',
                              earlier.get('github_published') is False and
                              (earlier.get('publication') or {}).get('state') != 'PUBLISHED' and
                              earlier.get('success_lock', {}).get('state') == 'OPEN')
                code, replay = harness.http(origin, tokens['api'], 'POST', '/api/v1/feed', final_body)
                harness.check('final_feed_replay_cannot_publish_twice', code == 202 and replay == accepted)
                stop(api)
                api = start('api.py', origin, 'dummy-api')
                status = harness.status(origin, tokens['api'], final_body['request_id'])
                harness.check('restart_retains_published_receipt_once',
                              status.get('publication') == publication and status.get('success_lock') == lock and
                              status.get('github_published') is True and count_events(status, PUBLISHED_EVENT) == 1 and
                              harness.next_job(origin, tokens['publisher']) is None)
                harness.report['scenarios'].append({'scenario': 'opt_in_success_and_retry', 'passed': True,
                    'completion_callback_simulated': True, 'remote_publication_verified': False})

                _, registration = register('collision')
                final_body, _, _ = submit_fixture('collision', registration)
                collision_job = harness.wait_job(origin, tokens['publisher'])
                blocked = callback(collision_job, 'BLOCKED', 'BRANCH_COLLISION')
                code, response = harness.http(origin, tokens['publisher'], 'POST', '/internal/publications/result', blocked)
                harness.check('collision_blocks_publication', code == 200)
                code, replay = harness.http(origin, tokens['publisher'], 'POST', '/internal/publications/result', blocked)
                status = harness.status(origin, tokens['api'], final_body['request_id'])
                harness.check('collision_is_terminal_and_idempotent',
                              code == 200 and replay == response and
                              status.get('publication', {}).get('state') == 'BLOCKED' and
                              status.get('publication', {}).get('error_code') == 'BRANCH_COLLISION' and
                              status.get('github_published') is False and count_events(status, BLOCKED_EVENT) == 1 and
                              count_events(status, PUBLISHED_EVENT) == 0 and harness.next_job(origin, tokens['publisher']) is None)
                code, _ = harness.http(origin, tokens['publisher'], 'POST', '/internal/publications/result', callback(collision_job))
                harness.check('collision_cannot_be_overridden_by_later_success', code == 409)
                harness.report['scenarios'].append({'scenario': 'collision_callback', 'passed': True,
                    'completion_callback_simulated': True, 'remote_publication_verified': False})

                _, registration = register('optout', publication=False)
                final_body, _, _ = submit_fixture('optout', registration)
                status = harness.wait_stored(origin, tokens['api'], final_body['request_id'])
                harness.check('optout_still_locks_and_archives',
                              status.get('success_lock', {}).get('state') == 'SNAPPED' and
                              status.get('artifact', {}).get('state') == 'STORED')
                harness.check('optout_never_queues_publication',
                              status.get('publication') is None and status.get('github_published') is False and
                              count_events(status, QUEUED_EVENT) == 0 and harness.next_job(origin, tokens['publisher']) is None)
                harness.report['scenarios'].append({'scenario': 'no_publication_opt_in', 'passed': True,
                    'completion_callback_simulated': False, 'remote_publication_verified': False})
            finally:
                for process in reversed(processes):
                    stop(process)


def main():
    if (socket.gethostname().split('.')[0] != 'v2202607376101477840' or
            (os.getuid() != 0 and pwd.getpwuid(os.getuid()).pw_name != 'spinal-runner')):
        raise SystemExit('PUBLICATION_TEST_REFUSED: authorized Netcup operator required')
    report = {'schema': 'dummy-publication-protocol-test-v1', 'status': 'RUNNING', 'started_at': now(),
              'checks': [], 'scenarios': [], 'simulation': True, 'lean_executed': False,
              'proof_verified': False, 'real_success_snap': False, 'github_published': False,
              'remote_publication_verified': False, 'completion_callbacks_simulated': True,
              'persistent_lab_state_changed': False,
              'execution_environment': 'NETCUP_ISOLATED_HTTP_PUBLICATION_PROTOCOL_TEST',
              'scope': 'Real isolated API/compiler/store; simulated publisher callbacks; no GitHub access or writes.'}
    harness = Harness(report)
    try:
        fixture_path = HERE/'fixture.json'
        if not fixture_path.is_file():
            fixture_path = HERE.parents[1]/'spec/testbase/test01-mixed-feed/fixture.json'
        fixture = json.loads(fixture_path.read_text())
        harness.check('fixture_twelve_batches', len(fixture.get('batches', [])) == 12)
        run(harness, fixture, fixture_path)
        report['status'] = 'PASS'
    except CheckFailure as error:
        report['status'] = 'FAIL'
        report['failure'] = {'kind': 'CHECK_FAILED', 'check': str(error)}
    except Exception as error:
        report['status'] = 'FAIL'
        report['failure'] = {'kind': 'HARNESS_OBSTRUCTION', 'exception_type': type(error).__name__}
    report['finished_at'] = now()
    report['checks_passed'] = sum(check['passed'] for check in report['checks'])
    destination = os.environ.get('PUBLICATION_REPORT_PATH')
    if destination:
        try:
            Path(destination).write_text(json.dumps(report, indent=2) + '\n')
        except OSError:
            report['status'] = 'FAIL'
            report['failure'] = {'kind': 'REPORT_WRITE_FAILED'}
    print('PUBLICATION_TEST_REPORT=' + json.dumps(report, sort_keys=True))
    return 0 if report['status'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())

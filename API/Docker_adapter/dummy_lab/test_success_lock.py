#!/usr/bin/env python3
"""Exercise the real API success gate against controlled HTTP compiler receipts.

Run only on the authorized Netcup host. Every case uses private temporary API
state and credentials; no live lab endpoint, database or token is accessed.
The injected compiler responses test protocol gating, not Lean correctness.
"""
import datetime
import hashlib
import hmac
import json
import os
import pwd
import secrets
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


HERE = Path(__file__).resolve().parent
WIRE = 'system-joint-dummy-api-v1'
TERMINAL = 'DUMMY_SUCCESS_SNAP_SIMULATED'
LOCK_EVENT = 'DUMMY_SUCCESS_LOCK_SNAPPED'
MAX_RESPONSE = 2 * 1024 * 1024
CASES = [
    ('both_fail', 'FINISHED', 'FAIL'),
    ('first_only', 'FINISHED', 'FAIL'),
    ('second_only', 'FINISHED', 'FAIL'),
    ('missing_second', 'BLOCKED', 'UNKNOWN'),
    ('stale_second_source', 'BLOCKED', 'UNKNOWN'),
    ('stale_second_attempt', 'BLOCKED', 'UNKNOWN'),
    ('unknown_second', 'BLOCKED', 'UNKNOWN'),
    ('inconsistent_aggregate_pass', 'BLOCKED', 'UNKNOWN'),
    ('inconsistent_aggregate_fail', 'BLOCKED', 'UNKNOWN'),
    ('early_dual_pass', 'FINISHED', 'PASS'),
    ('both_pass', 'FINISHED', 'PASS'),
]


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def digest(text):
    return 'sha256:' + hashlib.sha256(text.encode('utf-8')).hexdigest()


def raw_json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':')).encode('utf-8')


class CheckFailure(Exception):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class ControlledCompiler(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, case, token, final_hash):
        self.case = case
        self.compiler_token = token
        self.final_hash = final_hash
        self.compiler_calls = 0
        self.guard = threading.Lock()
        super().__init__(('127.0.0.1', 0), ControlledHandler)

    def response_for(self, request):
        with self.guard:
            self.compiler_calls += 1
        final = request['source_sha256'] == self.final_hash
        case = self.case if final else ('both_pass' if self.case == 'early_dual_pass' else 'both_fail')
        first, second = {
            'both_fail': ('FAIL', 'FAIL'),
            'first_only': ('PASS', 'FAIL'),
            'second_only': ('FAIL', 'PASS'),
            'inconsistent_aggregate_pass': ('PASS', 'FAIL'),
        }.get(case, ('PASS', 'PASS'))
        results = {name: {'attempt_id': request['attempt_id'],
                          'source_sha256': request['source_sha256'], 'outcome': outcome}
                   for name, outcome in [('compiler_1', first), ('compiler_2', second)]}
        aggregate = 'PASS' if first == second == 'PASS' else 'FAIL'
        if case == 'missing_second':
            del results['compiler_2']
        elif case == 'stale_second_source':
            results['compiler_2']['source_sha256'] = 'sha256:' + '0' * 64
        elif case == 'stale_second_attempt':
            results['compiler_2']['attempt_id'] = 'different-compiler-attempt'
        elif case == 'unknown_second':
            results['compiler_2']['outcome'] = 'UNKNOWN'
        elif case == 'inconsistent_aggregate_pass':
            aggregate = 'PASS'
        elif case == 'inconsistent_aggregate_fail':
            aggregate = 'FAIL'
        return {'attempt_id': request['attempt_id'], 'source_sha256': request['source_sha256'],
                'outcome': aggregate, 'compiler_results': results,
                'compiler_1_tail': ['SIMULATED gate-test compiler1: ' + first],
                'compiler_2_tail': ['SIMULATED gate-test compiler2: ' + second],
                'simulation': True, 'lean_executed': False}


class ControlledHandler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.0'

    def log_message(self, *_):
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(3)

    def send_json(self, code, value):
        raw = raw_json(value)
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(raw)))
        self.send_header('Connection', 'close')
        self.end_headers()
        self.close_connection = True
        try:
            self.wfile.write(raw)
        except OSError:
            pass

    def do_POST(self):
        if self.path != '/compile':
            self.send_json(503, {'error': {'code': 'CONTROLLED_STORAGE_OUTAGE'}})
            return
        supplied = self.headers.get('Authorization', '')
        if not hmac.compare_digest(supplied, 'Bearer ' + self.server.compiler_token):
            self.send_json(401, {'error': {'code': 'UNAUTHENTICATED'}})
            return
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 1 <= size <= 1024 * 1024:
                raise ValueError('body size')
            request = json.loads(self.rfile.read(size))
            if (not isinstance(request, dict) or not isinstance(request.get('source_utf8'), str) or
                    request.get('source_sha256') != digest(request['source_utf8']) or
                    request.get('expected_final_sha256') != self.server.final_hash):
                raise ValueError('request binding')
            self.send_json(200, self.server.response_for(request))
        except (ValueError, KeyError, OSError):
            self.send_json(400, {'error': {'code': 'CONTROLLED_REQUEST_REJECTED'}})

    def do_PUT(self):
        # Successful gate tests leave the real API's outbox pending. The harness
        # inspects durable queue creation without invoking the live artifact store.
        self.send_json(503, {'error': {'code': 'CONTROLLED_STORAGE_OUTAGE'}})

    def do_GET(self):
        self.send_json(503, {'error': {'code': 'CONTROLLED_STORAGE_OUTAGE'}})


class Harness:
    def __init__(self, report):
        self.report = report
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())

    def check(self, name, condition):
        self.report['checks'].append({'check': name, 'passed': bool(condition)})
        if not condition:
            raise CheckFailure(name)

    def http(self, origin, token, method, path, body=None):
        headers = {'Authorization': 'Bearer ' + token}
        if body is not None:
            headers['Content-Type'] = 'application/json'
        request = urllib.request.Request(origin + path, data=raw_json(body) if body is not None else None,
                                         headers=headers, method=method)
        try:
            response = self.opener.open(request, timeout=3)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            raw = response.read(MAX_RESPONSE + 1)
            if len(raw) > MAX_RESPONSE:
                raise CheckFailure('bounded_api_response')
            return response.status, json.loads(raw)

    def ready(self, origin, token, process):
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise CheckFailure('isolated_api_startup')
            try:
                code, value = self.http(origin, token, 'GET', '/healthz')
                if code == 200 and value.get('service') == 'dummy-api' and value.get('worker_alive') is True:
                    return
            except (OSError, ValueError, urllib.error.URLError):
                pass
            time.sleep(0.05)
        raise CheckFailure('isolated_api_health_deadline')

    def finished(self, origin, token, request_id):
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            code, value = self.http(origin, token, 'GET', '/api/v1/status/' + request_id)
            if code != 200:
                raise CheckFailure('isolated_status_http')
            if value.get('attempt', {}).get('state') in {'FINISHED', 'BLOCKED'}:
                return value
            time.sleep(0.02)
        raise CheckFailure('isolated_attempt_deadline')


def stop(process):
    if process is not None and process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=3)


def free_port():
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        return listener.getsockname()[1]


def database_evidence(path):
    with sqlite3.connect('file:' + str(path) + '?mode=ro', uri=True, timeout=3) as db:
        db.execute('BEGIN')
        counts = {name: db.execute('SELECT COUNT(*) FROM ' + name).fetchone()[0]
                  for name in ['success_locks', 'artifact_outbox']}
        counts['lock_events'] = db.execute('SELECT COUNT(*) FROM events WHERE event=?', (LOCK_EVENT,)).fetchone()[0]
        counts['terminal_events'] = db.execute('SELECT COUNT(*) FROM events WHERE event=?', (TERMINAL,)).fetchone()[0]
        lock = db.execute('SELECT lock_json FROM success_locks').fetchone()
        payload = db.execute('SELECT payload_json FROM artifact_outbox').fetchone()
        return {'counts': counts, 'lock': json.loads(lock[0]) if lock else None,
                'payload': json.loads(payload[0]) if payload else None}


def feed_request(fixture, registration, batch, case):
    return {'wire_version': WIRE, 'request_id': case + '-feed-' + str(batch['sequence']),
            'registration_id': registration['registration_id'], 'workspace_epoch': registration['workspace_epoch'],
            'source_revision': batch['sequence'] - 1,
            'source_sha256': 'sha256:' + batch['expected_before_source_sha256'],
            'submission_index': batch['sequence'],
            'patch': {'path': fixture['source_path'], 'start_line': batch['line_start_1based'],
                      'line_count': 25, 'replacement_utf8': batch['replacement_utf8'],
                      'replacement_sha256': 'sha256:' + batch['replacement_sha256'],
                      'expected_result_sha256': 'sha256:' + batch['expected_after_source_sha256']},
            'microgoals': [{'id': 'M1', 'goal': 'Exercise compiler1 result binding.'},
                          {'id': 'M2', 'goal': 'Exercise compiler2 result binding.'},
                          {'id': 'M3', 'goal': 'Observe the joint success lock.'}]}


def run_case(harness, fixture, fixture_path, case, expected_state, expected_outcome):
    api = None
    compiler = None
    thread = None
    with tempfile.TemporaryDirectory(prefix='spinal-success-lock-') as temporary:
        root = Path(temporary)
        tokens = {name: secrets.token_hex(32) for name in ['api', 'compiler', 'store']}
        for name, token in tokens.items():
            path = root / (name + '.token')
            path.write_text(token + '\n')
            path.chmod(0o600)
        compiler = ControlledCompiler(case, tokens['compiler'], 'sha256:' + fixture['final_source_sha256'])
        thread = threading.Thread(target=compiler.serve_forever, kwargs={'poll_interval': 0.05}, daemon=True)
        thread.start()
        api_port = free_port()
        origin = 'http://127.0.0.1:' + str(api_port)
        controlled_origin = 'http://127.0.0.1:' + str(compiler.server_port)
        env = os.environ.copy()
        env.update(API_BIND='127.0.0.1', API_PORT=str(api_port), API_TOKEN_FILE=str(root/'api.token'),
                   COMPILER_TOKEN_FILE=str(root/'compiler.token'), COMPILER_URL=controlled_origin + '/compile',
                   STORE_WRITE_TOKEN_FILE=str(root/'store.token'), STORE_URL=controlled_origin,
                   FIXTURE_PATH=str(fixture_path), STATE_PATH=str(root/'state.sqlite'),
                   PYTHONDONTWRITEBYTECODE='1')
        with (root/'private-service.log').open('wb') as log:
            def start_api():
                process = subprocess.Popen([sys.executable, str(HERE/'api.py')], env=env, stdout=log, stderr=log)
                try:
                    harness.ready(origin, tokens['api'], process)
                    return process
                except BaseException:
                    stop(process)
                    raise

            try:
                api = start_api()
                register = {'wire_version': WIRE, 'request_id': case + '-register',
                            'target_id': 'CASE016', 'mode': 'DUMMY'}
                code, registration = harness.http(origin, tokens['api'], 'POST', '/api/v1/reset_target', register)
                harness.check(case + '_registered', code == 201 and registration.get('state') == 'DUMMY_ARMED')
                for batch in fixture['batches']:
                    body = feed_request(fixture, registration, batch, case)
                    code, accepted = harness.http(origin, tokens['api'], 'POST', '/api/v1/feed', body)
                    harness.check(case + '_accepted_' + str(batch['sequence']), code == 202)
                    status = harness.finished(origin, tokens['api'], body['request_id'])
                    if case == 'early_dual_pass':
                        break
                    if batch['sequence'] < 12:
                        harness.check(case + '_preliminary_open_' + str(batch['sequence']),
                                      status['attempt']['outcome'] == 'FAIL' and
                                      status.get('success_lock', {}).get('state') == 'OPEN')
                attempt = status['attempt']
                harness.check(case + '_final_attempt', attempt.get('state') == expected_state and
                              attempt.get('outcome') == expected_outcome)
                harness.check(case + '_simulation_only', status.get('simulation') is True and
                              status.get('lean_executed') is False and status.get('proof_verified') is False)
                if expected_state == 'FINISHED':
                    results = attempt.get('compiler_results', {})
                    expected_pair = {'both_fail': ['FAIL', 'FAIL'], 'first_only': ['PASS', 'FAIL'],
                                     'second_only': ['FAIL', 'PASS']}.get(case, ['PASS', 'PASS'])
                    harness.check(case + '_retained_compiler_pair',
                                  set(results) == {'compiler_1', 'compiler_2'} and
                                  [results[name].get('outcome') for name in ['compiler_1', 'compiler_2']] == expected_pair)
                evidence = database_evidence(root/'state.sqlite')
                if case != 'both_pass':
                    harness.check(case + '_no_lock_or_archival',
                                  status.get('success_lock', {}).get('state') != 'SNAPPED' and
                                  all(count == 0 for count in evidence['counts'].values()) and
                                  status.get('artifact') is None)
                    if case == 'early_dual_pass':
                        harness.check('early_dual_pass_blocks_incomplete_fixture',
                                      status.get('run', {}).get('state') == 'DUMMY_BLOCKED')
                else:
                    lock = status.get('success_lock', {})
                    harness.check('both_pass_bound_lock', lock.get('state') == 'SNAPPED' and
                                  all(lock.get(key) == attempt.get(key) for key in
                                      ['registration_id', 'workspace_epoch', 'source_revision', 'source_sha256', 'attempt_id']))
                    results = attempt.get('compiler_results', {})
                    harness.check('both_pass_explicit_checks', set(results) == {'compiler_1', 'compiler_2'} and
                                  all(value.get('outcome') == 'PASS' and value.get('attempt_id') == attempt['attempt_id'] and
                                      value.get('source_sha256') == attempt['source_sha256'] for value in results.values()))
                    harness.check('both_pass_atomic_once', all(count == 1 for count in evidence['counts'].values()) and
                                  evidence['lock'] == lock and evidence['payload'].get('success_lock') == lock and
                                  evidence['payload'].get('compiler_results') == results and
                                  lock.get('compiler_results') == results)
                    earlier = harness.finished(origin, tokens['api'], case + '-feed-1')
                    harness.check('both_pass_does_not_promote_earlier_attempt',
                                  earlier.get('success_lock', {}).get('state') == 'OPEN' and
                                  earlier.get('attempt', {}).get('outcome') == 'FAIL' and
                                  earlier.get('artifact') is None)
                    before_calls = compiler.compiler_calls
                    code, replay = harness.http(origin, tokens['api'], 'POST', '/api/v1/feed', body)
                    harness.check('both_pass_exact_request_replay', code == 202 and replay == accepted)
                    for _ in range(3):
                        status = harness.finished(origin, tokens['api'], body['request_id'])
                    after = database_evidence(root/'state.sqlite')
                    harness.check('both_pass_status_does_not_snap_again', after['counts'] == evidence['counts'] and
                                  after['lock'] == lock and compiler.compiler_calls == before_calls)
                    stop(api)
                    api = start_api()
                    status = harness.finished(origin, tokens['api'], body['request_id'])
                    after = database_evidence(root/'state.sqlite')
                    harness.check('both_pass_restart_preserves_lock', status.get('success_lock') == lock and
                                  status.get('attempt', {}).get('compiler_results') == results and
                                  after['lock'] == lock and after['counts'] == evidence['counts'] and
                                  after['payload'].get('success_lock') == lock and
                                  compiler.compiler_calls == before_calls)
                harness.check(case + '_exact_compiler_calls',
                              compiler.compiler_calls == (1 if case == 'early_dual_pass' else 12))
                harness.report['cases'].append({'case': case, 'attempt_state': attempt['state'],
                                                'outcome': attempt['outcome'],
                                                'success_lock': status.get('success_lock', {}).get('state'),
                                                'durable_lock_count': evidence['counts']['success_locks'],
                                                'outbox_count': evidence['counts']['artifact_outbox'], 'passed': True})
            finally:
                stop(api)
                compiler.shutdown()
                compiler.server_close()
                thread.join(timeout=2)


def main():
    if (socket.gethostname().split('.')[0] != 'v2202607376101477840' or
            (os.getuid() != 0 and pwd.getpwuid(os.getuid()).pw_name != 'spinal-runner')):
        raise SystemExit('SUCCESS_LOCK_TEST_REFUSED: authorized Netcup operator required')
    report = {'schema': 'dummy-success-lock-test-v1', 'status': 'RUNNING', 'started_at': now(),
              'checks': [], 'cases': [], 'simulation': True, 'lean_executed': False,
              'proof_verified': False, 'real_success_snap': False, 'persistent_lab_state_changed': False,
              'execution_environment': 'NETCUP_ISOLATED_HTTP_COMPILER_RECEIPT_TEST',
              'scope': 'Real API gate and persistence under controlled dummy compiler receipts; no proof verification.'}
    harness = Harness(report)
    try:
        fixture_path = HERE/'fixture.json'
        if not fixture_path.is_file():
            fixture_path = HERE.parents[1]/'spec/testbase/test01-mixed-feed/fixture.json'
        fixture = json.loads(fixture_path.read_text())
        harness.check('fixture_twelve_batches', len(fixture.get('batches', [])) == 12)
        for case, state, outcome in CASES:
            run_case(harness, fixture, fixture_path, case, state, outcome)
        report['status'] = 'PASS'
    except CheckFailure as error:
        report['status'] = 'FAIL'
        report['failure'] = {'kind': 'CHECK_FAILED', 'check': str(error)}
    except Exception as error:
        report['status'] = 'FAIL'
        report['failure'] = {'kind': 'HARNESS_OBSTRUCTION', 'exception_type': type(error).__name__}
    report['finished_at'] = now()
    report['checks_passed'] = sum(check['passed'] for check in report['checks'])
    destination = os.environ.get('SUCCESS_LOCK_REPORT_PATH')
    if destination:
        try:
            Path(destination).write_text(json.dumps(report, indent=2) + '\n')
        except OSError:
            report['status'] = 'FAIL'
            report['failure'] = {'kind': 'REPORT_WRITE_FAILED'}
    print('SUCCESS_LOCK_TEST_REPORT=' + json.dumps(report, sort_keys=True))
    return 0 if report['status'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())

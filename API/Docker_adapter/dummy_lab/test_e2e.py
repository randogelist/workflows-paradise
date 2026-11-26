#!/usr/bin/env python3
"""HTTP-only dummy integration checks. Run on the authorized Netcup host.

This harness never invokes Lean, Lake, Docker, a proof kernel or a publisher.
It records simulation evidence only. The API and compiler containers must
already be running. Credentials and submitted source are omitted from reports.
"""
import argparse
import copy
import datetime
import hashlib
import json
import os
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

from test_store import StoreClient, canonical as store_canonical, read_token as read_store_token


WIRE = 'system-joint-dummy-api-v1'
SOURCE_PATH = 'Mathlib/Combinatorics/SimpleGraph/Cayley.lean'
TERMINAL_EVENT = 'DUMMY_SUCCESS_SNAP_SIMULATED'
LOCK_EVENT = 'DUMMY_SUCCESS_LOCK_SNAPPED'
REPORT_SCHEMA = 'system-joint-dummy-e2e-report-v1'
MAX_RESPONSE_BYTES = 4 * 1024 * 1024


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def digest(text):
    return 'sha256:' + hashlib.sha256(text.encode('utf-8')).hexdigest()


def wire_digest(value):
    return value if value.startswith('sha256:') else 'sha256:' + value


class CheckFailure(Exception):
    """A checked assertion; messages are fixed descriptions, never raw bodies."""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, new_url):
        # Never forward the bearer credential, including to a second local URL.
        return None


class Harness:
    def __init__(self, base_url, token, report):
        parsed = urllib.parse.urlsplit(base_url)
        try:
            port = parsed.port
        except ValueError:
            raise ValueError('API_URL has an invalid port') from None
        if (parsed.scheme not in {'http', 'https'} or
                parsed.hostname not in {'127.0.0.1', 'localhost', '::1'} or
                parsed.username is not None or parsed.password is not None or
                parsed.path or parsed.query or parsed.fragment or
                parsed.netloc.endswith(':') or
                '?' in base_url or '#' in base_url or
                any(character.isspace() for character in base_url) or
                (port is not None and not 1 <= port <= 65535)):
            raise ValueError('API_URL must be an exact loopback HTTP origin')
        self.base_url = base_url
        self.opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}), NoRedirect())
        self.token = token
        self.report = report
        self.prefix = 'dummy-test-' + uuid.uuid4().hex
        self.counter = 0

    def request_id(self, purpose):
        self.counter += 1
        return self.prefix + '-' + str(self.counter) + '-' + purpose

    def check(self, name, condition, **details):
        record = {'check': name, 'passed': bool(condition)}
        if details:
            record['details'] = details
        self.report['checks'].append(record)
        if not condition:
            raise CheckFailure(name)

    def http(self, method, path, body=None, authenticated=True, timeout=3):
        raw = None if body is None else json.dumps(
            body, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
        headers = {'Accept': 'application/json'}
        if raw is not None:
            headers['Content-Type'] = 'application/json'
        if authenticated:
            headers['Authorization'] = 'Bearer ' + self.token
        request = urllib.request.Request(self.base_url + path, data=raw,
                                         headers=headers, method=method)
        try:
            response = self.opener.open(request, timeout=timeout)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            code = response.status
            data = response.read(MAX_RESPONSE_BYTES + 1)
        if len(data) > MAX_RESPONSE_BYTES:
            raise CheckFailure('response_size_limit')
        try:
            result = json.loads(data.decode('utf-8'))
        except (UnicodeError, ValueError):
            raise CheckFailure('json_response_required') from None
        if not isinstance(result, dict):
            raise CheckFailure('object_response_required')
        return code, result

    def status(self, request_id, timeout=3):
        path = '/api/v1/status/' + urllib.parse.quote(request_id, safe='')
        code, result = self.http('GET', path, timeout=timeout)
        self.check('status_http_' + request_id.rsplit('-', 1)[-1], code == 200,
                   http_status=code)
        return result

    def wait_attempt(self, request_id, timeout=10):
        deadline = time.monotonic() + timeout
        observations = []
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise CheckFailure('attempt_observation_deadline')
            status = self.status(request_id, timeout=min(3, remaining))
            observations.append(status)
            attempt = status.get('attempt')
            if isinstance(attempt, dict) and attempt.get('outcome') in {'PASS', 'FAIL'}:
                return status, observations
            if time.monotonic() >= deadline:
                raise CheckFailure('attempt_observation_deadline')
            time.sleep(0.1)


def write_report(path, report):
    path.parent.mkdir(parents=True, exist_ok=True)
    content = json.dumps(report, indent=2, ensure_ascii=False) + '\n'
    descriptor, temporary = tempfile.mkstemp(prefix=path.name + '.', dir=path.parent)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, 'w', encoding='utf-8') as stream:
            stream.write(content)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def read_token():
    location = os.environ.get('API_TOKEN_FILE')
    if not location:
        raise ValueError('API_TOKEN_FILE is required')
    with Path(location).open('rb') as stream:
        value = stream.read(4097).strip()
    if not 32 <= len(value) <= 4096 or any(byte < 33 or byte > 126 for byte in value):
        raise ValueError('Invalid API credential file')
    return value.decode('ascii')


def check_simulation(harness, value, label):
    expected = {'simulation': True, 'proof_verified': False, 'lean_executed': False,
                'binary_published': False, 'github_published': False}
    harness.check(label + '_simulation_boundary',
                  all(value.get(key) is state for key, state in expected.items()))


def error_code(value):
    error = value.get('error')
    return error.get('code') if isinstance(error, dict) else None


def check_error(harness, name, response, expected_status, expected_codes):
    status, value = response
    harness.check(name, status == expected_status and error_code(value) in expected_codes,
                  http_status=status, error_code=error_code(value))


def make_feed(harness, batch, registration, revision, source_hash):
    return {
        'wire_version': WIRE,
        'request_id': harness.request_id('feed' + str(batch['sequence'])),
        'registration_id': registration['registration_id'],
        'workspace_epoch': registration['workspace_epoch'],
        'source_revision': revision,
        'source_sha256': source_hash,
        'submission_index': batch['sequence'],
        'patch': {
            'path': SOURCE_PATH,
            'start_line': batch['line_start_1based'],
            'line_count': 25,
            'replacement_utf8': batch['replacement_utf8'],
            'replacement_sha256': wire_digest(batch['replacement_sha256']),
            'expected_result_sha256': wire_digest(batch['expected_after_source_sha256']),
        },
        'microgoals': [
            {'id': 'M1', 'goal': 'Repair windows 1 and 2 of the fixture.'},
            {'id': 'M2', 'goal': 'Repair windows 3 and 4 of the fixture.'},
            {'id': 'M3', 'goal': 'Repair windows 5 and 6 and restore exact fixture bytes.'},
        ],
    }


def check_compiler_results(harness, attempt, label):
    results = attempt.get('compiler_results')
    harness.check(label + '_compiler_pair', isinstance(results, dict) and
                  set(results) == {'compiler_1', 'compiler_2'})
    harness.check(label + '_compiler_pair_binding', all(
        isinstance(result, dict) and set(result) == {'attempt_id', 'source_sha256', 'outcome'} and
        result.get('attempt_id') == attempt.get('attempt_id') and
        result.get('source_sha256') == attempt.get('source_sha256') and
        result.get('outcome') in {'PASS', 'FAIL'} for result in results.values()))
    aggregate = 'PASS' if all(result['outcome'] == 'PASS' for result in results.values()) else 'FAIL'
    harness.check(label + '_compiler_conjunction', attempt.get('outcome') == aggregate)
    return results


def check_success_lock(harness, status, label, snapped):
    attempt = status.get('attempt') or {}
    run = status.get('run', {})
    lock = status.get('success_lock')
    base_keys = {'state', 'registration_id', 'workspace_epoch', 'source_revision',
                 'source_sha256', 'attempt_id', 'simulation'}
    expected_keys = base_keys | ({'compiler_results', 'snapped_at'} if snapped else set())
    harness.check(label + '_success_lock_shape', isinstance(lock, dict) and
                  set(lock) == expected_keys and lock.get('simulation') is True and
                  lock.get('state') == ('SNAPPED' if snapped else 'OPEN'))
    harness.check(label + '_success_lock_binding',
                  lock.get('attempt_id') == attempt.get('attempt_id') and all(
                      lock.get(key) == run.get(key) for key in
                      ['registration_id', 'workspace_epoch', 'source_revision', 'source_sha256']))
    lock_events = [event for event in status.get('events', [])
                   if isinstance(event, dict) and event.get('event') == LOCK_EVENT and
                   event.get('attempt_id') == attempt.get('attempt_id')]
    if snapped:
        harness.check(label + '_success_lock_both_pass',
                      lock.get('compiler_results') == attempt.get('compiler_results') and
                      isinstance(lock.get('compiler_results'), dict) and
                      set(lock['compiler_results']) == {'compiler_1', 'compiler_2'} and
                      all(result.get('outcome') == 'PASS' for result in lock['compiler_results'].values()) and
                      isinstance(lock.get('snapped_at'), str) and bool(lock['snapped_at']))
        harness.check(label + '_success_lock_once', len(lock_events) == 1 and
                      lock_events[0].get('details') == lock)
    else:
        harness.check(label + '_success_lock_not_snapped', not lock_events)
    return lock


def check_attempt(harness, status, accepted, batch, expected_outcome):
    number = batch['sequence']
    label = 'attempt_' + str(number)
    check_simulation(harness, status, label)
    attempt = status.get('attempt')
    harness.check(label + '_present', isinstance(attempt, dict))
    harness.check(label + '_identity', attempt.get('attempt_id') == accepted.get('attempt_id'))
    harness.check(label + '_actual_outcome', attempt.get('outcome') == expected_outcome,
                  expected=expected_outcome, observed=attempt.get('outcome'))
    expected_hash = wire_digest(batch['expected_after_source_sha256'])
    harness.check(label + '_source_hash', attempt.get('source_sha256') == expected_hash)
    results = check_compiler_results(harness, attempt, label)
    tails = [attempt.get('compiler_1_tail'), attempt.get('compiler_2_tail')]
    harness.check(label + '_compiler_tails', all(
        isinstance(lines, list) and len(lines) <= 15 and
        all(isinstance(line, str) for line in lines) for lines in tails))
    run = status.get('run')
    harness.check(label + '_run_present', isinstance(run, dict))
    harness.check(label + '_accepted_source_retained',
                  run.get('source_sha256') == expected_hash and
                  run.get('source_revision') == accepted.get('source_revision'))
    check_success_lock(harness, status, label, expected_outcome == 'PASS')
    harness.report['observed_attempts'].append({
        'submission_index': number,
        'intentional_class': batch['intentional_class'],
        'request_id': accepted['request_id'],
        'attempt_id': attempt['attempt_id'],
        'source_revision': run['source_revision'],
        'source_sha256': expected_hash,
        'outcome': attempt['outcome'],
        'compiler_results': results,
        'compiler_1_tail_lines': len(tails[0]),
        'compiler_2_tail_lines': len(tails[1]),
        'simulation': True,
        'proof_verified': False,
        'lean_executed': False,
    })


def terminal_events(status):
    events = status.get('events', [])
    if not isinstance(events, list):
        return []
    return [event for event in events
            if isinstance(event, dict) and event.get('event') == TERMINAL_EVENT]


def verify_archival(harness, status, history=False):
    """Check automatic durable archival and read it through a separate read token."""
    label = 'history_artifact' if history else 'artifact'
    expected_run = harness.report['history_binding']
    prior_binding = harness.report.get('artifact_binding') if history else None
    deadline = time.monotonic() + 60
    pending_observed = False
    gate = os.environ.get('DUMMY_TEST_GATE_DIR') if not history else None
    while True:
        artifact = status.get('artifact')
        if isinstance(artifact, dict) and artifact.get('state') == 'STORED':
            break
        if (gate and not pending_observed and isinstance(artifact, dict) and
                artifact.get('state') in {'PENDING', 'STORING'} and
                type(artifact.get('retry_count')) is int and artifact['retry_count'] >= 1 and
                isinstance(artifact.get('error_code'), str) and bool(artifact['error_code'])):
            harness.check('storage_outage_retains_pending_artifact',
                          artifact.get('artifact_id') is None and artifact.get('certified') is False and
                          artifact.get('eligible_for_supply') is False)
            harness.report['outbox_outage'] = {'pending_observed': True,
                'retry_count_at_observation': artifact['retry_count'],
                'automatic_recovery': False}
            # This private marker coordinates only the Netcup-owned process driver.
            # It contains no token, submitted source or caller-provided command.
            (Path(gate) / 'outbox-pending.json').write_text(json.dumps({
                'request_id': expected_run['request_id'], 'object_sha256': artifact['object_sha256']}))
            pending_observed = True
            while not (Path(gate) / 'recovery-complete.json').exists():
                if time.monotonic() >= deadline:
                    raise CheckFailure('storage_outage_driver_recovery_deadline')
                time.sleep(0.1)
        if time.monotonic() >= deadline:
            raise CheckFailure(label + '_storage_deadline')
        time.sleep(0.1)
        status = harness.status(expected_run['request_id'])
    if gate:
        harness.check('storage_outage_was_observed', pending_observed)
        harness.report['outbox_outage']['automatic_recovery'] = True
    harness.check(label + '_stored_identity', artifact.get('attempt_id') == expected_run['attempt_id'] and
                  artifact.get('classification') == 'DUMMY' and artifact.get('certified') is False and
                  artifact.get('eligible_for_supply') is False)
    client = StoreClient(os.environ.get('STORE_URL', 'http://127.0.0.1:19437'),
                         read_store_token('STORE_READ_TOKEN_FILE'))
    code, value = client.json('GET', '/v1/artifacts/' + artifact['artifact_id'])
    manifest = value.get('manifest', {})
    harness.check(label + '_catalog_read', code == 200 and value.get('artifact_id') == artifact['artifact_id'] and
                  manifest.get('classification') == 'DUMMY' and
                  manifest.get('object_sha256') == artifact['object_sha256'] and
                  manifest.get('size_bytes') == artifact['size_bytes'] and
                  manifest.get('media_type') == 'application/json')
    harness.check(label + '_manifest_hash',
                  hashlib.sha256(store_canonical(manifest)).hexdigest() == artifact['artifact_id'])
    harness.check(label + '_catalog_not_certified', value.get('certified') is False and
                  value.get('eligible_for_supply') is False)
    code, raw = client.request('GET', '/v1/objects/' + artifact['object_sha256'])
    harness.check(label + '_download_sha256', code == 200 and len(raw) == artifact['size_bytes'] and
                  hashlib.sha256(raw).hexdigest() == artifact['object_sha256'])
    payload = json.loads(raw.decode('utf-8'))
    harness.check(label + '_snapshot_identity', isinstance(payload, dict) and
                  payload.get('schema') == 'dummy-compiler-artifact-v1' and
                  payload.get('target_id') == 'CASE016' and all(
                      payload.get(key) == expected_run[key] for key in
                      ['registration_id', 'workspace_epoch', 'source_revision', 'source_sha256', 'attempt_id']))
    harness.check(label + '_snapshot_source_hash', isinstance(payload.get('source_utf8'), str) and
                  digest(payload['source_utf8']) == expected_run['source_sha256'])
    check_simulation(harness, payload, label + '_payload')
    harness.check(label + '_snapshot_compiler_tails', all(
        payload.get(key) == status['attempt'].get(key) for key in ['compiler_1_tail', 'compiler_2_tail']))
    harness.check(label + '_snapshot_dual_compiler_results',
                  payload.get('compiler_results') == status['attempt'].get('compiler_results'))
    harness.check(label + '_snapshot_success_lock',
                  payload.get('success_lock') == status.get('success_lock') == expected_run['success_lock'])
    metadata = manifest.get('metadata', {})
    harness.check(label + '_catalog_binding', metadata.get('kind') == 'DUMMY_SUCCESS_SNAPSHOT' and
                  metadata.get('fixture_sha256') == harness.report['fixture_sha256'] and all(
                      metadata.get(key) == expected_run[key] for key in
                      ['registration_id', 'workspace_epoch', 'source_revision', 'source_sha256', 'attempt_id']))
    events = [event for event in status.get('events', [])
              if isinstance(event, dict) and event.get('event') == 'DUMMY_ARTIFACT_STORED']
    harness.check(label + '_single_storage_event', len(events) == 1)
    binding = {key: artifact[key] for key in ['artifact_id', 'object_sha256', 'size_bytes', 'attempt_id']}
    binding['storage_event_sequence'] = events[0]['sequence']
    if history:
        harness.check('history_same_artifact_binding', binding == prior_binding)
    else:
        harness.report['artifact_binding'] = binding
    return status


def full_run(harness, fixture_path):
    raw = fixture_path.read_bytes()
    fixture = json.loads(raw.decode('utf-8'))
    batches = fixture['batches']
    harness.report['fixture_sha256'] = 'sha256:' + hashlib.sha256(raw).hexdigest()
    harness.check('fixture_twelve_balanced_batches',
                  len(batches) == 12 and
                  [batch['sequence'] for batch in batches] == list(range(1, 13)) and
                  [batch['intentional_class'] for batch in batches] == ['WRONG', 'CORRECT'] * 6)
    harness.check('fixture_source_path', fixture.get('source_path') == SOURCE_PATH)
    harness.check('fixture_exact_25_line_payloads', all(
        batch['line_count'] == 25 and '\r' not in batch['replacement_utf8'] and
        batch['replacement_utf8'].endswith('\n') and
        batch['replacement_utf8'].count('\n') == 25 and
        digest(batch['replacement_utf8']) == wire_digest(batch['replacement_sha256'])
        for batch in batches))

    unauthenticated = harness.http('GET', '/api/v1/status/' + harness.request_id('unauth'),
                                  authenticated=False)
    check_error(harness, 'authentication_required', unauthenticated, 401, {'UNAUTHENTICATED'})
    production = {'wire_version': WIRE, 'request_id': harness.request_id('production'),
                  'target_id': 'CASE016', 'mode': 'STRICT'}
    check_error(harness, 'production_mode_rejected',
                harness.http('POST', '/api/v1/reset_target', production),
                422, {'MODE_NOT_SUPPORTED'})
    supply = {'wire_version': WIRE, 'request_id': harness.request_id('supply')}
    check_error(harness, 'certified_supply_disabled',
                harness.http('POST', '/api/v1/supply_identity', supply),
                409, {'DUMMY_SUPPLY_DISABLED'})

    registration_request = {'wire_version': WIRE,
                            'request_id': harness.request_id('register'),
                            'target_id': 'CASE016', 'mode': 'DUMMY'}
    code, registration = harness.http('POST', '/api/v1/reset_target', registration_request)
    harness.check('dummy_registration_http', code == 201, http_status=code)
    check_simulation(harness, registration, 'registration')
    harness.check('dummy_armed', registration.get('state') == 'DUMMY_ARMED')
    harness.check('registration_identity_present',
                  isinstance(registration.get('registration_id'), str) and
                  bool(registration['registration_id']))
    harness.check('registration_initial_fence',
                  registration.get('workspace_epoch') == 1 and
                  registration.get('source_revision') == 0 and
                  registration.get('source_sha256') == wire_digest(fixture['baseline_sha256']))
    harness.report['registration_id'] = registration['registration_id']
    harness.report['registration_request_id'] = registration_request['request_id']
    harness.report['workspace_epoch'] = registration['workspace_epoch']

    revision = registration['source_revision']
    source_hash = registration['source_sha256']
    prototype = make_feed(harness, batches[0], registration, revision, source_hash)
    invalid = copy.deepcopy(prototype)
    invalid['request_id'] = harness.request_id('badlines')
    invalid['patch']['replacement_utf8'] = ''.join(
        invalid['patch']['replacement_utf8'].splitlines(keepends=True)[:-1])
    invalid['patch']['replacement_sha256'] = digest(invalid['patch']['replacement_utf8'])
    check_error(harness, 'reject_24_line_payload',
                harness.http('POST', '/api/v1/feed', invalid), 400, {'INVALID_REQUEST'})
    stale = copy.deepcopy(prototype)
    stale['request_id'] = harness.request_id('stale')
    stale['source_sha256'] = 'sha256:' + '0' * 64
    check_error(harness, 'reject_stale_source_hash',
                harness.http('POST', '/api/v1/feed', stale),
                409, {'STALE_FENCE', 'SOURCE_HASH_MISMATCH'})
    incomplete = copy.deepcopy(prototype)
    incomplete['request_id'] = harness.request_id('goals')
    incomplete['microgoals'] = incomplete['microgoals'][:2]
    check_error(harness, 'require_three_microgoals',
                harness.http('POST', '/api/v1/feed', incomplete), 400, {'INVALID_REQUEST'})

    final_status = None
    final_first_processing = None
    final_first_domain = None
    for batch in batches:
        sequence = batch['sequence']
        harness.check('before_hash_' + str(sequence),
                      source_hash == wire_digest(batch['expected_before_source_sha256']))
        request = make_feed(harness, batch, registration, revision, source_hash)
        code, accepted = harness.http('POST', '/api/v1/feed', request)
        harness.check('feed_acceptance_' + str(sequence), code == 202, http_status=code)
        check_simulation(harness, accepted, 'accepted_' + str(sequence))
        harness.check('feed_result_fence_' + str(sequence),
                      accepted.get('request_id') == request['request_id'] and
                      accepted.get('source_revision') == revision + 1 and
                      accepted.get('source_sha256') == wire_digest(batch['expected_after_source_sha256']) and
                      isinstance(accepted.get('attempt_id'), str))
        if sequence == 1:
            replay_code, replay = harness.http('POST', '/api/v1/feed', request)
            harness.check('identical_retry_original_response', replay_code == code and replay == accepted)
            changed = copy.deepcopy(request)
            changed['microgoals'][0]['goal'] += ' Changed request content.'
            check_error(harness, 'changed_retry_conflicts',
                        harness.http('POST', '/api/v1/feed', changed),
                        409, {'IDEMPOTENCY_CONFLICT'})
        if sequence < 12:
            status, _ = harness.wait_attempt(request['request_id'])
            check_attempt(harness, status, accepted, batch, 'FAIL')
            harness.check('no_premature_snap_' + str(sequence),
                          not terminal_events(status) and
                          status['run'].get('state') != 'DUMMY_COMPLETE')
        else:
            harness.report['last_request_id'] = request['request_id']
            harness.report['last_attempt_id'] = accepted['attempt_id']
            # Deliberately no HTTP calls during this interval. Server event order,
            # establishes manager processing order, not HTTP ingress order.
            harness.report['final_no_poll_seconds'] = 1.5
            time.sleep(1.5)
            deadline = time.monotonic() + 10
            first = harness.status(request['request_id'], timeout=min(3, deadline - time.monotonic()))
            final_first_domain = first.get('ordering_domain')
            final_first_processing = first.get('status_processing_sequence')
            final_status = first
            while final_status.get('run', {}).get('state') != 'DUMMY_COMPLETE':
                if time.monotonic() >= deadline:
                    raise CheckFailure('final_completion_observation_deadline')
                time.sleep(0.1)
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise CheckFailure('final_completion_observation_deadline')
                final_status = harness.status(request['request_id'], timeout=min(3, remaining))
            check_attempt(harness, final_status, accepted, batch, 'PASS')
        revision = accepted['source_revision']
        source_hash = accepted['source_sha256']

    harness.check('twelve_distinct_attempts',
                  len({item['attempt_id'] for item in harness.report['observed_attempts']}) == 12)
    outcomes = [item['outcome'] for item in harness.report['observed_attempts']]
    harness.check('eleven_simulated_failures_one_simulated_pass', outcomes == ['FAIL'] * 11 + ['PASS'])
    harness.check('exact_original_source_restored', source_hash == wire_digest(fixture['final_source_sha256']))
    events = terminal_events(final_status)
    harness.check('single_dummy_terminal_event', len(events) == 1, observed_count=len(events))
    event = events[0]
    lock_events = [item for item in final_status.get('events', [])
                   if isinstance(item, dict) and item.get('event') == LOCK_EVENT]
    harness.check('single_success_lock_event', len(lock_events) == 1 and
                  lock_events[0].get('attempt_id') == harness.report['last_attempt_id'])
    harness.check('success_lock_precedes_terminal_event',
                  type(lock_events[0].get('sequence')) is int and
                  type(event.get('sequence')) is int and
                  lock_events[0]['sequence'] < event['sequence'] and
                  event.get('details', {}).get('success_lock') == final_status.get('success_lock'))
    domain = final_status.get('ordering_domain')
    harness.check('persistent_ordering_domain_present', isinstance(domain, str) and bool(domain))
    harness.check('one_processing_ordering_domain', final_first_domain == domain)
    harness.check('processing_order_scope_explicit',
                  final_status.get('ordering_semantics') ==
                  'MANAGER_PROCESSING_ORDER_NOT_HTTP_INGRESS')
    sequence = event.get('sequence')
    harness.check('background_completion_before_status_processing',
                  type(sequence) is int and type(final_first_processing) is int and
                  sequence < final_first_processing,
                  terminal_sequence=sequence, first_status_processing_sequence=final_first_processing)
    run = final_status['run']
    harness.check('dummy_terminal_state',
                  run.get('state') == 'DUMMY_COMPLETE' and run.get('terminal_event') == TERMINAL_EVENT)
    check_simulation(harness, final_status, 'terminal')
    harness.report['history_binding'] = {
        'request_id': harness.report['last_request_id'],
        'registration_id': harness.report['registration_id'],
        'workspace_epoch': registration['workspace_epoch'],
        'attempt_id': harness.report['last_attempt_id'],
        'source_revision': revision,
        'source_sha256': source_hash,
        'ordering_domain': domain,
        'terminal_sequence': sequence,
        'terminal_event': TERMINAL_EVENT,
        'success_lock': copy.deepcopy(final_status['success_lock']),
    }
    harness.report['success_lock_binding'] = copy.deepcopy(final_status['success_lock'])
    harness.report['poll_independence'] = {
        'status': 'HTTP_INGRESS_ORDER_NOT_ESTABLISHED',
        'observed_processing_order': True,
        'ordering_semantics': 'MANAGER_PROCESSING_ORDER_NOT_HTTP_INGRESS',
        'observation': 'Background completion journaled before first STATUS processing after a 1.5-second client no-poll interval; network ingress ordering was not measured.',
        'ordering_domain': domain,
        'terminal_sequence': sequence,
        'first_status_processing_sequence': final_first_processing,
    }
    verify_archival(harness, final_status)
    replay_code, replay = harness.http('POST', '/api/v1/feed', request)
    harness.check('snapped_feed_retry_original_response', replay_code == code and replay == accepted)
    replay_status = harness.status(request['request_id'])
    check_success_lock(harness, replay_status, 'snapped_feed_retry', True)
    harness.check('snapped_feed_retry_preserves_lock',
                  replay_status.get('success_lock') == harness.report['success_lock_binding'])
    harness.check('snapped_feed_retry_single_terminal_and_artifact',
                  len(terminal_events(replay_status)) == 1 and
                  len([item for item in replay_status.get('events', [])
                       if isinstance(item, dict) and item.get('event') == 'DUMMY_ARTIFACT_STORED']) == 1 and
                  replay_status.get('artifact', {}).get('artifact_id') ==
                  harness.report['artifact_binding']['artifact_id'])
    earlier_status = harness.status(harness.report['observed_attempts'][0]['request_id'])
    check_success_lock(harness, earlier_status, 'historical_failed_attempt', False)
    harness.report['e2e_pass'] = True


def verify_history(harness):
    expected = harness.report.get('history_binding')
    harness.check('prior_completed_report_required',
                  isinstance(expected, dict) and harness.report.get('e2e_pass') is True)
    status = harness.status(expected['request_id'])
    check_simulation(harness, status, 'history')
    run, attempt = status.get('run', {}), status.get('attempt', {})
    harness.check('history_request_identity', status.get('request_id') == expected['request_id'])
    harness.check('history_registration_identity', run.get('registration_id') == expected['registration_id'])
    harness.check('history_fence_and_source',
                  run.get('workspace_epoch') == expected['workspace_epoch'] and
                  run.get('source_revision') == expected['source_revision'] and
                  run.get('source_sha256') == expected['source_sha256'])
    harness.check('history_terminal_state',
                  run.get('state') == 'DUMMY_COMPLETE' and
                  run.get('terminal_event') == TERMINAL_EVENT)
    harness.check('history_attempt_identity',
                  attempt.get('attempt_id') == expected['attempt_id'] and
                  attempt.get('outcome') == 'PASS')
    check_compiler_results(harness, attempt, 'history')
    check_success_lock(harness, status, 'history', True)
    harness.check('history_same_success_lock',
                  status.get('success_lock') == expected.get('success_lock') ==
                  harness.report.get('success_lock_binding'))
    events = terminal_events(status)
    harness.check('history_terminal_event_durable_once',
                  len(events) == 1 and events[0].get('sequence') == expected['terminal_sequence'] and
                  status.get('ordering_domain') == expected['ordering_domain'])
    verify_archival(harness, status, history=True)
    harness.report['history_verification'] = {
        'status': 'PASS', 'verified_at': now(),
        'request_id': expected['request_id'],
        'ordering_domain': expected['ordering_domain'],
        'terminal_sequence': expected['terminal_sequence'],
        'scope': 'Existing simulated result and archived bytes survived externally performed API/store restarts; no new registration or FEED.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify-history', type=Path, metavar='REPORT',
                        help='Read existing report and verify final request after an external API restart')
    args = parser.parse_args()
    configured_report = os.environ.get('REPORT_PATH')
    if args.verify_history:
        report_path = Path(configured_report) if configured_report else args.verify_history
        try:
            report = json.loads(args.verify_history.read_text(encoding='utf-8'))
            if report.get('schema') != REPORT_SCHEMA or not isinstance(report.get('checks'), list):
                raise ValueError('Not a dummy integration report')
        except (OSError, ValueError, AttributeError):
            print('DUMMY_HISTORY=FAIL: existing report unavailable or invalid', file=sys.stderr)
            return 1
    else:
        if not configured_report:
            print('DUMMY_E2E=FAIL: REPORT_PATH is required', file=sys.stderr)
            return 1
        report_path = Path(configured_report)
        report = {'schema': REPORT_SCHEMA, 'test_id': 'TEST01-MIXED-FEED-CASE016-DUMMY',
                  'started_at': now(), 'status': 'RUNNING', 'checks': [], 'observed_attempts': [],
                  'simulation': True, 'proof_verified': False, 'lean_executed': False,
                  'binary_published': False, 'github_published': False, 'e2e_pass': False,
                  'scope': 'Three-service HTTP/state-machine and persistent artifact simulation; no Lean proof, certified binary or production SUCCESS_SNAP.'}
    try:
        harness = Harness(os.environ.get('API_URL', 'http://127.0.0.1:19436'), read_token(), report)
        if args.verify_history:
            verify_history(harness)
        else:
            fixture_location = os.environ.get('FIXTURE_PATH')
            if not fixture_location:
                raise ValueError('FIXTURE_PATH is required')
            full_run(harness, Path(fixture_location))
        report['status'] = 'PASS'
    except CheckFailure as failure:
        report['status'] = 'FAIL'
        report['failure'] = {'kind': 'CHECK_FAILED', 'check': str(failure)}
        if args.verify_history:
            report['history_verification'] = {'status': 'FAIL', 'verified_at': now()}
        else:
            report['e2e_pass'] = False
    except Exception as failure:
        report['status'] = 'FAIL'
        # Exception messages may include server bodies or local credential paths.
        # Only the exception type is retained; never log requests or credentials.
        report['failure'] = {'kind': 'HARNESS_OBSTRUCTION', 'exception_type': type(failure).__name__}
        if args.verify_history:
            report['history_verification'] = {'status': 'FAIL', 'verified_at': now()}
        else:
            report['e2e_pass'] = False
    report['finished_at'] = now()
    try:
        write_report(report_path, report)
    except OSError:
        print('DUMMY_E2E=FAIL: report could not be saved', file=sys.stderr)
        return 1
    print(json.dumps({'status': report['status'], 'simulation': True,
                      'proof_verified': False, 'lean_executed': False,
                      'checks': len(report['checks']), 'report': str(report_path)}, separators=(',', ':')))
    return 0 if report['status'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())

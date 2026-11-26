#!/usr/bin/env python3
"""Netcup-only Test02 fault regressions with explicitly identified injection layers.

The genuine happy-path package and compiler receipts seed isolated cases. Rebound
receipt fixtures are not new Lean executions. Actual negative Lean audit controls
come from the pinned Netcup preflight. Git writes use temporary bare repositories.
"""
import argparse
import base64
import contextlib
import copy
import datetime
import functools
import hashlib
import io
import json
import os
import re
import secrets
import shutil
import socket
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOST = 'v2202607376101477840'
SOURCE_PATH = 'Mathlib/Combinatorics/SimpleGraph/Cayley.lean'
MAX_SEED_JSON = 64 * 1024 * 1024
MAX_EVIDENCE_JSON = 8 * 1024 * 1024


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()


def sha(value):
    return 'sha256:' + hashlib.sha256(value.encode() if isinstance(value, str) else value).hexdigest()


def resign(value, key='receipt_sha256'):
    value.pop(key, None)
    value[key] = sha(canonical(value))
    return value


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


class CheckFailure(Exception):
    pass


class CrashAfterPush(Exception):
    pass


class Harness:
    def __init__(self, report):
        self.report = report
        self.case = None

    def check(self, name, condition):
        self.report['checks'].append({'case': self.case, 'check': name, 'passed': bool(condition)})
        if not condition:
            raise CheckFailure(name)

    def rejected(self, name, function, exceptions=(ValueError,)):
        try:
            function()
        except exceptions:
            self.check(name, True)
            return
        self.check(name, False)

    def scenario(self, case, scope, mocked, function):
        self.case = case
        entry = {'id': case, 'scope': scope, 'mocked': mocked, 'status': 'RUNNING'}
        self.report['scenarios'].append(entry)
        start = len(self.report['checks'])
        try:
            function()
            entry['status'] = 'PASS'
        except CheckFailure as error:
            entry.update(status='FAIL', failure={'kind': 'CHECK_FAILED', 'check': str(error)})
        except Exception as error:
            entry.update(status='FAIL', failure={'kind': 'HARNESS_OBSTRUCTION', 'exception_type': type(error).__name__})
        entry['checks'] = len(self.report['checks']) - start


@contextlib.contextmanager
def variables(values):
    saved = {key: os.environ.get(key) for key in values}
    os.environ.update({key: str(value) for key, value in values.items()})
    try:
        yield
    finally:
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(canonical(value) + b'\n')


def read_json(path, limit=MAX_EVIDENCE_JSON):
    with path.open('rb') as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise CheckFailure('evidence_json_size_limit')
    return json.loads(raw)


def primitive_git(directory, args, data=None):
    environment = os.environ.copy()
    environment.update(GIT_AUTHOR_NAME='Test02 Fault Harness', GIT_AUTHOR_EMAIL='test02@localhost',
        GIT_COMMITTER_NAME='Test02 Fault Harness', GIT_COMMITTER_EMAIL='test02@localhost',
        GIT_AUTHOR_DATE='@1795651200 +0000', GIT_COMMITTER_DATE='@1795651200 +0000', GIT_TERMINAL_PROMPT='0')
    result = subprocess.run(['/usr/bin/git', '-C', str(directory), '-c', 'core.hooksPath=/dev/null',
        '-c', 'commit.gpgsign=false', *args], input=data, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, env=environment, timeout=30, check=False)
    if result.returncode != 0:
        raise CheckFailure('isolated_git_command')
    return result.stdout


def bare_remote(root):
    root.mkdir()
    primitive_git(root, ['init', '--bare', '-q'])
    blob = primitive_git(root, ['hash-object', '-w', '--stdin'], b'Isolated Test02 regression base\n').decode().strip()
    tree = primitive_git(root, ['mktree'], ('100644 blob ' + blob + '\tREADME.md\n').encode()).decode().strip()
    commit = primitive_git(root, ['commit-tree', tree], b'Test02 isolated base\n').decode().strip()
    primitive_git(root, ['update-ref', 'refs/heads/main', commit])
    return str(root), commit


def feed_request(fixture, registration, batch, request_id):
    return {'wire_version': 'testboke-real-lean-binary-v1', 'request_id': request_id,
        'registration_id': registration['registration_id'], 'workspace_epoch': 1,
        'source_revision': batch['sequence'] - 1,
        'source_sha256': 'sha256:' + batch['expected_before_source_sha256'],
        'submission_index': batch['sequence'],
        'patch': {'path': SOURCE_PATH, 'start_line': batch['line_start_1based'], 'line_count': 25,
            'replacement_utf8': batch['replacement_utf8'],
            'replacement_sha256': 'sha256:' + batch['replacement_sha256'],
            'expected_result_sha256': 'sha256:' + batch['expected_after_source_sha256']},
        'microgoals': [{'id': 'M' + str(n), 'goal': 'Isolated Test02 regression goal ' + str(n)} for n in range(1, 4)]}


class Scenario:
    """Real API persistence with health and compiler transport fixtures.

    Only this isolated database is primed at revision11 to avoid recompiling the
    successful reference for each mutation case. The live happy client separately
    submits all twelve real compilation requests.
    """
    def __init__(self, api, delivery, root, seed, fixture, base=None, finalize=True, history=False):
        self.api, self.delivery, self.root, self.seed, self.fixture = api, delivery, root, seed, fixture
        root.mkdir(parents=True)
        self.state = root/'state/api.sqlite'
        self.policy = {'schema': 'test02-policy-v1', 'repository': 'randogelist/Testboke',
            'base_branch': 'main', 'base_commit': base or seed['base_commit'], 'provider_commit': seed['provider_commit']}
        write_json(root/'policy.json', self.policy)
        write_json(root/'environment.json', seed['environment'])
        write_json(root/'dependencies.json', seed['dependency_lock'])
        write_json(root/'fixture.json', fixture)
        write_json(root/'provenance.json', seed['provenance'])
        (root/'LICENSE').write_text(seed['license_utf8'])
        for name in ['api', 'compiler', 'publisher']:
            (root/(name + '.token')).write_text(secrets.token_hex(32))
        self.env = {'API_TOKEN_FILE': root/'api.token', 'COMPILER_TOKEN_FILE': root/'compiler.token',
            'PUBLISHER_TOKEN_FILE': root/'publisher.token', 'POLICY_PATH': root/'policy.json',
            'ENVIRONMENT_PATH': root/'environment.json', 'DEP_LOCK_PATH': root/'dependencies.json',
            'FIXTURE_PATH': root/'fixture.json', 'LICENSE_PATH': root/'LICENSE',
            'PROVENANCE_PATH': root/'provenance.json', 'STATE_PATH': self.state,
            'COMPILER_URL': 'http://127.0.0.1:1'}
        self.open()
        self.register_body = {'wire_version': 'testboke-real-lean-binary-v1', 'request_id': 'register-' + uuid.uuid4().hex,
            'target_id': 'CASE016', 'mode': 'REAL_LEAN_TEST', 'leaner': {'prompt_id': 'fault-' + uuid.uuid4().hex},
            'publication': {k: self.policy[k] for k in ['repository', 'base_branch', 'base_commit']},
            'autonomy': {'no_poll_seconds': 120, 'deadline_seconds': 600, 'recovery_deadline_seconds': 180}}
        self.register_code, self.registration = self.manager.mutate('RESET_TARGET', self.register_body)
        reserve = self.manager.next_reservation()['job']
        self.manager.reservation_result({'registration_id': reserve['registration_id'], 'state': 'RESERVED',
            'base_commit': reserve['base_commit'], 'branch': reserve['branch'], 'remote_base_present': True,
            'branch_absent': True, 'error_code': None})
        self.historical_request = None
        if history:
            initial = feed_request(fixture, self.registration, fixture['batches'][0], 'history-' + uuid.uuid4().hex)
            _, accepted = self.manager.mutate('FEED', initial)
            with self.manager.db:
                self.manager.db.execute("UPDATE attempts SET state='RUNNING' WHERE attempt_id=?", (accepted['attempt_id'],))
            self.manager.finalize_compilation(accepted['attempt_id'], error_code='COMPILER_UNAVAILABLE')
            self.historical_request = initial['request_id']
        source = fixture['baseline_utf8']
        for batch in fixture['batches'][:-1]:
            lines = source.splitlines(keepends=True)
            start = batch['line_start_1based'] - 1
            lines[start:start + 25] = batch['replacement_utf8'].splitlines(keepends=True)
            source = ''.join(lines)
        with self.manager.db:
            self.manager.db.execute('UPDATE runs SET current_revision=11,source_utf8=?,source_sha256=? WHERE registration_id=?',
                (source, sha(source), self.registration['registration_id']))
        self.feed_body = feed_request(fixture, self.registration, fixture['batches'][-1], 'final-' + uuid.uuid4().hex)
        self.feed_code, self.accepted = self.manager.mutate('FEED', self.feed_body)
        self.attempt_id = self.accepted['attempt_id']
        with self.manager.db:
            self.manager.db.execute("UPDATE attempts SET state='RUNNING' WHERE attempt_id=?", (self.attempt_id,))
        row = self.manager.db.execute('SELECT * FROM attempts WHERE attempt_id=?', (self.attempt_id,)).fetchone()
        self.binding = json.loads(row['binding_json'])
        pair = copy.deepcopy(seed['compiler_results'])
        for name, item in pair.items():
            item['binding'] = self.binding
            item['job_id'] = name + '-' + uuid.uuid4().hex
            resign(item)
        self.result = {'schema': 'test02-compile-result-v1', 'binding': self.binding, 'outcome': 'PASS',
            'compiler_results': pair, 'selected_files': copy.deepcopy(seed['selected_files']),
            'selected_inventory_sha256': seed['selected_output_inventory_sha256'],
            'lean_executed': True, 'simulation': False}
        if finalize:
            self.manager.finalize_compilation(self.attempt_id, self.result)
        self.envelope = self.manager.next_finalization()['job'] if finalize else None
        if finalize and self.envelope is None:
            raise CheckFailure('isolated_valid_seed_created_lock')
        self.delivery_state = root/'delivery'
        self.delivery_state.mkdir()

    def open(self):
        seed, api = self.seed, self.api
        class IsolatedManager(api.Manager):
            def work_loop(self):
                return
            def compiler_health(self):
                return {'schema': 'test02-compiler-health-v1', 'service': 'test02-lean-compiler',
                    'status': 'ok', 'ready': True, **{k: seed['common_binding'][k] for k in
                    ['environment_sha256', 'dependency_lock_sha256', 'target_type_sha256',
                     'worker_instance_id', 'container_identity']}}
        with variables(self.env):
            self.manager = IsolatedManager()
        self.manager.worker.join(timeout=1)

    def reopen(self):
        self.manager.db.close()
        self.open()

    def status(self):
        return self.manager.status(self.feed_body['request_id'])

    def stage(self):
        row = self.manager.db.execute('SELECT stage FROM finalizations WHERE operation_id=?', (self.attempt_id,)).fetchone()
        return row['stage'] if row else None

    def close(self):
        self.manager.db.close()


def memory_client(delivery, scenario, store=None):
    class MemoryClient(delivery.Client):
        def __init__(self):
            self.store_read, self.store_write = 'reader', 'writer'
            self.objects, self.artifacts = ({}, {}) if store is None else store
            self.fail_writes = 0
            self.corrupt_readback = False
            self.callbacks = []
        def http(self, origin, method, path, token, body=None, limit=None, raw_body=False):
            if origin != delivery.STORE:
                raise CheckFailure('fault_transport_scope')
            if method == 'PUT' and path.startswith('/v1/objects/'):
                if self.fail_writes:
                    self.fail_writes -= 1
                    raise delivery.Obstruction('STORE_RETRY', False)
                key = path.rsplit('/', 1)[1]
                if hashlib.sha256(body).hexdigest() != key:
                    raise CheckFailure('memory_store_object_digest')
                if key in self.objects and self.objects[key] != body:
                    raise CheckFailure('memory_store_immutability')
                self.objects[key] = body
                return b'{}'
            if method == 'POST' and path == '/v1/artifacts':
                key = hashlib.sha256(canonical(body)).hexdigest()
                self.artifacts[key] = copy.deepcopy(body)
                return canonical({'artifact_id': key, 'manifest': body})
            if method == 'GET' and path.startswith('/v1/artifacts/'):
                key = path.rsplit('/', 1)[1]
                return canonical({'artifact_id': key, 'manifest': self.artifacts[key],
                    'certified': False, 'eligible_for_supply': False})
            if method == 'GET' and path.startswith('/v1/objects/'):
                raw = self.objects[path.rsplit('/', 1)[1]]
                return bytes([raw[0] ^ 1]) + raw[1:] if self.corrupt_readback else raw
            raise CheckFailure('unexpected_memory_store_route')
        def result(self, envelope, stage, receipt=None, error_code=None):
            value = scenario.manager.finalization_result({'operation_id': envelope['operation_id'],
                'payload_sha256': envelope['payload_sha256'], 'stage': stage,
                'receipt': receipt, 'error_code': error_code})
            self.callbacks.append({'stage': stage, 'replayed': value['replayed']})
            return value
    return MemoryClient()


def replay_reuser(seed_reuse):
    """Receipt transport fixture; no fresh import is claimed by these cases."""
    def reuse(job, artifact, raw, directory):
        value = copy.deepcopy(seed_reuse)
        value['binding'] = job['common_binding']
        value['success_lock_sha256'] = job['success_lock']['success_lock_sha256']
        value['archive_sha256'] = 'sha256:' + artifact['object_sha256']
        value['imported_inventory'] = job['selected_output_inventory']
        value['imported_inventory_sha256'] = job['selected_output_inventory_sha256']
        return resign(value)
    return reuse


def negative_controls(h, path, seed):
    value = read_json(path)
    h.check('negative_controls_are_real_preflight_evidence', value.get('schema') == 'test02-negative-audits-v1' and
        value.get('status') == 'PASS' and value.get('simulation') is False and value.get('lean_executed') is True)
    cases = value.get('cases') or []
    h.check('both_negative_controls_present', {x.get('case') for x in cases} == {'missing_target', 'sorry_target'})
    for item in cases:
        receipt = item['receipt']
        h.check(item['case'] + '_real_zero_exit_audit_rejection', receipt.get('exit_code') == 0 and
            receipt.get('outcome') == 'FAIL' and receipt.get('audit', {}).get('status') == 'FAIL' and
            receipt.get('simulation') is False and receipt.get('lean_executed') is True and
            receipt.get('receipt_sha256') == sha(canonical({k: v for k, v in receipt.items() if k != 'receipt_sha256'})))
        h.check(item['case'] + '_different_actual_source', item['source_sha256'] != seed['source_sha256'])
    return cases


def run_faults(h, api, delivery, shared, seed, seed_reuse, fixture, negative_path, root):
    scenarios = []
    def fresh(name, *, base=None, finalize=True, history=False):
        item = Scenario(api, delivery, root/(name + '-' + uuid.uuid4().hex), seed, fixture,
            base=base, finalize=finalize, history=history)
        scenarios.append(item)
        return item
    def remote(name):
        return bare_remote(root/(name + '-' + uuid.uuid4().hex + '.git'))
    reuser = replay_reuser(seed_reuse)
    errors = (ValueError, delivery.Obstruction, api.APIError)

    def f01():
        for variant in ['one_fail', 'missing', 'unknown']:
            sc = fresh('F01-' + variant, finalize=False)
            result = copy.deepcopy(sc.result)
            if variant == 'missing':
                result['compiler_results'].pop('compiler_2')
            else:
                item = result['compiler_results']['compiler_2']
                item.update(outcome='FAIL' if variant == 'one_fail' else 'UNKNOWN', exit_code=1,
                    audit={'status': 'FAIL'}, output_inventory=[], output_inventory_sha256=sha(canonical([])))
                resign(item)
            result.update(outcome='FAIL', selected_files=[])
            sc.manager.finalize_compilation(sc.attempt_id, result)
            view = sc.status()
            h.check(variant + '_no_lock_or_job', view['success_lock']['state'] == 'OPEN' and
                sc.manager.next_finalization()['job'] is None and not view['github_published'])
    h.scenario('F01', 'API state and compiler receipt fixtures', True, f01)

    def f02():
        sc = fresh('F02', finalize=False)
        for field in ['registration_id', 'attempt_id', 'workspace_epoch', 'source_sha256',
                      'target_type_sha256', 'environment_sha256', 'dependency_lock_sha256']:
            result = copy.deepcopy(sc.result)
            item = result['compiler_results']['compiler_2']
            item['binding'] = dict(item['binding'])
            item['binding'][field] = 2 if field == 'workspace_epoch' else ('sha256:' + 'a' * 64 if field.endswith('sha256') else str(uuid.uuid4()))
            resign(item)
            h.rejected('reject_stale_' + field, lambda r=result: shared.validate_compiler_result(r, sc.binding))
        h.check('no_state_promotion', sc.stage() is None and sc.status()['success_lock']['state'] == 'OPEN')
    h.scenario('F02', 'Compiler receipt scope validation fixtures', True, f02)
    def f03():
        for negative in negative_controls(h, negative_path, seed):
            sc = fresh('F03-' + negative['case'], finalize=False)
            result = copy.deepcopy(sc.result)
            rejected_receipt = copy.deepcopy(negative['receipt'])
            rejected_receipt.update(binding=sc.binding, compiler_id='compiler_2',
                job_id='negative-' + uuid.uuid4().hex)
            resign(rejected_receipt)
            result['compiler_results']['compiler_2'] = rejected_receipt
            result.update(outcome='FAIL', selected_files=[])
            sc.manager.finalize_compilation(sc.attempt_id, result)
            view = sc.status()
            h.check(negative['case'] + '_audit_failure_cannot_snap', view['success_lock']['state'] == 'OPEN' and
                sc.manager.next_finalization()['job'] is None and view['artifact'] is None and not view['github_published'])
    h.scenario('F03', 'Actual Netcup negative Lean audit evidence and rebound API receipt fixtures', True, f03)

    def f04():
        sc = fresh('F04')
        lock = sc.status()['success_lock']
        member = sc.envelope['payload']['selected_output_inventory'][0]
        path = sc.manager.staging_root/sc.attempt_id/'binaries'/member['path']
        raw = path.read_bytes()
        path.chmod(0o600)
        path.write_bytes(bytes([raw[0] ^ 1]) + raw[1:])
        h.check('corrupt_durable_staging_blocks_job', sc.manager.next_finalization()['job'] is None and sc.stage() == 'BLOCKED')
        view = sc.status()
        h.check('lock_retained_without_artifact', view['success_lock'] == lock and view['artifact'] is None and not view['github_published'])
    h.scenario('F04', 'Actual isolated durable staging corruption and API rejection', True, f04)

    def f05():
        target, base = remote('F05')
        sc = fresh('F05', base=base)
        client = memory_client(delivery, sc)
        client.fail_writes = 1
        before = copy.deepcopy(sc.envelope)
        h.rejected('store_outage_retains_pending', lambda: delivery.process_job(sc.envelope, client,
            state_dir=sc.delivery_state, reuser=reuser,
            publisher=functools.partial(delivery.publish, remote=target)), (delivery.Obstruction,))
        h.check('no_false_stored_receipt', sc.stage() == 'PENDING' and sc.status()['artifact'] is None)
        client.result(sc.envelope, 'PENDING', error_code='STORE_RETRY')
        package = (sc.delivery_state/sc.attempt_id/'binary.tar').read_bytes()
        sc.reopen()
        with sc.manager.db:
            sc.manager.db.execute('UPDATE finalizations SET next_retry_at=0')
        sc.envelope = sc.manager.next_finalization()['job']
        h.check('restart_keeps_original_outbox', sc.envelope['payload'] == before['payload'] and
            sc.envelope['payload_sha256'] == before['payload_sha256'])
        receipt = delivery.process_job(sc.envelope, client, state_dir=sc.delivery_state, reuser=reuser,
            publisher=functools.partial(delivery.publish, remote=target))
        h.check('recovery_reuses_exact_package', sc.stage() == 'PUBLISHED' and
            (sc.delivery_state/sc.attempt_id/'binary.tar').read_bytes() == package and
            receipt['object_sha256'] == hashlib.sha256(package).hexdigest())
    h.scenario('F05', 'Persistent API restart and injected store outage with isolated Git recovery', True, f05)

    def f06():
        sc = fresh('F06')
        client = memory_client(delivery, sc)
        client.corrupt_readback = True
        raw, manifest = delivery.make_package(sc.envelope['payload'])
        h.rejected('corrupt_store_readback_rejected', lambda: client.store_package(sc.envelope['payload'], raw, manifest), (delivery.Obstruction,))
        h.check('no_reuse_or_publication_receipt', sc.stage() == 'PENDING' and not client.callbacks and sc.status()['artifact'] is None)
    h.scenario('F06', 'Store readback byte corruption transport fixture', True, f06)

    def f07():
        sc = fresh('F07')
        job = sc.envelope['payload']
        client = memory_client(delivery, sc)
        raw, manifest = delivery.make_package(job)
        artifact = client.store_package(job, raw, manifest)
        client.result(sc.envelope, 'STORED', artifact)
        reuse = reuser(job, artifact, raw, sc.delivery_state)
        for field in ['environment_sha256', 'dependency_lock_sha256', 'target_type_sha256']:
            altered = copy.deepcopy(reuse)
            altered[field] = 'sha256:' + 'a' * 64
            resign(altered)
            h.rejected('reuse_rejects_' + field, lambda r=altered: delivery.validate_reuse(r, job, artifact), (delivery.Obstruction,))
        config = delivery.read_config()
        contaminated = sc.root/'contaminated-environment'
        def link_or_copy(source, destination):
            try:
                os.link(source, destination)
            except OSError:
                shutil.copy2(source, destination)
            return destination
        shutil.copytree(config['environment_dir'], contaminated, copy_function=link_or_copy)
        contaminated.chmod(0o755)
        target = contaminated/'deps/Mathlib/Combinatorics/SimpleGraph/Cayley.olean'
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(delivery.selected_members(job)['Mathlib/Combinatorics/SimpleGraph/Cayley.olean'])
        target.chmod(0o444)
        bad_config = {**config, 'environment_dir': str(contaminated)}
        h.rejected('fresh_docker_rejects_cached_target', lambda: delivery.run_reuse(job, artifact, raw,
            sc.delivery_state, config=bad_config), (delivery.Obstruction,))
        h.check('stored_artifact_retained_without_publication', sc.stage() == 'STORED' and not sc.status()['github_published'])
    h.scenario('F07', 'Fresh Docker contaminated cache rejection and reuse scope fixtures', True, f07)

    def f08():
        target, base = remote('F08')
        sc = fresh('F08', base=base)
        client = memory_client(delivery, sc)
        def outage(*args, **kwargs):
            raise delivery.Obstruction('PUBLISHER_RETRY', False)
        h.rejected('publisher_outage_does_not_complete', lambda: delivery.process_job(sc.envelope, client,
            state_dir=sc.delivery_state, reuser=reuser, publisher=outage), (delivery.Obstruction,))
        h.check('outage_retains_stored_and_reuse', sc.stage() == 'REUSE_PASS' and sc.status()['artifact']['state'] == 'STORED')
        client.result(sc.envelope, 'PENDING', error_code='PUBLISHER_RETRY')
        old_lock = sc.envelope['payload']['success_lock']
        receipt = delivery.process_job(sc.envelope, client, state_dir=sc.delivery_state, reuser=reuser,
            publisher=functools.partial(delivery.publish, remote=target))
        h.check('same_job_publishes_after_recovery', sc.stage() == 'PUBLISHED' and
            sc.status()['success_lock'] == old_lock and receipt['readback_verified'])
    h.scenario('F08', 'Injected publisher outage and actual isolated Git retry', True, f08)

    def f09():
        target, base = remote('F09')
        sc = fresh('F09', base=base)
        client = memory_client(delivery, sc)
        pushed = []
        def crash(commit):
            pushed.append(commit)
            raise CrashAfterPush()
        h.rejected('crash_occurs_after_remote_push', lambda: delivery.process_job(sc.envelope, client,
            state_dir=sc.delivery_state, reuser=reuser,
            publisher=functools.partial(delivery.publish, remote=target, after_push=crash)), (CrashAfterPush,))
        h.check('crash_has_remote_commit_but_no_ack', len(pushed) == 1 and sc.stage() == 'REUSE_PASS')
        sc.reopen()
        sc.envelope = sc.manager.next_finalization()['job']
        receipt = delivery.process_job(sc.envelope, client, state_dir=sc.delivery_state, reuser=reuser,
            publisher=functools.partial(delivery.publish, remote=target))
        h.check('restart_acknowledges_same_commit', receipt['commit_sha'] == pushed[0] and sc.stage() == 'PUBLISHED')
        events = sc.status()['events']
        h.check('one_published_event', len([e for e in events if e['event'] == 'GITHUB_BINARY_PUBLISHED']) == 1)
    h.scenario('F09', 'Actual isolated Git push and crash before API acknowledgement', True, f09)

    def f10():
        target, base = remote('F10')
        sc = fresh('F10', base=base)
        client = memory_client(delivery, sc)
        branch = sc.envelope['payload']['branch']
        primitive_git(target, ['update-ref', 'refs/heads/' + branch, base])
        h.rejected('collision_blocks_publish', lambda: delivery.process_job(sc.envelope, client,
            state_dir=sc.delivery_state, reuser=reuser,
            publisher=functools.partial(delivery.publish, remote=target)), (delivery.Obstruction,))
        h.check('existing_ref_untouched', primitive_git(target, ['rev-parse', 'refs/heads/' + branch]).decode().strip() == base)
        client.result(sc.envelope, 'BLOCKED', error_code='BRANCH_COLLISION')
        h.check('collision_visible_without_ack', sc.stage() == 'BLOCKED' and not sc.status()['github_published'])
    h.scenario('F10', 'Actual isolated bare Git branch collision', True, f10)

    def f11():
        target, base = remote('F11')
        sc = fresh('F11', base=base)
        client = memory_client(delivery, sc)
        original = delivery.git
        altered = []
        def tamper(directory, args, *positional, **kwargs):
            result = original(directory, args, *positional, **kwargs)
            if Path(directory).name.startswith('readback-') and args[0] == 'show' and args[1].endswith('/binary.tar'):
                altered.append(True)
                return bytes([result[0] ^ 1]) + result[1:]
            return result
        delivery.git = tamper
        try:
            h.rejected('altered_remote_readback_rejected', lambda: delivery.process_job(sc.envelope, client,
                state_dir=sc.delivery_state, reuser=reuser,
                publisher=functools.partial(delivery.publish, remote=target)), (delivery.Obstruction,))
        finally:
            delivery.git = original
        h.check('transport_fixture_was_exercised', bool(altered))
        h.check('no_false_publication_ack', sc.stage() == 'REUSE_PASS' and not sc.status()['github_published'])
    h.scenario('F11', 'Actual bare Git fetch with corrupted readback transport fixture', True, f11)

    def f12():
        target, base = remote('F12')
        sc = fresh('F12', base=base, history=True)
        client = memory_client(delivery, sc)
        receipt = delivery.process_job(sc.envelope, client, state_dir=sc.delivery_state, reuser=reuser,
            publisher=functools.partial(delivery.publish, remote=target))
        before = sc.status()
        h.check('registration_replay_original', sc.manager.mutate('RESET_TARGET', sc.register_body) ==
            (sc.register_code, sc.registration))
        h.check('feed_replay_original', sc.manager.mutate('FEED', sc.feed_body) == (sc.feed_code, sc.accepted))
        replay = client.result(sc.envelope, 'PUBLISHED', receipt)
        h.check('publication_callback_replay_original', replay['replayed'] is True)
        sc.reopen()
        after = sc.status()
        h.check('restart_preserves_all_terminal_bindings', all(after[k] == before[k] for k in
            ['success_lock', 'artifact', 'reuse_receipt', 'publication', 'autonomy']))
        historical = sc.manager.status(sc.historical_request)
        h.check('historical_obstruction_not_promoted', historical['attempt']['state'] == 'BLOCKED' and
            historical['attempt']['outcome'] == 'UNKNOWN' and historical['success_lock']['state'] == 'OPEN' and
            historical['artifact'] is None and not historical['github_published'])
        h.check('one_terminal_event', len([e for e in after['events'] if e['event'] == 'GITHUB_BINARY_PUBLISHED']) == 1)
    h.scenario('F12', 'Actual API persistence and request callback replay with isolated Git', True, f12)

    def f13():
        sc = fresh('F13')
        job = sc.envelope['payload']
        raw, _ = delivery.make_package(job)
        h.rejected('json_only_rejected', lambda: delivery.validate_package(b'{"dummy":true}', job), (delivery.Obstruction,))
        h.rejected('trailing_archive_bytes_rejected', lambda: delivery.validate_package(raw + b'x', job), (delivery.Obstruction,))
        h.rejected('oversize_archive_rejected', lambda: delivery.validate_package(b'x' * (delivery.MAX_PACKAGE + 1), job), (delivery.Obstruction,))
        altered = copy.deepcopy(job)
        altered['selected_files'] = [item for item in altered['selected_files'] if not item['path'].endswith('.olean')]
        altered['selected_output_inventory'] = shared.inventory(altered['selected_files'])
        altered['selected_output_inventory_sha256'] = sha(canonical(altered['selected_output_inventory']))
        h.rejected('missing_olean_rejected', lambda: delivery.make_package(altered), (delivery.Obstruction,))
        invalid = io.BytesIO()
        with tarfile.open(fileobj=invalid, mode='w') as archive:
            item = tarfile.TarInfo('../escape')
            item.size = 1
            archive.addfile(item, io.BytesIO(b'x'))
        h.rejected('path_traversal_rejected', lambda: delivery.validate_package(invalid.getvalue(), job), (delivery.Obstruction,))
        h.check('no_storage_admission', sc.stage() == 'PENDING' and sc.status()['artifact'] is None)
    h.scenario('F13', 'Actual package parser and member validation fixtures', True, f13)

    def f14():
        sc = fresh('F14', finalize=False)
        result = copy.deepcopy(sc.result)
        result['simulation'] = True
        h.rejected('dummy_result_cannot_pass', lambda: shared.validate_compiler_result(result, sc.binding))
        from http.server import ThreadingHTTPServer
        server = ThreadingHTTPServer(('127.0.0.1', 0), api.Handler)
        server.manager = sc.manager
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            for token, label in [(None, 'missing'), (sc.manager.api_token, 'leaner')]:
                request = urllib.request.Request('http://127.0.0.1:' + str(server.server_port) + '/internal/finalizations/result',
                    data=b'{}', headers={'Content-Type': 'application/json', **({'Authorization': 'Bearer ' + token} if token else {})}, method='POST')
                try:
                    response = opener.open(request, timeout=5)
                    code = response.status
                    response.close()
                except urllib.error.HTTPError as error:
                    code = error.code
                    error.close()
                h.check(label + '_credential_cannot_publish', code == 401)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)
        h.check('no_lock_or_publication_from_claim', sc.stage() is None and sc.status()['success_lock']['state'] == 'OPEN')
    h.scenario('F14', 'Actual loopback HTTP authorization and dummy receipt rejection', True, f14)
    for scenario in scenarios:
        scenario.close()


def main():
    if socket.gethostname().split('.')[0] != HOST or os.getuid() != 0:
        raise SystemExit('TEST02_FAULTS_REFUSED: authorized Netcup root required')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed-job', type=Path, required=True)
    parser.add_argument('--reuse-receipt', type=Path, required=True)
    parser.add_argument('--negative-audits', type=Path, default=os.environ.get('TEST02_NEGATIVE_AUDITS_PATH'))
    args = parser.parse_args()
    report = {'schema': 'test02-fault-report-v1', 'status': 'RUNNING', 'started_at': now(),
        'source_revision': os.environ.get('TEST02_PROVIDER_COMMIT', os.environ.get('TESTBOKE_PROVIDER_COMMIT')),
        'checks': [], 'scenarios': [], 'real_seed_verified': False,
        'scope': 'Isolated API persistence and fault transports with actual bare Git and retained real Lean audit evidence',
        'actual_git_scope': 'ISOLATED_BARE_REMOTES', 'github_published': False,
        'proof_verified': False, 'certified_admission': False,
        'rebound_receipts_are_transport_fixtures': True, 'live_verified_results_modified': False}
    destination = os.environ.get('TEST02_FAULT_REPORT_PATH')
    h = Harness(report)
    try:
        if not destination or args.negative_audits is None:
            raise CheckFailure('report_and_negative_audits_paths_required')
        # Application modules are imported only after the Netcup/root guard.
        import api
        import delivery
        import shared
        seed = read_json(args.seed_job, MAX_SEED_JSON)
        reuse = read_json(args.reuse_receipt)
        envelope = {'operation_id': seed['attempt_id'], 'payload_sha256': sha(canonical(seed)), 'payload': seed}
        delivery.validate_job(envelope)
        h.check('seed_source_revision', seed['provider_commit'] == report['source_revision'])
        h.check('seed_has_genuine_paired_lean_results', all(x['lean_executed'] is True and
            x['simulation'] is False and x['outcome'] == 'PASS' for x in seed['compiler_results'].values()))
        h.check('seed_reuse_is_real', reuse.get('lean_executed') is True and reuse.get('simulation') is False and
            reuse.get('import_pass') is True and reuse.get('target_rebuilt') is False and
            reuse.get('binding') == seed['common_binding'])
        report['real_seed_verified'] = True
        report['seed_binding'] = {'registration_id': seed['registration_id'], 'attempt_id': seed['attempt_id'],
            'source_sha256': seed['source_sha256'], 'success_lock_sha256': seed['success_lock']['success_lock_sha256'],
            'selected_output_inventory_sha256': seed['selected_output_inventory_sha256']}
        fixture = read_json(HERE.parents[1]/'spec/testbase/test01-mixed-feed/fixture.json')
        with tempfile.TemporaryDirectory(prefix='test02-faults-', dir='/opt/spinal-test02') as temporary:
            run_faults(h, api, delivery, shared, seed, reuse, fixture, args.negative_audits, Path(temporary))
        h.check('all_fourteen_scenarios_recorded', [x['id'] for x in report['scenarios']] == ['F' + str(n).zfill(2) for n in range(1, 15)])
        report['status'] = 'PASS' if all(x['status'] == 'PASS' for x in report['scenarios']) else 'FAIL'
    except CheckFailure as error:
        report.update(status='FAIL', failure={'kind': 'CHECK_FAILED', 'check': str(error)})
    except Exception as error:
        report.update(status='FAIL', failure={'kind': 'HARNESS_OBSTRUCTION', 'exception_type': type(error).__name__})
    report['finished_at'] = now()
    report['checks_passed'] = sum(x['passed'] for x in report['checks'])
    try:
        if not destination:
            raise CheckFailure('report_path_required')
        path = Path(destination)
        if not path.is_absolute() or path.is_symlink():
            raise CheckFailure('report_path')
        write_json(path, report)
    except Exception:
        report.update(status='FAIL', failure={'kind': 'REPORT_WRITE_FAILED'})
    projected = {key: report[key] for key in ['schema', 'status', 'source_revision', 'scenarios',
        'real_seed_verified', 'actual_git_scope', 'github_published', 'proof_verified', 'certified_admission',
        'rebound_receipts_are_transport_fixtures', 'live_verified_results_modified', 'checks_passed']}
    projected['checks'] = len(report['checks'])
    if 'failure' in report:
        projected['failure'] = report['failure']
    print('TEST02_FAULT_REPORT=' + json.dumps(projected, sort_keys=True))
    return 0 if report['status'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())

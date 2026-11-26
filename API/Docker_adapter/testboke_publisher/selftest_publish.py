#!/usr/bin/env python3
"""Netcup-only publisher regression using temporary bare Git, never GitHub."""
import copy
import datetime
import hashlib
import importlib.util
import json
import os
import pathlib
import socket
import tempfile


def main():
    if socket.gethostname().split('.')[0] != 'v2202607376101477840' or os.getuid() != 0:
        raise SystemExit('TESTBOKE_PUBLISHER_TEST_REFUSED: authorized Netcup root required')
    root = pathlib.Path(__file__).resolve().parent
    spec = importlib.util.spec_from_file_location('testboke_publisher_under_test', root/'publisher.py')
    publisher = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(publisher)
    report = {'schema': 'testboke-publisher-test-v1', 'status': 'RUNNING', 'checks': [],
              'simulation': True, 'lean_executed': False, 'proof_verified': False,
              'github_contacted': False, 'persistent_lab_state_changed': False,
              'started_at': datetime.datetime.now(datetime.timezone.utc).isoformat()}

    def check(name, passed):
        report['checks'].append({'check': name, 'passed': bool(passed)})
        if not passed:
            raise ValueError(name)

    def make_envelope(base, registration, attempt):
        source = '-- DUMMY publisher regression; this text is never executed.\nexample : True := by trivial\n'
        source_hash = 'sha256:' + hashlib.sha256(source.encode()).hexdigest()
        branch = 'test/case016-' + registration
        identity = {'schema': 'dummy-leaner-registration-v1', 'registration_id': registration,
                    'prompt_id': 'publisher-regression', 'worker_id': 'netcup-dummy-compiler-pair-v1',
                    'target_id': 'CASE016', 'repository': 'randogelist/Testboke', 'base_branch': 'main',
                    'base_commit': base, 'branch': branch, 'provider_commit': '1'*40}
        results = {name: {'attempt_id': attempt, 'source_sha256': source_hash, 'outcome': 'PASS'}
                   for name in ['compiler_1', 'compiler_2']}
        lock = {'state': 'SNAPPED', 'registration_id': registration, 'workspace_epoch': 1,
                'source_revision': 12, 'source_sha256': source_hash, 'attempt_id': attempt,
                'compiler_results': results, 'snapped_at': '2026-11-26T00:00:00+00:00', 'simulation': True}
        payload = {'schema': 'dummy-compiler-artifact-v1', 'target_id': 'CASE016',
                   'registration_id': registration, 'workspace_epoch': 1, 'source_revision': 12,
                   'source_sha256': source_hash, 'attempt_id': attempt, 'source_utf8': source,
                   'compiler_results': results, 'success_lock': lock,
                   'simulation': True, 'lean_executed': False, 'proof_verified': False}
        raw = publisher.canonical(payload)
        metadata = {'kind': 'DUMMY_SUCCESS_SNAPSHOT', 'target_id': 'CASE016',
                    **{name: payload[name] for name in ['registration_id', 'workspace_epoch', 'source_revision',
                                                      'source_sha256', 'attempt_id']}}
        manifest = {'schema': 'binary-artifact-manifest-v1', 'classification': 'DUMMY',
                    'object_sha256': publisher.checksum(raw), 'size_bytes': len(raw),
                    'media_type': 'application/json', 'metadata': metadata}
        job = {'schema': 'testboke-publication-job-v1', 'repository': 'randogelist/Testboke',
               'base_branch': 'main', 'base_commit': base, 'branch': branch, 'provider_commit': '1'*40,
               'registration_id': registration, 'workspace_epoch': 1, 'source_revision': 12,
               'attempt_id': attempt, 'source_sha256': source_hash, 'source_utf8': source,
               'leaner': {'prompt_id': identity['prompt_id'], 'worker_id': identity['worker_id'],
                          'registration_binding_sha256': 'sha256:' + publisher.checksum(publisher.canonical(identity)),
                          'identity': identity}, 'success_lock': lock, 'compiler_results': results,
               'artifact': {'artifact_id': publisher.checksum(publisher.canonical(manifest)),
                            'object_sha256': publisher.checksum(raw), 'size_bytes': len(raw), 'manifest': manifest},
               'created_at': '2026-11-26T00:00:01+00:00'}
        return {'publication_id': attempt, 'payload_sha256': 'sha256:' + publisher.checksum(publisher.canonical(job)),
                'payload': job}

    def invalid(envelope, mutation):
        value = copy.deepcopy(envelope)
        mutation(value['payload'])
        value['payload_sha256'] = 'sha256:' + publisher.checksum(publisher.canonical(value['payload']))
        try:
            publisher.validate_job(value)
        except publisher.Obstruction as error:
            return error.permanent
        return False

    original_remote, original_state = publisher.REMOTE, publisher.STATE
    try:
        with tempfile.TemporaryDirectory(prefix='spinal-publisher-regression-') as temporary:
            directory = pathlib.Path(temporary)
            remote = directory/'remote.git'; remote.mkdir()
            state = directory/'state'; state.mkdir()
            publisher.REMOTE, publisher.STATE = str(remote), state
            publisher.git(remote, ['init', '--bare', '-q'])
            tree = publisher.git(remote, ['mktree'], b'').decode().strip()
            fixed = {'GIT_AUTHOR_NAME': 'Publisher Test', 'GIT_AUTHOR_EMAIL': 'test@localhost',
                     'GIT_COMMITTER_NAME': 'Publisher Test', 'GIT_COMMITTER_EMAIL': 'test@localhost',
                     'GIT_AUTHOR_DATE': '@1795651200 +0000', 'GIT_COMMITTER_DATE': '@1795651200 +0000'}
            base = publisher.git(remote, ['commit-tree', tree], b'Private temporary test base\n', fixed).decode().strip()
            publisher.git(remote, ['update-ref', 'refs/heads/main', base])
            publisher.git(remote, ['symbolic-ref', 'HEAD', 'refs/heads/main'])
            envelope = make_envelope(base, '11111111-1111-4111-8111-111111111111',
                                     '22222222-2222-4222-8222-222222222222')
            job, stamp = publisher.validate_job(envelope)
            check('valid_job_binding', job['base_commit'] == base)
            first = publisher.publish(job, envelope['payload_sha256'], stamp)
            check('first_publication_readback', first['readback_verified'] is True and
                  first['base_commit'] == base and first['branch'] == job['branch'])
            # No API callback has occurred: retry is the crash-after-push recovery path.
            second = publisher.publish(job, envelope['payload_sha256'], stamp)
            check('crash_after_push_recomputes_same_receipt', second == first)
            actual = publisher.git(remote, ['rev-parse', 'refs/heads/' + job['branch']]).decode().strip()
            check('retry_does_not_advance_branch', actual == first['commit_sha'])
            check('main_is_unchanged', publisher.git(remote, ['rev-parse', 'refs/heads/main']).decode().strip() == base)
            check('source_hash_mismatch_rejected', invalid(envelope, lambda value: value.update(source_utf8='different')))
            check('wrong_repository_rejected', invalid(envelope, lambda value: value.update(repository='randogelist/Elsewhere')))
            check('wrong_branch_rejected', invalid(envelope, lambda value: value.update(branch='main')))
            check('missing_second_compiler_rejected', invalid(envelope, lambda value: value['compiler_results'].pop('compiler_2')))
            check('failed_second_compiler_rejected', invalid(envelope, lambda value: value['compiler_results']['compiler_2'].update(outcome='FAIL')))
            check('wrong_identity_binding_rejected', invalid(envelope, lambda value: value['leaner'].update(prompt_id='different')))
            collision = make_envelope(base, '33333333-3333-4333-8333-333333333333',
                                      '44444444-4444-4444-8444-444444444444')
            collision_job, collision_stamp = publisher.validate_job(collision)
            publisher.git(remote, ['update-ref', 'refs/heads/' + collision_job['branch'], base])
            blocked = False
            try:
                publisher.publish(collision_job, collision['payload_sha256'], collision_stamp)
            except publisher.Obstruction as error:
                blocked = error.permanent and error.code == 'BRANCH_COLLISION'
            check('occupied_branch_blocks_publication', blocked)
            check('occupied_branch_remains_unchanged',
                  publisher.git(remote, ['rev-parse', 'refs/heads/' + collision_job['branch']]).decode().strip() == base)
            report['status'] = 'PASS'
    except Exception as error:
        report['status'] = 'FAIL'
        report['failure'] = {'kind': 'PUBLISHER_REGRESSION_FAILED', 'exception_type': type(error).__name__}
        if isinstance(error, publisher.Obstruction):
            report['failure']['error_code'] = error.code
    finally:
        publisher.REMOTE, publisher.STATE = original_remote, original_state
    report['finished_at'] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    report['checks_passed'] = sum(item['passed'] for item in report['checks'])
    destination = os.environ.get('TESTBOKE_PUBLISHER_REPORT_PATH')
    if destination:
        pathlib.Path(destination).write_text(json.dumps(report, indent=2) + '\n')
    print('TESTBOKE_PUBLISHER_TEST_REPORT=' + json.dumps(report, sort_keys=True))
    return 0 if report['status'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())

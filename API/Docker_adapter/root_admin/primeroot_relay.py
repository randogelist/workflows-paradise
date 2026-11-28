"""Run or recover the single pinned prime-root experiment on the designated relay."""
import hashlib
import json
import os
import pwd
import re
import socket
import stat
import subprocess
from pathlib import Path

import primeroot_ci
import relay


OPERATION = 'RUN_BITCOIN_PRIMEROOT_1081'
HERE = Path(__file__).resolve().parent
WORKER_STAGES = {'compiler-image', 'nonroot-required', 'arguments', 'manifest', 'source-digest',
                 'canonical-json', 'compiler-version', 'compile', 'binary-size', 'experiment',
                 'output-encoding', 'worker'}


def read_request():
    fd = os.open(HERE / 'primeroot_request.json', os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, 'rb') as stream:
        relay.require(stat.S_ISREG(os.fstat(stream.fileno()).st_mode), 'REQUEST_NOT_REGULAR')
        raw = stream.read(4097)
    relay.require(len(raw) <= 4096, 'REQUEST_TOO_LARGE')
    request = json.loads(raw, object_pairs_hook=relay.unique_object)
    fields = {'schema', 'operation', 'request_id', 'enabled', 'source_revision'}
    relay.require(isinstance(request, dict) and set(request) in (fields, fields | {'observe_only'}) and
                  request['schema'] == 'user-root-admin-request-v1' and request['operation'] == OPERATION and
                  request['request_id'] == primeroot_ci.JOB and type(request['enabled']) is bool and
                  type(request.get('observe_only', False)) is bool, 'INVALID_PRIMEROOT_REQUEST')
    revision = request['source_revision']
    relay.require((revision is None and not request['enabled']) or
                  (isinstance(revision, str) and relay.HEX40.fullmatch(revision)), 'INVALID_PRIMEROOT_PIN')
    return request, hashlib.sha256(raw).hexdigest()


def verify_context(revision):
    commit = os.environ.get('GITHUB_SHA', '')
    run = os.environ.get('GITHUB_RUN_ID', '')
    attempt = os.environ.get('GITHUB_RUN_ATTEMPT', '')
    relay.require(socket.gethostname().split('.')[0] == primeroot_ci.HOST and
                  os.getuid() == os.geteuid() != 0 and pwd.getpwuid(os.getuid()).pw_name == 'spinal-runner',
                  'DESIGNATED_NETCUP_RUNNER_REQUIRED')
    relay.require(os.environ.get('GITHUB_REPOSITORY') == 'randogelist/workflows-paradise' and
                  os.environ.get('GITHUB_REF') == 'refs/heads/main' and
                  os.environ.get('GITHUB_EVENT_NAME') in {'push', 'workflow_dispatch'} and
                  relay.HEX40.fullmatch(commit) and re.fullmatch('[0-9]{1,24}', run) and
                  re.fullmatch('[0-9]{1,12}', attempt), 'INVALID_CI_CONTEXT')
    git = ['git', '-C', str(HERE)]
    head = subprocess.check_output(git + ['rev-parse', 'HEAD'], stderr=subprocess.DEVNULL, timeout=10)
    relay.require(head.strip() == commit.encode('ascii'), 'CHECKOUT_REVISION_MISMATCH')
    ancestor = subprocess.run(git + ['merge-base', '--is-ancestor', revision, commit],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
    relay.require(ancestor.returncode == 0, 'SOURCE_IS_NOT_ANCESTOR')
    for name in ('primeroot_relay.py', 'primeroot_ci.py', 'primeroot_verify.py'):
        primeroot_ci.pinned(revision, name)
    # The shared administrative client is taken from the triggering provider checkout.
    primeroot_ci.pinned(commit, 'relay.py')
    return {'relay_commit': commit, 'github_run_id': run, 'github_run_attempt': attempt}


def worker_failure(result):
    diagnostic = relay.failure_projection(result)
    for stream in ('stdout', 'stderr'):
        for line in result[stream].splitlines():
            if len(line) > 512:
                continue
            marker, _, raw = line.partition('=')
            if marker not in {'PRIMEROOT1081', 'PRIMEROOT1081_ERROR'}:
                continue
            try:
                value = json.loads(raw, object_pairs_hook=relay.unique_object)
            except (ValueError, relay.Obstruction):
                continue
            if (isinstance(value, dict) and set(value) == {'schema', 'stage', 'exit'} and
                    value['schema'] == 'primeroot1081.worker.v1' and
                    isinstance(value['stage'], str) and value['stage'] in WORKER_STAGES and
                    type(value['exit']) is int and -128 <= value['exit'] <= 255):
                diagnostic['worker'] = {'stage': value['stage'], 'exit': value['exit']}
    return diagnostic


def checked_probe(client):
    probe = {'request_id': primeroot_ci.JOB + '-root-check', 'argv': ['/usr/bin/id', '-u'],
             'cwd': '/root', 'timeout_seconds': 10}
    code, _ = client.http('GET', '/admin/v1/jobs/' + probe['request_id'], authenticated=False)
    relay.require(code == 401, 'ADMIN_AUTHENTICATION_GATE_FAILED')
    accepted = client.submit(probe)
    result = client.observe(accepted, 45)
    relay.require(result['state'] == 'SUCCEEDED' and result['exit_code'] == 0 and
                  result['timed_out'] is False and result['output_truncated'] is False and
                  result['stdout'].strip() == '0', 'ROOT_EXECUTION_PROBE_FAILED')
    relay.require(client.submit(probe) == accepted, 'ROOT_PROBE_REPLAY_MISMATCH')
    return accepted['request_sha256']


def main():
    receipt = {'operation': OPERATION, 'state': 'OBSTRUCTED', 'primeroot_verified': False}
    stage = 'request'
    try:
        request, digest = read_request()
        receipt.update(request_id=request['request_id'], request_file_sha256=digest,
                       source_revision=request['source_revision'])
        if not request['enabled']:
            receipt['state'] = 'DISABLED'
            print('PRIMEROOT_RELAY=' + json.dumps(receipt, sort_keys=True))
            return 0
        stage = 'source-binding'
        receipt.update(verify_context(request['source_revision']))
        body = primeroot_ci.build_body(request)
        relay.require(set(body) == {'argv', 'cwd', 'timeout_seconds', 'request_id'} and
                      body['request_id'] == primeroot_ci.JOB and len(relay.canonical(body)) <= 32768,
                      'INVALID_FIXED_JOB')
        stage = 'admin-access'
        client = relay.Client(relay.read_token(), relay.read_port())
        digest = hashlib.sha256(relay.canonical(body)).hexdigest()
        receipt.update(request_sha256=digest, observe_only=request.get('observe_only', False))
        if receipt['observe_only']:
            stage = 'observe'
            result = client.saved_job({'request_id': primeroot_ci.JOB, 'request_sha256': digest,
                                       'state': 'QUEUED'})
        else:
            stage = 'probe'
            receipt['root_probe_request_sha256'] = checked_probe(client)
            stage = 'submit'
            accepted = client.submit(body)
            stage = 'observe'
            result = client.observe(accepted, 660)
        receipt.update(job_state=result['state'], exit_code=result['exit_code'],
                       timed_out=result['timed_out'], output_truncated=result['output_truncated'])
        if (result['state'] != 'SUCCEEDED' or result['exit_code'] != 0 or
                result['timed_out'] or result['output_truncated']):
            receipt['diagnostic'] = worker_failure(result)
            raise relay.Obstruction('NUMERICAL_JOB_INCOMPLETE')
        stage = 'artifact-verification'
        hashes = primeroot_ci.finish(result, request, dict(receipt))
        relay.require(isinstance(hashes, dict) and set(hashes) == {'binary_sha256', 'receipt_sha256'} and
                      all(isinstance(h, str) and relay.HEX64.fullmatch(h) for h in hashes.values()),
                      'INVALID_ARTIFACT_EVIDENCE')
        receipt.update(hashes, state='SUCCEEDED', primeroot_verified=True)
    except relay.Obstruction as error:
        # The shared client raises Obstruction only with fixed public status codes.
        code = str(error)
        receipt.update(failed_stage=stage, error=code if re.fullmatch('[A-Z][A-Z0-9_]{1,80}', code)
                       else 'OBSTRUCTED')
    except Exception:
        # Parsing, subprocess and filesystem errors may contain returned bytes.
        receipt.update(failed_stage=stage, error='PRIMEROOT_RELAY_FAILED')
    print('PRIMEROOT_RELAY=' + json.dumps(receipt, sort_keys=True))
    return 0 if receipt['primeroot_verified'] else 1


if __name__ == '__main__':
    raise SystemExit(main())

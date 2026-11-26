#!/usr/bin/env python3
"""HTTP-only persistent artifact-store checks; execute on Netcup only."""
import argparse
import datetime
import hashlib
import json
import os
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

SCHEMA = 'binary-store-test-report-v1'
MAX_RESPONSE = 4 * 1024 * 1024


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')


def read_token(variable):
    with Path(os.environ[variable]).open('rb') as stream:
        raw = stream.read(4097).strip()
    if not 32 <= len(raw) <= 4096 or any(byte < 33 or byte > 126 for byte in raw):
        raise ValueError('Invalid scoped store credential')
    return raw.decode('ascii')


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class CheckFailure(Exception):
    pass


class StoreClient:
    def __init__(self, origin, read_token_value, write_token_value=None):
        parsed = urllib.parse.urlsplit(origin)
        try:
            port = parsed.port
        except ValueError:
            raise ValueError('Invalid store port') from None
        if (parsed.scheme not in {'http', 'https'} or
                parsed.hostname not in {'127.0.0.1', 'localhost', '::1'} or
                parsed.username is not None or parsed.password is not None or
                parsed.path or parsed.query or parsed.fragment or parsed.netloc.endswith(':') or
                '?' in origin or '#' in origin or any(c.isspace() for c in origin) or
                (port is not None and not 1 <= port <= 65535)):
            raise ValueError('STORE_URL must be an exact loopback HTTP origin')
        self.origin = origin
        self.tokens = {'read': read_token_value, 'write': write_token_value}
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())

    def request(self, method, path, raw=None, credential='read', media_type='application/json'):
        headers = {'Accept': 'application/json'}
        if credential is not None:
            token = self.tokens[credential]
            if token is None:
                raise ValueError('Required store credential is unavailable')
            headers['Authorization'] = 'Bearer ' + token
        if raw is not None:
            headers['Content-Type'] = media_type
        request = urllib.request.Request(self.origin + path, data=raw, headers=headers, method=method)
        try:
            response = self.opener.open(request, timeout=5)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            status = response.status
            body = response.read(MAX_RESPONSE + 1)
        if len(body) > MAX_RESPONSE:
            raise CheckFailure('store_response_size_limit')
        return status, body

    def json(self, method, path, value=None, credential='read', raw=None,
             media_type='application/json'):
        if value is not None:
            raw = canonical(value)
        status, body = self.request(method, path, raw, credential, media_type)
        result = json.loads(body.decode('utf-8'))
        if not isinstance(result, dict):
            raise CheckFailure('store_object_response_required')
        return status, result


def write_report(path, report):
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=path.name + '.', dir=path.parent)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, 'w', encoding='utf-8') as stream:
            stream.write(json.dumps(report, indent=2) + '\n')
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def payload(nonce):
    # Includes every byte value, embedded NULs and a per-run nonsecret marker.
    return bytes(range(256)) * 16 + b'\x00DUMMY_BINARY_STORE_TEST\xff\x00' + nonce.encode('ascii')


class Checks:
    def __init__(self, report):
        self.report = report

    def check(self, name, passed, **details):
        record = {'check': name, 'passed': bool(passed)}
        if details:
            record['details'] = details
        self.report['checks'].append(record)
        if not passed:
            raise CheckFailure(name)

    def error(self, name, response, expected_status, expected_code):
        status, value = response
        self.check(name, status == expected_status and
                   value.get('error', {}).get('code') == expected_code,
                   http_status=status, expected_code=expected_code)


def verify_artifact(client, checks, expected, label):
    code, value = client.json('GET', '/v1/artifacts/' + expected['artifact_id'])
    checks.check(label + '_manifest_read', code == 200 and
                 value.get('artifact_id') == expected['artifact_id'] and
                 value.get('manifest') == expected['manifest'])
    checks.check(label + '_not_certified', value.get('certified') is False and
                 value.get('eligible_for_supply') is False)
    code, raw = client.request('GET', '/v1/objects/' + expected['object_sha256'])
    checks.check(label + '_download', code == 200 and len(raw) == expected['size_bytes'])
    checks.check(label + '_download_sha256', hashlib.sha256(raw).hexdigest() == expected['object_sha256'])
    checks.check(label + '_all_binary_bytes_retained', raw == payload(expected['test_nonce']))


def full_run(client, checks):
    nonce = uuid.uuid4().hex
    raw = payload(nonce)
    object_hash = hashlib.sha256(raw).hexdigest()
    object_path = '/v1/objects/' + object_hash
    manifest = {'schema': 'binary-artifact-manifest-v1', 'classification': 'DUMMY',
                'object_sha256': object_hash, 'size_bytes': len(raw),
                'media_type': 'application/octet-stream',
                'metadata': {'kind': 'BINARY_STORE_ROUNDTRIP_TEST', 'test_nonce': nonce}}
    artifact_id = hashlib.sha256(canonical(manifest)).hexdigest()
    code, health = client.json('GET', '/healthz', credential=None)
    checks.check('store_health', code == 200 and health.get('status') == 'ok' and
                 health.get('service') == 'binary-store' and health.get('certified_admission') is False)
    checks.error('store_authentication_required', client.json('GET', '/v1/artifacts?limit=1', credential=None),
                 401, 'UNAUTHENTICATED')
    checks.error('read_credential_cannot_upload',
                 client.json('PUT', object_path, raw=raw, media_type='application/octet-stream'),
                 403, 'READ_ONLY_CREDENTIAL')
    checks.error('read_credential_cannot_register_manifest',
                 client.json('POST', '/v1/artifacts', manifest), 403, 'READ_ONLY_CREDENTIAL')
    checks.error('wrong_object_hash_rejected',
                 client.json('PUT', object_path, raw=raw + b'x', credential='write',
                             media_type='application/octet-stream'), 422, 'HASH_MISMATCH')
    missing = dict(manifest, object_sha256=hashlib.sha256(('missing-' + nonce).encode()).hexdigest())
    checks.error('missing_object_manifest_rejected',
                 client.json('POST', '/v1/artifacts', missing, credential='write'),
                 404, 'OBJECT_NOT_FOUND')
    code, uploaded = client.json('PUT', object_path, raw=raw, credential='write',
                                 media_type='application/octet-stream')
    checks.check('binary_upload_created', code == 201 and uploaded.get('sha256') == object_hash and
                 uploaded.get('size_bytes') == len(raw) and uploaded.get('already_present') is False)
    checks.check('binary_upload_not_certified', uploaded.get('certified') is False and
                 uploaded.get('eligible_for_supply') is False)
    code, duplicate = client.json('PUT', object_path, raw=raw, credential='write',
                                  media_type='application/octet-stream')
    checks.check('binary_upload_deduplicated', code == 200 and duplicate.get('sha256') == object_hash and
                 duplicate.get('already_present') is True)
    checks.error('existing_object_still_requires_matching_upload_hash',
                 client.json('PUT', object_path, raw=raw + b'x', credential='write',
                             media_type='application/octet-stream'), 422, 'HASH_MISMATCH')
    checks.error('manifest_size_must_match_stored_bytes',
                 client.json('POST', '/v1/artifacts', dict(manifest, size_bytes=len(raw) + 1), credential='write'),
                 409, 'OBJECT_INTEGRITY_FAILED')
    code, registered = client.json('POST', '/v1/artifacts', manifest, credential='write')
    checks.check('immutable_manifest_created', code == 201 and registered.get('artifact_id') == artifact_id and
                 registered.get('manifest') == manifest)
    code, replay = client.json('POST', '/v1/artifacts', manifest, credential='write')
    checks.check('manifest_retry_same_identity', code == 200 and replay == registered)
    certified = dict(manifest, classification='CERTIFIED')
    checks.error('certified_admission_rejected',
                 client.json('POST', '/v1/artifacts', certified, credential='write'),
                 422, 'CERTIFIED_ADMISSION_DISABLED')
    changed = dict(manifest, classification='UNVERIFIED',
                   metadata={'kind': 'BINARY_STORE_ROUNDTRIP_TEST_CHANGED', 'test_nonce': nonce})
    changed_id = hashlib.sha256(canonical(changed)).hexdigest()
    code, altered = client.json('POST', '/v1/artifacts', changed, credential='write')
    checks.check('changed_manifest_has_distinct_identity', code == 201 and
                 altered.get('artifact_id') == changed_id and changed_id != artifact_id)
    checks.check('unverified_partition_not_certified', altered.get('certified') is False and
                 altered.get('eligible_for_supply') is False and
                 altered.get('manifest', {}).get('classification') == 'UNVERIFIED')
    code, catalog = client.json('GET', '/v1/artifacts?limit=100')
    checks.check('catalog_lists_new_artifacts', code == 200 and
                 {artifact_id, changed_id}.issubset({item.get('artifact_id') for item in catalog.get('artifacts', [])}))
    checks.check('catalog_certified_admission_disabled', catalog.get('certified_admission') is False)
    expected = {'artifact_id': artifact_id, 'object_sha256': object_hash, 'size_bytes': len(raw),
                'manifest': manifest, 'test_nonce': nonce}
    verify_artifact(client, checks, expected, 'initial')
    checks.report['artifact_binding'] = expected
    checks.report['e2e_pass'] = True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify-history', type=Path, metavar='REPORT')
    args = parser.parse_args()
    report_path = Path(os.environ.get('STORE_REPORT_PATH', str(args.verify_history or '')))
    if not os.environ.get('STORE_REPORT_PATH') and not args.verify_history:
        raise SystemExit('STORE_REPORT_PATH is required')
    if args.verify_history:
        report = json.loads(args.verify_history.read_text())
        if report.get('schema') != SCHEMA or report.get('e2e_pass') is not True:
            raise SystemExit('Completed store report is required')
    else:
        report = {'schema': SCHEMA, 'started_at': now(), 'checks': [], 'status': 'RUNNING',
                  'simulation': True, 'lean_executed': False, 'proof_verified': False,
                  'certified_admission': False, 'e2e_pass': False,
                  'scope': 'Persistent arbitrary-byte storage and immutable unverified catalog; no proof admission.'}
    checks = Checks(report)
    try:
        client = StoreClient(os.environ.get('STORE_URL', 'http://127.0.0.1:19437'),
                             read_token('STORE_READ_TOKEN_FILE'), read_token('STORE_WRITE_TOKEN_FILE'))
        if args.verify_history:
            verify_artifact(client, checks, report['artifact_binding'], 'restart')
            report['history_verification'] = {'status': 'PASS', 'verified_at': now(),
                                               'artifact_id': report['artifact_binding']['artifact_id']}
        else:
            full_run(client, checks)
        report['status'] = 'PASS'
    except CheckFailure as error:
        report['status'] = 'FAIL'
        report['failure'] = {'kind': 'CHECK_FAILED', 'check': str(error)}
    except Exception as error:
        report['status'] = 'FAIL'
        report['failure'] = {'kind': 'HARNESS_OBSTRUCTION', 'exception_type': type(error).__name__}
    if report['status'] != 'PASS':
        if args.verify_history:
            report['history_verification'] = {'status': 'FAIL', 'verified_at': now()}
        else:
            report['e2e_pass'] = False
    report['finished_at'] = now()
    write_report(report_path, report)
    print('BINARY_STORE_TEST_REPORT=' + json.dumps(report, sort_keys=True))
    return 0 if report['status'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())

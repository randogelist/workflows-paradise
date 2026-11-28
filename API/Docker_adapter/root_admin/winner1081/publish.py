"""Attach this verified run to its fixed draft in the private provider repository."""

import hashlib
import io
import json
import os
from pathlib import Path
import pwd
import re
import socket
import stat
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile


REPO = 'randogelist/workflows-paradise'
TAG = 'netcup-winner-class-1081-799937-800000'
ASSET = 'WinnerClass1081-Netcup.zip'
PARENT = 'API/Docker_adapter/root_admin/'
SOURCE_FILES = ('main.c', 'pr_rng.c', 'pr_rng.h', 'pr_sha.c', 'pr_sha.h')
DATASET_HASH = 'c8e50a6ac9d222610a01f2a28e8d1c8d4a15778183969d85bd82e7569e024e57'
JOB = 'ROOT-ADMIN-DEPLOY-20261128-10'
HOST = 'v2202607376101477840'
HERE = Path(__file__).resolve().parent


class PublicationError(Exception):
    pass


def require(condition, code):
    if not condition:
        raise PublicationError(code)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def git(*args):
    return subprocess.check_output(['git', '-C', str(HERE), *args],
                                   stderr=subprocess.DEVNULL, timeout=15)


def digest_file(path, expected, limit=131072):
    require(re.fullmatch('[0-9a-f]{64}', expected), 'MISSING_VERIFIED_DIGEST')
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, 'rb') as stream:
        require(stat.S_ISREG(os.fstat(fd).st_mode), 'INVALID_RESULT_FILE')
        data = stream.read(limit + 1)
    require(0 < len(data) <= limit and sha(data) == expected, 'RESULT_HASH')
    return data


def archive(activation, run, attempt):
    request = json.loads(git('cat-file', 'blob', activation + ':' + PARENT + 'winner1081_request.json'))
    revision = request['source_revision']
    source_hash, protocol_hash = request['source_sha256'], request['protocol_sha256']
    require(re.fullmatch('[0-9a-f]{40}', revision) and request['schema'] == 'user-root-admin-request-v1'
            and request['enabled'] is True
            and request.get('observe_only', False) is False
            and request['request_id'] == JOB and request['operation'] == 'RUN_WINNER_CLASS_1081'
            and request['headers_sha256'] == DATASET_HASH and re.fullmatch('[0-9a-f]{64}', source_hash)
            and re.fullmatch('[0-9a-f]{64}', protocol_hash),
            'ACTIVATION_REQUEST')
    root = Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    directory = root / ('winner1081-' + run + '-' + attempt)
    require(directory.resolve(strict=True) == directory and directory.is_dir(), 'RESULT_DIRECTORY')
    binary_hash = os.environ['WINNER_BINARY_SHA256']
    receipt_hash = os.environ['WINNER_RECEIPT_SHA256']
    image = digest_file(directory / 'winner1081', binary_hash)
    receipt_bytes = digest_file(directory / 'receipt.json', receipt_hash, 2 * 1024 * 1024)
    require(image.startswith(b'\x7fELF'), 'ELF_FORMAT')
    receipt = json.loads(receipt_bytes)
    bindings = {'schema': 'winner1081.ci.v1', 'run_id': run, 'attempt': attempt,
                'relay_commit': activation, 'source_revision': revision, 'request_id': JOB,
                'source_sha256': source_hash, 'protocol_sha256': protocol_hash, 'headers_sha256': DATASET_HASH,
                'binary_sha256': binary_hash}
    require(all(receipt.get(k) == v for k, v in bindings.items()), 'RECEIPT_BINDING')
    expected_sums = (binary_hash + '  winner1081\n' + receipt_hash + '  receipt.json\n').encode('ascii')
    sums = digest_file(directory / 'SHA256SUMS', sha(expected_sums))
    files = {'winner1081': image, 'receipt.json': receipt_bytes, 'SHA256SUMS': sums}
    sources = {name: git('cat-file', 'blob', revision + ':' + PARENT + 'winner1081/' + name)
               for name in (*SOURCE_FILES, 'protocol.md')}
    for name in ('headers.tsv', 'provenance.json'):
        sources[name] = git('cat-file', 'blob', revision + ':' + PARENT + 'historical1081/' + name)
    canonical = json.dumps({name: sources[name].decode('utf-8') for name in SOURCE_FILES},
                           sort_keys=True, ensure_ascii=True, separators=(',', ':')).encode('ascii')
    require(sha(canonical) == source_hash and sha(sources['protocol.md']) == protocol_hash
            and sha(sources['headers.tsv']) == DATASET_HASH, 'SOURCE_HASH')
    provenance = json.loads(sources['provenance.json'])
    require(provenance.get('dataset_sha256') == DATASET_HASH and provenance.get('first_height') == 799937
            and provenance.get('last_height') == 800000 and provenance.get('count') == 64, 'FIXTURE_PROVENANCE')
    files.update({'src/' + name: sources[name] for name in SOURCE_FILES})
    for name in ('headers.tsv', 'protocol.md', 'provenance.json'):
        files[name] = sources[name]
    for name in ('worker.py', 'verify.py'):
        location = ':' + PARENT + 'winner1081/' + name
        script = git('cat-file', 'blob', revision + location)
        require(script == git('cat-file', 'blob', activation + location), 'RUN_CONTROL_CHANGED')
        files['ci/' + name] = script
    archive_verifier = 'historical1081/historical_verify.py'
    files[archive_verifier] = git('cat-file', 'blob', revision + ':' + PARENT + archive_verifier)
    files['BUNDLE_SHA256SUMS'] = ''.join(
        sha(content) + '  ' + name + '\n' for name, content in sorted(files.items())
    ).encode('ascii')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as out:
        for name, data in sorted(files.items()):
            entry = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = (stat.S_IFREG | (0o755 if name == 'winner1081' else 0o644)) << 16
            out.writestr(entry, data, compress_type=zipfile.ZIP_STORED)
    return buf.getvalue()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class GitHub:
    def __init__(self):
        self.opener = urllib.request.build_opener(NoRedirect())
        self.token = os.environ['WINNER_RELEASE_TOKEN']
        require(bool(self.token), 'RELEASE_TOKEN_MISSING')

    def call(self, path='', payload=None, upload=False, allowed=()):
        host = 'https://uploads.github.com' if upload else 'https://api.github.com'
        url = host + '/repos/' + REPO + path
        body = payload if upload or payload is None else json.dumps(payload).encode('utf-8')
        headers = {'Authorization': 'Bearer ' + self.token, 'Accept': 'application/vnd.github+json',
                   'X-GitHub-Api-Version': '2022-11-28', 'User-Agent': 'Netcup-winner-class-1081-799937-800000'}
        if body is not None:
            headers['Content-Type'] = 'application/zip' if upload else 'application/json'
        try:
            with self.opener.open(urllib.request.Request(url, headers=headers, data=body), timeout=30) as f:
                raw = f.read(4194305)
                require(len(raw) <= 4194304, 'GITHUB_RESPONSE_SIZE')
                return json.loads(raw)
        except urllib.error.HTTPError as exc:
            exc.close()
            if exc.code in allowed:
                return None
            raise PublicationError('GITHUB_HTTP_' + str(exc.code)) from None

    def matching(self, path, key, value):
        matches = []
        for page in range(1, 101):
            rows = self.call(path + '?per_page=100&page=' + str(page))
            require(isinstance(rows, list), 'GITHUB_COLLECTION')
            matches.extend(obj for obj in rows if obj.get(key) == value)
            require(len(matches) <= 1, 'AMBIGUOUS_MATCH')
            if len(rows) < 100:
                return matches[0] if matches else None
        raise PublicationError('GITHUB_COLLECTION_LIMIT')


def publish(activation, run, data):
    api = GitHub()
    metadata = api.call()
    require(metadata.get('full_name') == REPO and metadata.get('private') is True, 'PRIVATE_REPO_REQUIRED')
    ref = api.call('/git/ref/tags/' + TAG, allowed=(404,))
    if ref is not None:
        require(ref.get('object', {}).get('type') == 'commit' and ref['object']['sha'] == activation,
                'TAG_ALREADY_BOUND')
    def validate_draft(draft):
        require(isinstance(draft, dict) and draft.get('draft') is True and draft.get('tag_name') == TAG
                and draft.get('target_commitish') == activation and type(draft.get('id')) is int
                and draft['id'] > 0, 'DRAFT_BINDING')
        return '/releases/' + str(draft['id'])
    draft = api.matching('/releases', 'tag_name', TAG)
    if draft is None:
        draft = api.call('/releases', {'tag_name': TAG, 'target_commitish': activation, 'draft': True,
                         'name': 'Bitcoin winner-class replay 799937–800000 — Netcup',
                         'body': 'Verified binary, receipt, historical headers, protocol and C sources from Netcup run ' + run + '.'},
                         allowed=(422,))
        if draft is None:
            draft = api.matching('/releases', 'tag_name', TAG)
    path = validate_draft(draft)
    require(validate_draft(api.call(path)) == path, 'DRAFT_CHANGED')
    asset = api.matching(path + '/assets', 'name', ASSET)
    if asset is None:
        api.call(path + '/assets?name=' + ASSET, data, upload=True, allowed=(422,))
    for delay in (0, 1, 2):
        if delay:
            time.sleep(delay)
        asset = api.matching(path + '/assets', 'name', ASSET)
        if asset and asset.get('state') == 'uploaded' and asset.get('digest'):
            break
    zip_hash = sha(data)
    require(asset and asset.get('state') == 'uploaded' and type(asset.get('id')) is int
            and asset.get('size') == len(data) and asset.get('digest') == 'sha256:' + zip_hash,
            'ASSET_READBACK')
    require(validate_draft(api.call(path)) == path, 'DRAFT_CHANGED')
    return {'release_id': draft['id'], 'asset_id': asset['id'], 'zip_sha256': zip_hash,
            'size': len(data), 'draft': True, 'tag': TAG, 'asset': ASSET}


def main():
    try:
        activation = os.environ['GITHUB_SHA']
        run, attempt = os.environ['GITHUB_RUN_ID'], os.environ['GITHUB_RUN_ATTEMPT']
        require(len(sys.argv) == 1 and re.fullmatch('[0-9a-f]{40}', activation)
                and re.fullmatch('[1-9][0-9]{0,23}', run) and attempt == '1'
                and os.environ.get('GITHUB_REPOSITORY') == REPO and os.environ.get('GITHUB_EVENT_NAME') == 'push'
                and os.environ.get('GITHUB_REF') == 'refs/heads/main' and socket.gethostname().split('.')[0] == HOST
                and os.getuid() == os.geteuid() != 0 and pwd.getpwuid(os.getuid()).pw_name == 'spinal-runner'
                and git('rev-parse', 'HEAD').decode('ascii').strip() == activation, 'RUN_BINDING')
        data = archive(activation, run, attempt)
        result = publish(activation, run, data)
        with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as stream:
            for key in ('release_id', 'asset_id', 'zip_sha256'):
                print(key + '=' + str(result[key]), file=stream)
        print('WINNER_DRAFT=' + json.dumps(result, sort_keys=True))
        return 0
    except PublicationError as exc:
        print('WINNER_DRAFT_ERROR=' + str(exc))
    except Exception:
        print('WINNER_DRAFT_ERROR=PRIVATE_RELEASE_UNAVAILABLE')
    return 1


if __name__ == '__main__':
    raise SystemExit(main())

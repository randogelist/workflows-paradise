"""Recover the original Netcup receipt and attach its ZIP to one private draft."""
import hashlib
import json
import os
import stat
import sys
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

import primeroot_ci as ci
import primeroot_relay
import relay


REPO = 'randogelist/workflows-paradise'
SOURCE = 'c1cca1aba148d2c22ae458e1b9d031d89540cfea'
ACTIVATION = '48172fe15587cab684bc031347cb8922f0cf2599'
ORIGINAL_RUN = '46142298289'
JOB_SHA = 'f0bce021c83e14445416aaf7013ccc89896efffe365a89fb587ef771fb87e782'
BINARY_SHA = '70e2153718f4f13cfa13e9558364ee7a49e442510b446211dc620358ef1d0804'
RECEIPT_SHA = '6ac90b342a12ab0d38777ba9353d5ce840f2c5d5d4dce52e1a441c4517f5f07f'
TAG = 'netcup-primeroot1081-' + ORIGINAL_RUN
ASSET = 'PrimeRoot1081-Netcup.zip'
LIMIT = 262144
API = 'https://api.github.com/repos/' + REPO
UPLOAD = 'https://uploads.github.com/repos/' + REPO
require = relay.require


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_request():
    path = ci.HERE / 'primeroot_recovery_request.json'
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, 'rb') as stream:
        require(stat.S_ISREG(os.fstat(stream.fileno()).st_mode), 'INVALID_REQUEST_FILE')
        raw = stream.read(4097)
    require(len(raw) <= 4096, 'INVALID_REQUEST_FILE')
    request = json.loads(raw, object_pairs_hook=relay.unique_object)
    require(isinstance(request, dict) and set(request) == {
        'schema', 'operation', 'request_id', 'source_revision', 'enabled', 'observe_only'
    } and request['schema'] == 'user-root-admin-request-v1' and
            request['operation'] == primeroot_relay.OPERATION and request['request_id'] == ci.JOB and
            request['source_revision'] == SOURCE and type(request['enabled']) is bool and
            request['observe_only'] is True, 'INVALID_RECOVERY_REQUEST')
    return request


def archive_path(info):
    return (Path(os.environ['RUNNER_TEMP']) /
            ('primeroot-draft-' + info['github_run_id'] + '-' + info['github_run_attempt'] + '.zip'))


def packed_metadata(value):
    return (json.dumps(value, indent=2, sort_keys=True) + '\n').encode('utf-8')


def observe(request, info):
    client = relay.Client(relay.read_token(), relay.read_port())
    result = client.saved_job({'request_id': ci.JOB, 'request_sha256': JOB_SHA, 'state': 'QUEUED'})
    hashes = ci.finish(result, request, info)
    directory = (Path(os.environ['RUNNER_TEMP']) /
                 ('primeroot1081-' + info['github_run_id'] + '-' + info['github_run_attempt']))
    image = (directory / 'primeroot1081').read_bytes()
    recovered = (directory / 'receipt.json').read_bytes()
    require(sha(image) == hashes['binary_sha256'] == BINARY_SHA and
            sha(recovered) == hashes['receipt_sha256'], 'SAVED_FILE_HASH_MISMATCH')
    candidate = json.loads(recovered, object_pairs_hook=relay.unique_object)
    candidate.update(relay_commit=ACTIVATION, run_id=ORIGINAL_RUN, attempt='1')
    original = packed_metadata(candidate)
    exact = sha(original) == RECEIPT_SHA
    receipt_name = 'receipt.json' if exact else 'recovery-receipt.json'
    receipt_bytes = original if exact else recovered
    files = {'primeroot1081': image, receipt_name: receipt_bytes}
    files['SHA256SUMS'] = (BINARY_SHA + '  primeroot1081\n' + sha(receipt_bytes) +
                          '  ' + receipt_name + '\n').encode('ascii')
    if not exact:
        files['recovery.json'] = packed_metadata({
            'classification': 'verified observation of the saved numerical job',
            'original_activation_sha': ACTIVATION, 'original_run': ORIGINAL_RUN,
            'original_receipt_sha256': RECEIPT_SHA, 'reconstructed_candidate_sha256': sha(original),
            'recovery_receipt_sha256': sha(recovered)})
    source = {name: ci.pinned(SOURCE, 'primeroot1081/' + name).decode('ascii') for name in ci.NAMES}
    require(sha(relay.canonical(source)) == ci.SOURCE_SHA, 'SOURCE_DIGEST_MISMATCH')
    for name in ci.NAMES:
        files['src/' + name] = source[name].encode('ascii')
    files['src/SHA256SUMS'] = ''.join(sha(files[name]) + '  ' + name + '\n'
                                      for name in sorted(files) if name.startswith('src/')).encode('ascii')
    path = archive_path(info)
    with path.open('xb') as output, zipfile.ZipFile(output, 'w') as archive:
        for name in sorted(files):
            entry = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = (stat.S_IFREG | (0o755 if name == 'primeroot1081' else 0o644)) << 16
            archive.writestr(entry, files[name], compress_type=zipfile.ZIP_STORED)
    data = path.read_bytes()
    require(0 < len(data) <= LIMIT, 'ZIP_SIZE')
    with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as stream:
        print('zip_sha256=' + sha(data), 'recovery_ready=true', sep='\n', file=stream)
    print('PRIMEROOT_RECOVERY=' + json.dumps({'binary_sha256': BINARY_SHA,
          'original_receipt_exact': exact, 'included_receipt_sha256': sha(receipt_bytes),
          'zip_sha256': sha(data), 'size': len(data)}, sort_keys=True))


class Github:
    def __init__(self):
        self.token = os.environ['PRIMEROOT_RELEASE_TOKEN']
        self.opener = urllib.request.build_opener(relay.NoRedirect())

    def call(self, path, payload=None, upload=False, allow=()):
        url = (UPLOAD if upload else API) + path
        body = payload if upload else (None if payload is None else json.dumps(payload).encode('utf-8'))
        headers = {'Authorization': 'Bearer ' + self.token, 'Accept': 'application/vnd.github+json',
                   'X-GitHub-Api-Version': '2022-11-28', 'User-Agent': 'PrimeRoot1081-recovery'}
        if body is not None:
            headers['Content-Type'] = 'application/zip' if upload else 'application/json'
        try:
            handle = self.opener.open(urllib.request.Request(url, headers=headers, data=body), timeout=30)
        except urllib.error.HTTPError as exc:
            code = exc.code
            exc.close()
            if code in allow:
                return code, None
            raise relay.Obstruction('GITHUB_HTTP_' + str(code)) from None
        with handle:
            content = handle.read(4 * 1024 * 1024 + 1)
            require(len(content) <= 4 * 1024 * 1024, 'GITHUB_RESPONSE_SIZE')
            return handle.status, json.loads(content)

    def pages(self, path):
        for page in range(1, 101):
            _, rows = self.call(path + '?per_page=100&page=' + str(page))
            require(isinstance(rows, list), 'GITHUB_COLLECTION')
            yield from rows
            if len(rows) < 100:
                return
        raise relay.Obstruction('GITHUB_COLLECTION_TOO_LARGE')

    def find_draft(self):
        candidates = [r for r in self.pages('/releases') if r.get('tag_name') == TAG]
        require(len(candidates) <= 1, 'AMBIGUOUS_RELEASE')
        return candidates[0] if candidates else None

    def checked_draft(self, release):
        require(isinstance(release, dict) and type(release.get('id')) is int and release['id'] > 0 and
                release.get('tag_name') == TAG and release.get('draft') is True and
                release.get('target_commitish') == ACTIVATION, 'DRAFT_BINDING_MISMATCH')
        return '/releases/' + str(release['id'])

    def check_tag(self):
        status, ref = self.call('/git/ref/tags/' + TAG, allow=(404,))
        if status == 404:
            return
        target = ref['object']
        for _ in range(8):
            if target.get('type') == 'commit':
                require(target.get('sha') == ACTIVATION, 'TAG_WRONG_TARGET')
                return
            require(target.get('type') == 'tag' and isinstance(target.get('sha'), str) and
                    relay.HEX40.fullmatch(target['sha']), 'TAG_WRONG_TARGET')
            _, entry = self.call('/git/tags/' + target['sha'])
            target = entry['object']
        raise relay.Obstruction('TAG_WRONG_TARGET')


def publish(info):
    data = archive_path(info).read_bytes()
    digest = sha(data)
    require(0 < len(data) <= LIMIT and digest == os.environ['PRIMEROOT_ZIP_SHA256'], 'ZIP_HASH')
    api = Github()
    _, repo = api.call('')
    require(repo.get('full_name') == REPO and repo.get('private') is True, 'PRIVATE_REPOSITORY_REQUIRED')
    api.check_tag()
    draft = api.find_draft()
    if draft is None:
        status, draft = api.call('/releases', {'tag_name': TAG, 'target_commitish': ACTIVATION,
                                'name': 'PrimeRoot1081 verified Netcup binary',
                                'body': 'Native binary, receipt and pinned C sources from Netcup run ' +
                                        ORIGINAL_RUN + '.', 'draft': True}, allow=(422,))
        if status == 422:
            draft = api.find_draft()
    endpoint = api.checked_draft(draft)
    _, current = api.call(endpoint)
    require(api.checked_draft(current) == endpoint, 'DRAFT_CHANGED')
    def existing():
        rows = [a for a in api.pages(endpoint + '/assets') if a.get('name') == ASSET]
        require(len(rows) <= 1, 'AMBIGUOUS_ASSET')
        return rows[0] if rows else None
    asset = existing()
    if asset is None:
        api.call(endpoint + '/assets?name=' + ASSET, data, upload=True, allow=(422,))
    # Re-read from GitHub even after a successful upload or name collision.
    for delay in (0, 1, 2):
        if delay:
            time.sleep(delay)
        asset = existing()
        if asset and asset.get('state') == 'uploaded' and asset.get('digest'):
            break
    require(isinstance(asset, dict) and asset.get('state') == 'uploaded' and
            asset.get('size') == len(data) and asset.get('digest') == 'sha256:' + digest and
            type(asset.get('id')) is int, 'ASSET_READBACK_MISMATCH')
    _, current = api.call(endpoint)
    require(api.checked_draft(current) == endpoint, 'DRAFT_CHANGED')
    print('PRIMEROOT_DRAFT=' + json.dumps({'release_id': current['id'], 'asset_id': asset['id'],
          'tag': TAG, 'asset': ASSET, 'draft': True, 'size': len(data), 'sha256': digest}, sort_keys=True))


def main():
    try:
        require(sys.argv[1:] in (['observe'], ['publish']), 'INVALID_MODE')
        request = read_request()
        if not request['enabled']:
            print('PRIMEROOT_RECOVERY=DISABLED')
            return 0
        info = primeroot_relay.verify_context(SOURCE)
        ci.pinned(info['relay_commit'], 'primeroot_publish.py')
        if sys.argv[1] == 'observe':
            observe(request, info)
        else:
            publish(info)
        return 0
    except relay.Obstruction as exc:
        print('PRIMEROOT_RECOVERY_ERROR=' + str(exc))
    except Exception:
        print('PRIMEROOT_RECOVERY_ERROR=RECOVERY_UNAVAILABLE')
    return 1


if __name__ == '__main__':
    raise SystemExit(main())

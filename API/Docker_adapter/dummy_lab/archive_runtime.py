#!/usr/bin/env python3
"""Store and read back the fixed Netcup lab image archive; never certify bytes."""
import datetime
import hashlib
import http.client
import json
import os
import pwd
import re
import socket
import stat
import tempfile
import time
from pathlib import Path

MAX_OBJECT = 512 * 1024 * 1024
MAX_JSON = 32 * 1024
CHUNK = 1024 * 1024
TRANSFER_SECONDS = 300
NO_CERTIFICATION = {'certified': False, 'eligible_for_supply': False}


class Obstruction(Exception):
    """A fixed diagnostic code; never contains remote bodies or credentials."""


def require(condition, code):
    if not condition:
        raise Obstruction(code)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')


def unique_object(pairs):
    value = {}
    for name, item in pairs:
        if name in value:
            raise Obstruction('DUPLICATE_RESPONSE_FIELD')
        value[name] = item
    return value


def private_directory(path):
    info = path.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid(), 'UNSAFE_STATE_DIRECTORY')


def regular_file(path):
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        info = os.fstat(descriptor)
        require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid(), 'UNSAFE_INPUT_FILE')
        return os.fdopen(descriptor, 'rb')
    except BaseException:
        os.close(descriptor)
        raise


def token(path):
    with regular_file(path) as stream:
        raw = stream.read(4097)
    require(len(raw) <= 4096, 'INVALID_STORE_CREDENTIAL')
    raw = raw.strip()
    require(len(raw) >= 32 and all(33 <= byte <= 126 for byte in raw), 'INVALID_STORE_CREDENTIAL')
    return raw.decode('ascii')


def connection(method, path, credential, length=None, content_type=None):
    # Fixed host/port; http.client neither consults proxies nor follows redirects.
    client = http.client.HTTPConnection('127.0.0.1', 19437, timeout=60)
    try:
        client.putrequest(method, path, skip_accept_encoding=True)
        client.putheader('Authorization', 'Bearer ' + credential)
        client.putheader('Connection', 'close')
        if length is not None:
            client.putheader('Content-Length', str(length))
        if content_type is not None:
            client.putheader('Content-Type', content_type)
        client.endheaders()
        return client
    except BaseException:
        client.close()
        raise


def read_json(client, allowed_statuses):
    response = client.getresponse()
    require(response.status in allowed_statuses, 'STORE_REQUEST_REJECTED')
    require(response.getheader('Content-Type', '').split(';', 1)[0] == 'application/json',
            'INVALID_STORE_RESPONSE')
    raw = response.read(MAX_JSON + 1)
    require(len(raw) <= MAX_JSON, 'STORE_RESPONSE_TOO_LARGE')
    value = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_object)
    require(isinstance(value, dict), 'INVALID_STORE_RESPONSE')
    return response.status, value


def file_version(stream):
    info = os.fstat(stream.fileno())
    return info.st_size, info.st_mtime_ns, info.st_ctime_ns


def hash_archive(stream):
    version = file_version(stream)
    size = version[0]
    require(0 < size <= MAX_OBJECT, 'ARCHIVE_SIZE_UNSUPPORTED')
    checksum, count = hashlib.sha256(), 0
    while chunk := stream.read(CHUNK):
        count += len(chunk)
        require(count <= size, 'ARCHIVE_CHANGED')
        checksum.update(chunk)
    require(count == size and file_version(stream) == version, 'ARCHIVE_CHANGED')
    stream.seek(0)
    return checksum.hexdigest(), size, version


def upload_object(stream, digest, size, version, credential):
    client = connection('PUT', '/v1/objects/' + digest, credential, size, 'application/octet-stream')
    deadline, count = time.monotonic() + TRANSFER_SECONDS, 0
    try:
        while count < size:
            require(time.monotonic() < deadline, 'TRANSFER_DEADLINE')
            chunk = stream.read(min(CHUNK, size - count))
            require(bool(chunk), 'ARCHIVE_CHANGED')
            client.send(chunk)
            count += len(chunk)
        require(file_version(stream) == version, 'ARCHIVE_CHANGED')
        status, value = read_json(client, {200, 201})
        require(set(value) == {'sha256', 'size_bytes', 'already_present', *NO_CERTIFICATION},
                'OBJECT_RECEIPT_SHAPE_MISMATCH')
        require(value['sha256'] == digest and type(value['size_bytes']) is int and value['size_bytes'] == size and
                value['already_present'] is (status == 200) and
                all(value.get(key) is expected for key, expected in NO_CERTIFICATION.items()),
                'OBJECT_RECEIPT_BINDING_MISMATCH')
    finally:
        client.close()


def artifact_request(method, path, credential, manifest, artifact_id):
    raw = canonical(manifest) if method == 'POST' else None
    client = connection(method, path, credential,
                        len(raw) if raw is not None else None,
                        'application/json' if raw is not None else None)
    try:
        if raw is not None:
            client.send(raw)
        _, value = read_json(client, {200, 201} if method == 'POST' else {200})
        require(set(value) == {'artifact_id', 'manifest', *NO_CERTIFICATION}, 'ARTIFACT_RECEIPT_SHAPE_MISMATCH')
        require(value['artifact_id'] == artifact_id and value['manifest'] == manifest and
                all(value.get(key) is expected for key, expected in NO_CERTIFICATION.items()),
                'ARTIFACT_RECEIPT_BINDING_MISMATCH')
    finally:
        client.close()


def verify_download(digest, size, credential):
    client = connection('GET', '/v1/objects/' + digest, credential)
    deadline, count, checksum = time.monotonic() + TRANSFER_SECONDS, 0, hashlib.sha256()
    try:
        response = client.getresponse()
        lengths = response.headers.get_all('Content-Length', [])
        require(response.status == 200 and len(lengths) == 1 and lengths[0] == str(size) and
                response.getheader('Content-Type', '').split(';', 1)[0] == 'application/octet-stream',
                'DOWNLOAD_HEADER_MISMATCH')
        while chunk := response.read(CHUNK):
            require(time.monotonic() < deadline, 'TRANSFER_DEADLINE')
            count += len(chunk)
            require(count <= size, 'DOWNLOAD_SIZE_MISMATCH')
            checksum.update(chunk)
        require(count == size and checksum.hexdigest() == digest, 'DOWNLOAD_HASH_MISMATCH')
    finally:
        client.close()


def write_report(destination, value):
    descriptor, temporary = tempfile.mkstemp(prefix=destination.name + '.', dir=destination.parent)
    try:
        with os.fdopen(descriptor, 'wb') as stream:
            stream.write(json.dumps(value, indent=2).encode('utf-8') + b'\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, destination)
        directory = os.open(destination.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def main():
    if (socket.gethostname().split('.')[0] != 'v2202607376101477840' or
            (os.getuid() != 0 and pwd.getpwuid(os.getuid()).pw_name != 'spinal-runner')):
        raise SystemExit('RUNTIME_ARCHIVE_REFUSED: authorized Netcup operator required')
    revision = os.environ.get('LAB_REVISION', '')
    if not re.fullmatch(r'[0-9a-f]{40}', revision):
        raise SystemExit('RUNTIME_ARCHIVE_REFUSED: exact source revision required')
    root = Path('/opt/spinal-dummy-lab' if os.getuid() == 0 else
                '/home/spinal-runner/.local/share/spinal-dummy-lab')
    report = {'schema': 'dummy-runtime-archive-storage-v1', 'status': 'FAIL',
              'source_revision': revision, 'classification': 'DUMMY',
              'simulation': True, 'lean_executed': False, 'proof_verified': False,
              'real_success_snap': False, 'binary_published': False, 'github_published': False,
              **NO_CERTIFICATION}
    safe_report_directory = False
    try:
        for directory in [root, root / 'images', root / 'secrets', root / 'reports']:
            private_directory(directory)
        safe_report_directory = True
        write_token = token(root / 'secrets/store_write_token')
        read_token = token(root / 'secrets/store_read_token')
        require(write_token != read_token, 'STORE_CREDENTIALS_MUST_DIFFER')
        archive = root / 'images' / ('system-dummy-lab-' + revision + '.docker.tar.gz')
        with regular_file(archive) as stream:
            digest, size, version = hash_archive(stream)
            upload_object(stream, digest, size, version, write_token)
        manifest = {'schema': 'binary-artifact-manifest-v1', 'classification': 'DUMMY',
                    'object_sha256': digest, 'size_bytes': size, 'media_type': 'application/gzip',
                    'metadata': {'kind': 'DUMMY_RUNTIME_DOCKER_ARCHIVE', 'source_revision': revision}}
        artifact_id = hashlib.sha256(canonical(manifest)).hexdigest()
        artifact_request('POST', '/v1/artifacts', write_token, manifest, artifact_id)
        artifact_request('GET', '/v1/artifacts/' + artifact_id, read_token, manifest, artifact_id)
        verify_download(digest, size, read_token)
        report.update(status='PASS', artifact_id=artifact_id, object_sha256=digest,
                      size_bytes=size, readback_verified=True)
    except Obstruction as error:
        report['obstruction'] = str(error)
    except Exception as error:
        report['obstruction'] = 'RUNTIME_ARCHIVE_STORAGE_FAILED'
        report['exception_type'] = type(error).__name__
    report['observed_at_utc'] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    try:
        require(safe_report_directory, 'REPORT_DIRECTORY_UNAVAILABLE')
        write_report(root / 'reports' / (revision + '.runtime-artifact.json'), report)
    except Exception:
        report['status'] = 'FAIL'
        report['obstruction'] = 'RUNTIME_ARCHIVE_REPORT_UNAVAILABLE'
    marker = 'DUMMY_RUNTIME_ARCHIVE_STORED=' if report['status'] == 'PASS' else 'DUMMY_RUNTIME_ARCHIVE_FAILED='
    print(marker + json.dumps(report, sort_keys=True))
    return 0 if report['status'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())

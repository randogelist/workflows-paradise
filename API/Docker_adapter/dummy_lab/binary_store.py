#!/usr/bin/env python3
"""Durable, content-addressed artifact storage. Never certifies or executes bytes."""
import datetime
import hashlib
import hmac
import json
import os
import re
import socket
import sqlite3
import stat
import tempfile
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


MAX_OBJECT = 512 * 1024 * 1024
MAX_MANIFEST = 16 * 1024
CHUNK = 1024 * 1024
HEX = re.compile(r'[0-9a-f]{64}\Z')
NO_CERTIFICATION = {'certified': False, 'eligible_for_supply': False}
MANIFEST_FIELDS = {'schema', 'classification', 'object_sha256', 'size_bytes',
                   'media_type', 'metadata'}


class StoreError(Exception):
    def __init__(self, status, code):
        self.status, self.code = status, code
        super().__init__(code)


def fail(status, code):
    raise StoreError(status, code)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate field')
        result[key] = value
    return result


def reject_number(_):
    raise ValueError('nonintegral number')


def canonical(value):
    def validate(item, depth=0):
        if depth > 24:
            raise ValueError('JSON nesting limit')
        if item is None or isinstance(item, bool):
            return
        if type(item) is int and abs(item) <= 9007199254740991:
            return
        if isinstance(item, str):
            item.encode('utf-8')
            return
        if isinstance(item, list):
            for child in item:
                validate(child, depth + 1)
            return
        if isinstance(item, dict):
            for key, child in item.items():
                if not isinstance(key, str):
                    raise ValueError('nonstring key')
                key.encode('utf-8')
                validate(child, depth + 1)
            return
        raise ValueError('unsupported JSON value')
    validate(value)
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def load_token(variable, default):
    with Path(os.environ.get(variable, default)).open('rb') as stream:
        raw = stream.read(4097)
    if len(raw) > 4096:
        raise ValueError('token file too large')
    token = raw.strip()
    if not 32 <= len(token) <= 4096 or any(byte < 33 or byte > 126 for byte in token):
        raise ValueError('invalid token')
    return token


def sync_directory(path):
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


class Store:
    def __init__(self):
        self.writer = load_token('STORE_WRITE_TOKEN_FILE', '/run/secrets/store_write_token')
        self.reader = load_token('STORE_READ_TOKEN_FILE', '/run/secrets/store_read_token')
        if hmac.compare_digest(self.writer, self.reader):
            raise ValueError('reader and writer credentials must differ')
        self.root = Path(os.environ.get('STORE_DATA_DIR', '/data/store'))
        self.objects = self.root / 'objects'
        self.staging = self.root / 'staging'
        for directory in [self.root, self.objects, self.staging]:
            if directory.is_symlink():
                raise ValueError('symlink store directory')
            directory.mkdir(mode=0o700, parents=True, exist_ok=True)
            if not directory.is_dir() or directory.stat().st_uid != os.getuid():
                raise ValueError('store directory owner mismatch')
            directory.chmod(0o700)
        database = self.root / 'catalog.sqlite'
        if database.is_symlink():
            raise ValueError('symlink catalog')
        self.lock = threading.RLock()
        self.upload_slots = threading.BoundedSemaphore(2)
        self.db = sqlite3.connect(database, timeout=15, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.execute('PRAGMA synchronous=FULL')
        self.db.execute('PRAGMA foreign_keys=ON')
        self.db.executescript('''
          CREATE TABLE IF NOT EXISTS store_meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS artifacts(
            sequence INTEGER PRIMARY KEY AUTOINCREMENT,
            artifact_id TEXT UNIQUE NOT NULL,
            object_sha256 TEXT NOT NULL,
            manifest_json TEXT NOT NULL,
            created_at TEXT NOT NULL);
        ''')
        with self.db:
            version = self.db.execute("SELECT value FROM store_meta WHERE key='schema'").fetchone()
            if version and version['value'] != 'binary-store-v1':
                raise ValueError('incompatible store schema')
            self.db.execute("INSERT OR IGNORE INTO store_meta VALUES ('schema','binary-store-v1')")
        sync_directory(self.root)

    def object_stream(self, digest, size=None):
        """Return an open verified file; callers use this same descriptor to read."""
        if not isinstance(digest, str) or not HEX.fullmatch(digest):
            fail(400, 'INVALID_REQUEST')
        try:
            descriptor = os.open(self.objects / digest, os.O_RDONLY | os.O_NOFOLLOW)
        except FileNotFoundError:
            fail(404, 'OBJECT_NOT_FOUND')
        except OSError:
            fail(409, 'OBJECT_INTEGRITY_FAILED')
        stream = os.fdopen(descriptor, 'rb')
        try:
            info = os.fstat(stream.fileno())
            if (not stat.S_ISREG(info.st_mode) or not 0 <= info.st_size <= MAX_OBJECT or
                    (size is not None and info.st_size != size)):
                fail(409, 'OBJECT_INTEGRITY_FAILED')
            actual = hashlib.sha256()
            while chunk := stream.read(CHUNK):
                actual.update(chunk)
            if actual.hexdigest() != digest:
                fail(409, 'OBJECT_INTEGRITY_FAILED')
            stream.seek(0)
            return stream, info.st_size
        except Exception:
            stream.close()
            raise

    def accept_object(self, source, connection, digest, size):
        if not self.upload_slots.acquire(blocking=False):
            fail(503, 'STORE_BUSY')
        temporary = None
        try:
            descriptor, temporary = tempfile.mkstemp(prefix='upload-', dir=self.staging)
            actual = hashlib.sha256()
            remaining = size
            deadline = time.monotonic() + 120
            with os.fdopen(descriptor, 'wb') as output:
                while remaining:
                    seconds = deadline - time.monotonic()
                    if seconds <= 0:
                        fail(400, 'INVALID_REQUEST')
                    connection.settimeout(min(15, seconds))
                    chunk = source.read(min(CHUNK, remaining))
                    if not chunk:
                        fail(400, 'INVALID_REQUEST')
                    output.write(chunk)
                    actual.update(chunk)
                    remaining -= len(chunk)
                if actual.hexdigest() != digest:
                    fail(422, 'HASH_MISMATCH')
                output.flush()
                os.fchmod(output.fileno(), 0o444)
                os.fsync(output.fileno())
            existing = False
            try:
                # Atomic create without replacing an existing immutable object.
                os.link(temporary, self.objects / digest, follow_symlinks=False)
            except FileExistsError:
                stream, _ = self.object_stream(digest, size)
                stream.close()
                existing = True
            # Also sync on a concurrent dedup: the first writer may not yet have
            # synced its new directory entry when the second writer observes it.
            sync_directory(self.objects)
            return (200 if existing else 201), {
                'sha256': digest, 'size_bytes': size, 'already_present': existing,
                **NO_CERTIFICATION}
        finally:
            if temporary is not None:
                try:
                    os.unlink(temporary)
                except FileNotFoundError:
                    pass
            self.upload_slots.release()

    def admit_manifest(self, value):
        if (not isinstance(value, dict) or set(value) != MANIFEST_FIELDS or
                value['schema'] != 'binary-artifact-manifest-v1'):
            fail(400, 'INVALID_REQUEST')
        if value['classification'] not in ('DUMMY', 'UNVERIFIED'):
            fail(422, 'CERTIFIED_ADMISSION_DISABLED')
        if (not isinstance(value['object_sha256'], str) or not HEX.fullmatch(value['object_sha256']) or
                type(value['size_bytes']) is not int or not 0 <= value['size_bytes'] <= MAX_OBJECT or
                not isinstance(value['media_type'], str) or
                not re.fullmatch(r'[A-Za-z0-9!#$&^_.+-]+/[A-Za-z0-9!#$&^_.+-]+', value['media_type']) or
                len(value['media_type']) > 128 or not isinstance(value['metadata'], dict)):
            fail(400, 'INVALID_REQUEST')
        encoded = canonical(value)
        if len(encoded.encode('utf-8')) > MAX_MANIFEST:
            fail(413, 'PAYLOAD_TOO_LARGE')
        stream, _ = self.object_stream(value['object_sha256'], value['size_bytes'])
        stream.close()
        # A caller may race manifest admission against a PUT whose link exists
        # but whose response has not yet been acknowledged. Make the object name
        # durable here too, before its catalog reference can commit.
        sync_directory(self.objects)
        artifact_id = hashlib.sha256(encoded.encode('utf-8')).hexdigest()
        with self.lock, self.db:
            previous = self.db.execute('SELECT manifest_json FROM artifacts WHERE artifact_id=?',
                                       (artifact_id,)).fetchone()
            if previous and previous['manifest_json'] != encoded:
                fail(409, 'OBJECT_INTEGRITY_FAILED')
            if previous is None:
                self.db.execute('INSERT INTO artifacts(artifact_id,object_sha256,manifest_json,created_at) VALUES (?,?,?,?)',
                                (artifact_id, value['object_sha256'], encoded,
                                 datetime.datetime.now(datetime.timezone.utc).isoformat()))
        return (200 if previous else 201), {'artifact_id': artifact_id, 'manifest': value,
                                            **NO_CERTIFICATION}

    @staticmethod
    def artifact(row):
        if row is None:
            fail(404, 'ARTIFACT_NOT_FOUND')
        encoded = row['manifest_json']
        if hashlib.sha256(encoded.encode('utf-8')).hexdigest() != row['artifact_id']:
            fail(409, 'OBJECT_INTEGRITY_FAILED')
        return {'artifact_id': row['artifact_id'], 'manifest': json.loads(encoded), **NO_CERTIFICATION}

    def get_artifact(self, artifact_id):
        with self.lock:
            row = self.db.execute('SELECT artifact_id,manifest_json FROM artifacts WHERE artifact_id=?',
                                  (artifact_id,)).fetchone()
        return self.artifact(row)

    def list_artifacts(self, limit):
        with self.lock:
            rows = self.db.execute('SELECT artifact_id,manifest_json FROM artifacts ORDER BY sequence DESC LIMIT ?',
                                   (limit,)).fetchall()
        return {'artifacts': [self.artifact(row) for row in rows], 'certified_admission': False}


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.0'
    server_version = 'BinaryStore/1'
    sys_version = ''

    def setup(self):
        super().setup()
        self.connection.settimeout(15)

    def log_message(self, *_):
        pass

    @property
    def store(self):
        return self.server.store

    def send_json(self, status, value):
        raw = canonical(value).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(raw)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Connection', 'close')
        self.end_headers()
        self.close_connection = True
        try:
            self.wfile.write(raw)
        except (OSError, socket.timeout):
            pass

    def authorize(self, write=False):
        headers = self.headers.get_all('Authorization', [])
        if len(headers) != 1 or not headers[0].startswith('Bearer '):
            fail(401, 'UNAUTHENTICATED')
        supplied = headers[0][7:].encode('utf-8')
        if hmac.compare_digest(supplied, self.store.writer):
            return
        if hmac.compare_digest(supplied, self.store.reader):
            if write:
                fail(403, 'READ_ONLY_CREDENTIAL')
            return
        fail(401, 'UNAUTHENTICATED')

    def content_length(self, maximum, media_type, minimum=0):
        if self.headers.get_all('Transfer-Encoding'):
            fail(400, 'INVALID_REQUEST')
        values = self.headers.get_all('Content-Length', [])
        if len(values) != 1 or not re.fullmatch(r'[0-9]{1,10}', values[0]):
            fail(400, 'INVALID_REQUEST')
        size = int(values[0])
        if not minimum <= size <= maximum:
            fail(413, 'PAYLOAD_TOO_LARGE')
        types = self.headers.get_all('Content-Type', [])
        if len(types) != 1 or types[0].split(';', 1)[0].strip().lower() != media_type:
            fail(415, 'UNSUPPORTED_MEDIA')
        return size

    def dispatch(self, method):
        self.close_connection = True
        try:
            if method == 'GET' and self.path == '/healthz':
                with self.store.lock:
                    self.store.db.execute('SELECT 1').fetchone()
                self.send_json(200, {'status': 'ok', 'service': 'binary-store',
                                     'persistent': True, 'certified_admission': False})
                return
            self.authorize(write=method in {'PUT', 'POST'})
            object_match = re.fullmatch(r'/v1/objects/([0-9a-f]{64})', self.path)
            artifact_match = re.fullmatch(r'/v1/artifacts/([0-9a-f]{64})', self.path)
            if method == 'PUT' and object_match:
                size = self.content_length(MAX_OBJECT, 'application/octet-stream')
                code, result = self.store.accept_object(self.rfile, self.connection, object_match[1], size)
                self.send_json(code, result)
            elif method == 'GET' and object_match:
                stream, size = self.store.object_stream(object_match[1])
                with stream:
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/octet-stream')
                    self.send_header('Content-Length', str(size))
                    self.send_header('X-Content-SHA256', object_match[1])
                    self.send_header('Cache-Control', 'no-store')
                    self.send_header('Connection', 'close')
                    self.end_headers()
                    try:
                        while chunk := stream.read(CHUNK):
                            self.wfile.write(chunk)
                    except (OSError, socket.timeout):
                        pass
            elif method == 'POST' and self.path == '/v1/artifacts':
                size = self.content_length(MAX_MANIFEST, 'application/json', minimum=1)
                raw = self.rfile.read(size)
                if len(raw) != size:
                    fail(400, 'INVALID_REQUEST')
                try:
                    value = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_object,
                                       parse_float=reject_number, parse_constant=reject_number)
                    canonical(value)
                except (ValueError, UnicodeError, RecursionError, TypeError):
                    fail(400, 'INVALID_REQUEST')
                code, result = self.store.admit_manifest(value)
                self.send_json(code, result)
            elif method == 'GET' and artifact_match:
                self.send_json(200, self.store.get_artifact(artifact_match[1]))
            elif method == 'GET' and (self.path == '/v1/artifacts' or self.path.startswith('/v1/artifacts?')):
                parts = urllib.parse.urlsplit(self.path)
                query = urllib.parse.parse_qs(parts.query, keep_blank_values=True, strict_parsing=True)
                if parts.fragment or set(query) - {'limit'} or len(query.get('limit', ['50'])) != 1:
                    fail(400, 'INVALID_REQUEST')
                value = query.get('limit', ['50'])[0]
                if not re.fullmatch(r'[0-9]{1,3}', value) or not 1 <= int(value) <= 100:
                    fail(400, 'INVALID_REQUEST')
                self.send_json(200, self.store.list_artifacts(int(value)))
            else:
                fail(404, 'NOT_FOUND')
        except StoreError as error:
            self.send_json(error.status, {'error': {'code': error.code}, **NO_CERTIFICATION})
        except (socket.timeout, TimeoutError):
            self.send_json(400, {'error': {'code': 'INVALID_REQUEST'}, **NO_CERTIFICATION})
        except (ValueError, UnicodeError, RecursionError):
            self.send_json(400, {'error': {'code': 'INVALID_REQUEST'}, **NO_CERTIFICATION})
        except Exception:
            self.send_json(503, {'error': {'code': 'STORE_UNAVAILABLE'}, **NO_CERTIFICATION})

    def do_GET(self):
        self.dispatch('GET')

    def do_PUT(self):
        self.dispatch('PUT')

    def do_POST(self):
        self.dispatch('POST')


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 16

    def __init__(self, address, store):
        self.store = store
        self.slots = threading.BoundedSemaphore(16)
        super().__init__(address, Handler)

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()

    def handle_error(self, request, client_address):
        # Suppress tracebacks containing transport/request details.
        pass


def main():
    os.umask(0o077)
    try:
        store = Store()
        server = Server((os.environ.get('STORE_BIND', '0.0.0.0'),
                         int(os.environ.get('STORE_PORT', '8082'))), store)
    except Exception:
        raise SystemExit('BINARY_STORE_STARTUP_FAILED: configuration or persistent state unavailable') from None
    print('BINARY_STORE_READY certified_admission=false', flush=True)
    server.serve_forever(poll_interval=0.25)


if __name__ == '__main__':
    main()

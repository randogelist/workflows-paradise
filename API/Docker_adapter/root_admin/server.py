#!/usr/bin/env python3
"""Explicitly authorized host-root administration, separate from worker APIs."""
import datetime
import fcntl
import hashlib
import hmac
import json
import os
import re
import selectors
import signal
import socket
import sqlite3
import stat
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HOST = 'v2202607376101477840'
TOKEN = Path('/etc/spinal-lab-admin/token')
PORT = Path('/etc/spinal-lab-admin/port')
STATE = Path('/var/lib/spinal-lab-admin')
MAX_BODY = 32768
MAX_OUTPUT = 262144
REQUEST_FIELDS = {'request_id', 'argv', 'cwd', 'timeout_seconds'}


class APIError(Exception):
    def __init__(self, status, code):
        self.status, self.code = status, code
        super().__init__(code)


def reject(status, code):
    raise APIError(status, code)


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate field')
        result[key] = value
    return result


def reject_number(_):
    raise ValueError('nonintegral number')


def identifier(value):
    return isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}', value)


def request(value):
    if not isinstance(value, dict) or set(value) != REQUEST_FIELDS or not identifier(value['request_id']):
        reject(400, 'INVALID_REQUEST')
    argv = value['argv']
    if (not isinstance(argv, list) or not 1 <= len(argv) <= 128 or
            any(not isinstance(arg, str) or '\0' in arg or len(arg) > MAX_BODY for arg in argv) or
            not argv[0] or not os.path.isabs(argv[0])):
        reject(400, 'INVALID_REQUEST')
    if (not isinstance(value['cwd'], str) or not os.path.isabs(value['cwd']) or
            '\0' in value['cwd'] or len(value['cwd']) > 4096 or
            type(value['timeout_seconds']) is not int or not 1 <= value['timeout_seconds'] <= 600):
        reject(400, 'INVALID_REQUEST')
    try:
        encoded = canonical(value).encode('utf-8')
    except (ValueError, UnicodeError, RecursionError):
        reject(400, 'INVALID_REQUEST')
    if len(encoded) > MAX_BODY:
        reject(413, 'REQUEST_TOO_LARGE')
    return encoded


def read_token():
    descriptor = os.open(TOKEN, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(descriptor, 'rb') as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o007:
            raise ValueError('unsafe credential file')
        raw = stream.read(4097)
    if not re.fullmatch(rb'[0-9a-f]{64}\n?', raw):
        raise ValueError('invalid credential')
    return raw.strip()


def read_port():
    descriptor = os.open(PORT, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(descriptor, 'rb') as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or
                info.st_mode & 0o027):
            raise ValueError('unsafe port file')
        raw = stream.read(17)
    if len(raw) > 16 or not re.fullmatch(rb'[0-9]{5}\n?', raw):
        raise ValueError('invalid port file')
    port = int(raw)
    if not 19438 <= port <= 19447:
        raise ValueError('port outside reserved administration range')
    return port


def terminate_group(process):
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def execute(body):
    """Bound retained output while draining both streams to avoid pipe deadlock."""
    environment = {key: value for key, value in os.environ.items()
                   if not key.startswith('ROOT_ADMIN_')}
    process = subprocess.Popen(body['argv'], cwd=body['cwd'], env=environment,
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, start_new_session=True)
    outputs = {'stdout': bytearray(), 'stderr': bytearray()}
    retained, truncated, timed_out = 0, False, False
    deadline = time.monotonic() + body['timeout_seconds']
    selector = selectors.DefaultSelector()
    for name, stream in [('stdout', process.stdout), ('stderr', process.stderr)]:
        os.set_blocking(stream.fileno(), False)
        selector.register(stream, selectors.EVENT_READ, name)
    try:
        while selector.get_map() or process.poll() is None:
            if time.monotonic() >= deadline and not timed_out:
                timed_out = True
                terminate_group(process)
            for key, _ in selector.select(0.1):
                try:
                    chunk = os.read(key.fd, 65536)
                except BlockingIOError:
                    continue
                if not chunk:
                    selector.unregister(key.fileobj)
                    key.fileobj.close()
                    continue
                keep = min(len(chunk), MAX_OUTPUT - retained)
                outputs[key.data].extend(chunk[:keep])
                retained += keep
                truncated = truncated or keep != len(chunk)
            if timed_out and time.monotonic() > deadline + 5:
                # Root commands could deliberately escape their process group.
                # Do not wait forever on inherited pipe descriptors.
                break
        if process.poll() is None:
            terminate_group(process)
        code = process.wait(timeout=5)
        return {'exit_code': code, 'timed_out': timed_out,
                'stdout': outputs['stdout'].decode('utf-8', errors='replace'),
                'stderr': outputs['stderr'].decode('utf-8', errors='replace'),
                'output_truncated': truncated}
    finally:
        selector.close()
        for stream in [process.stdout, process.stderr]:
            stream.close()
        if process.poll() is None:
            terminate_group(process)
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass


class Admin:
    def __init__(self):
        if os.geteuid() != 0 or socket.gethostname().split('.')[0] != HOST:
            raise ValueError('authorized Netcup root service required')
        self.revision = os.environ.get('ROOT_ADMIN_SOURCE_REVISION', '')
        if not re.fullmatch(r'[0-9a-f]{40}', self.revision):
            raise ValueError('exact installed revision required')
        self.token = read_token()
        self.port = read_port()
        info = STATE.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o077:
            raise ValueError('unsafe state directory')
        self.service_lock = os.open(STATE / 'server.lock', os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        lock_info = os.fstat(self.service_lock)
        if not stat.S_ISREG(lock_info.st_mode) or lock_info.st_uid != 0:
            raise ValueError('unsafe service lock')
        os.fchmod(self.service_lock, 0o600)
        # Hold until process exit, before recovery or queue mutation. A second
        # daemon must not reinterpret or execute the active daemon's jobs.
        fcntl.flock(self.service_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        database = STATE / 'jobs.sqlite'
        if database.is_symlink():
            raise ValueError('unsafe state database')
        self.lock = threading.RLock()
        self.wake = threading.Event()
        self.db = sqlite3.connect(database, timeout=15, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.execute('PRAGMA synchronous=FULL')
        self.db.executescript('''
          CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS jobs(
            request_id TEXT PRIMARY KEY, request_sha256 TEXT NOT NULL,
            request_json TEXT NOT NULL, accepted_json TEXT NOT NULL,
            source_revision TEXT NOT NULL, state TEXT NOT NULL,
            submitted_at TEXT NOT NULL, started_at TEXT, finished_at TEXT,
            exit_code INTEGER, timed_out INTEGER NOT NULL DEFAULT 0,
            stdout TEXT NOT NULL DEFAULT '', stderr TEXT NOT NULL DEFAULT '',
            output_truncated INTEGER NOT NULL DEFAULT 0, obstruction TEXT);
        ''')
        with self.db:
            previous = self.db.execute("SELECT value FROM meta WHERE key='schema'").fetchone()
            if previous and previous['value'] != 'root-admin-jobs-v1':
                raise ValueError('incompatible job database')
            self.db.execute("INSERT OR IGNORE INTO meta VALUES('schema','root-admin-jobs-v1')")
            self.db.execute("UPDATE jobs SET state='UNKNOWN',finished_at=?,obstruction='SERVICE_RESTARTED_DURING_JOB' WHERE state='RUNNING'", (now(),))
        self.worker = threading.Thread(target=self.work, daemon=True, name='root-admin-jobs')

    def submit(self, body):
        encoded = request(body)
        checksum = hashlib.sha256(encoded).hexdigest()
        with self.lock, self.db:
            row = self.db.execute('SELECT * FROM jobs WHERE request_id=?', (body['request_id'],)).fetchone()
            if row:
                if row['request_sha256'] != checksum or row['request_json'] != encoded.decode('utf-8'):
                    reject(409, 'REQUEST_ID_CONFLICT')
                return json.loads(row['accepted_json'])
            pending = self.db.execute("SELECT COUNT(*) FROM jobs WHERE state IN ('QUEUED','RUNNING')").fetchone()[0]
            if pending >= 32:
                reject(503, 'QUEUE_FULL')
            accepted = {'request_id': body['request_id'], 'request_sha256': checksum, 'state': 'QUEUED'}
            self.db.execute('INSERT INTO jobs(request_id,request_sha256,request_json,accepted_json,source_revision,state,submitted_at) VALUES(?,?,?,?,?,?,?)',
                            (body['request_id'], checksum, encoded.decode('utf-8'), canonical(accepted),
                             self.revision, 'QUEUED', now()))
        self.wake.set()
        return accepted

    def observe(self, job_id):
        if not identifier(job_id):
            reject(400, 'INVALID_REQUEST')
        with self.lock:
            row = self.db.execute('SELECT * FROM jobs WHERE request_id=?', (job_id,)).fetchone()
        if not row:
            reject(404, 'JOB_NOT_FOUND')
        fields = ['request_id', 'request_sha256', 'source_revision', 'state', 'submitted_at',
                  'started_at', 'finished_at', 'exit_code', 'stdout', 'stderr', 'obstruction']
        return {**{key: row[key] for key in fields}, 'timed_out': bool(row['timed_out']),
                'output_truncated': bool(row['output_truncated'])}

    def work(self):
        while True:
            row = None
            try:
                with self.lock, self.db:
                    row = self.db.execute("SELECT * FROM jobs WHERE state='QUEUED' ORDER BY rowid LIMIT 1").fetchone()
                    if row:
                        self.db.execute("UPDATE jobs SET state='RUNNING',started_at=? WHERE request_id=?", (now(), row['request_id']))
                if row is None:
                    self.wake.wait(0.25)
                    self.wake.clear()
                    continue
                result = execute(json.loads(row['request_json']))
                state = 'SUCCEEDED' if result['exit_code'] == 0 and not result['timed_out'] else 'FAILED'
                with self.lock, self.db:
                    self.db.execute('UPDATE jobs SET state=?,finished_at=?,exit_code=?,timed_out=?,stdout=?,stderr=?,output_truncated=? WHERE request_id=?',
                                    (state, now(), result['exit_code'], int(result['timed_out']), result['stdout'],
                                     result['stderr'], int(result['output_truncated']), row['request_id']))
            except Exception:
                if row is None:
                    print('ROOT_ADMIN_QUEUE_UNAVAILABLE', flush=True)
                    return
                try:
                    with self.lock, self.db:
                        self.db.execute("UPDATE jobs SET state='UNKNOWN',finished_at=?,obstruction='EXECUTION_OR_RECORDING_FAILED' WHERE request_id=?", (now(), row['request_id']))
                except Exception:
                    print('ROOT_ADMIN_STATE_UNAVAILABLE', flush=True)
                    return


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.0'
    server_version = 'RootAdmin/1'
    sys_version = ''

    def setup(self):
        super().setup()
        self.connection.settimeout(10)

    def log_message(self, *_):
        pass

    def send_json(self, code, value):
        raw = canonical(value).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(raw)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Connection', 'close')
        self.end_headers()
        self.close_connection = True
        try:
            self.wfile.write(raw)
        except OSError:
            pass

    def authenticate(self):
        values = self.headers.get_all('Authorization', [])
        expected = b'Bearer ' + self.server.admin.token
        if len(values) != 1 or not hmac.compare_digest(values[0].encode('utf-8'), expected):
            reject(401, 'UNAUTHENTICATED')

    def body(self):
        values = self.headers.get_all('Content-Length', [])
        if (self.headers.get_all('Transfer-Encoding') or len(values) != 1 or
                not re.fullmatch(r'[0-9]{1,8}', values[0])):
            reject(400, 'INVALID_REQUEST')
        size = int(values[0])
        if not 1 <= size <= MAX_BODY:
            reject(413, 'REQUEST_TOO_LARGE')
        types = self.headers.get_all('Content-Type', [])
        if len(types) != 1 or types[0].split(';', 1)[0].strip().lower() != 'application/json':
            reject(415, 'UNSUPPORTED_MEDIA')
        raw = self.rfile.read(size)
        if len(raw) != size:
            reject(400, 'INVALID_REQUEST')
        try:
            return json.loads(raw.decode('utf-8'), object_pairs_hook=unique_object,
                              parse_float=reject_number, parse_constant=reject_number)
        except (ValueError, UnicodeError, RecursionError):
            reject(400, 'INVALID_REQUEST')

    def dispatch(self, method):
        self.close_connection = True
        try:
            if method == 'GET' and self.path == '/healthz':
                alive = self.server.admin.worker.is_alive()
                self.send_json(200 if alive else 503, {'status': 'ok' if alive else 'blocked',
                    'service': 'root-admin', 'euid': os.geteuid(), 'root_execution': True,
                    'pid': os.getpid(),
                    'source_revision': self.server.admin.revision, 'worker_alive': alive})
                return
            self.authenticate()
            if method == 'POST' and self.path == '/admin/v1/jobs':
                self.send_json(202, self.server.admin.submit(self.body()))
            elif method == 'GET' and self.path.startswith('/admin/v1/jobs/'):
                self.send_json(200, self.server.admin.observe(self.path[len('/admin/v1/jobs/'):]))
            else:
                reject(404, 'NOT_FOUND')
        except APIError as error:
            self.send_json(error.status, {'error': {'code': error.code}})
        except (TimeoutError, OSError):
            self.close_connection = True
        except Exception:
            self.send_json(503, {'error': {'code': 'ADMIN_UNAVAILABLE'}})

    def do_POST(self):
        self.dispatch('POST')

    def do_GET(self):
        self.dispatch('GET')


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 16

    def __init__(self, admin):
        self.admin = admin
        self.slots = threading.BoundedSemaphore(16)
        super().__init__(('127.0.0.1', admin.port), Handler)

    def process_request(self, request, address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, address)
        except Exception:
            self.slots.release()
            raise

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self.slots.release()

    def handle_error(self, *_):
        pass


def main():
    os.umask(0o077)
    try:
        admin = Admin()
        server = Server(admin)
        admin.worker.start()  # Never execute queued work before a successful bind.
    except Exception:
        raise SystemExit('ROOT_ADMIN_STARTUP_FAILED') from None
    print('ROOT_ADMIN_READY: authenticated host-root jobs on localhost' + str(admin.port), flush=True)
    server.serve_forever(poll_interval=0.25)


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""Internal text-only compiler simulator. Never parses or executes Lean."""
import hashlib
import hmac
import json
import math
import os
import re
import socket
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


MAX_BODY_BYTES = 1024 * 1024
DIGEST = re.compile(r'sha256:[0-9a-f]{64}\Z')
ATTEMPT_ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z')
FAULT_MARKERS = ('__TEST01_SEED_WINDOW_', '__TEST01_BAD_WINDOW_')
FIELDS = {'attempt_id', 'source_utf8', 'source_sha256', 'expected_final_sha256'}


def unique_object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError('duplicate JSON field')
        value[key] = item
    return value


def reject_constant(_value):
    raise ValueError('nonfinite JSON number')


def load_settings():
    try:
        token_path = Path(os.environ.get('COMPILER_TOKEN_FILE', '/run/secrets/compiler_token'))
        with token_path.open('rb') as stream:
            token = stream.read(4097).strip()
        if not 32 <= len(token) <= 4096 or any(byte < 33 or byte > 126 for byte in token):
            raise ValueError('invalid token')
        delay = float(os.environ.get('DUMMY_COMPILE_DELAY_SECONDS', '0.2'))
        if not math.isfinite(delay) or not 0 <= delay <= 2:
            raise ValueError('invalid delay')
    except (OSError, ValueError):
        raise SystemExit('Dummy compiler configuration is unavailable or invalid') from None
    return token, delay


def simulate(request):
    """Return simulated fixture agreement only, never a proof judgment."""
    source = request['source_utf8']
    fault_lines = [number for number, line in enumerate(source.split('\n'), 1)
                   if any(marker in line for marker in FAULT_MARKERS)]
    matches_expected = request['source_sha256'] == request['expected_final_sha256']
    no_fault_markers = not fault_lines
    passed = matches_expected and no_fault_markers
    outcomes = {'compiler_1': 'PASS' if matches_expected else 'FAIL',
                'compiler_2': 'PASS' if no_fault_markers else 'FAIL'}
    compiler_1 = [
        'SIMULATED compiler_1 ' + outcomes['compiler_1'] + ': exact expected fixture hash comparison.',
        'SIMULATED: no Lean parser, elaborator or kernel was invoked.'
    ]
    compiler_2 = [
        'SIMULATED compiler_2 ' + outcomes['compiler_2'] + ': fixed Test01 fault-marker check.'
    ]
    compiler_2 += [f'SIMULATED line {number}: intentional Test01 fault marker present.'
                   for number in fault_lines[:12]]
    compiler_2.append('SIMULATED: theorem correctness and production SUCCESS_SNAP are not established.')
    return {
        'attempt_id': request['attempt_id'],
        'source_sha256': request['source_sha256'],
        'outcome': 'PASS' if passed else 'FAIL',
        'compiler_results': {
            name: {'attempt_id': request['attempt_id'],
                   'source_sha256': request['source_sha256'], 'outcome': outcome}
            for name, outcome in outcomes.items()
        },
        'simulation': True,
        'lean_executed': False,
        'compiler_1_tail': compiler_1[-15:],
        'compiler_2_tail': compiler_2[-15:]
    }


class CompilerServer(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 16

    def __init__(self, address, token, delay):
        self.internal_token = token
        self.compile_delay = delay
        super().__init__(address, CompilerHandler)


class CompilerHandler(BaseHTTPRequestHandler):
    # Close each response: unsupported transfer framing cannot spill into another request.
    protocol_version = 'HTTP/1.0'
    server_version = 'DummyCompiler/1'
    sys_version = ''

    def setup(self):
        super().setup()
        self.connection.settimeout(10)

    def log_message(self, _format, *_arguments):
        # Request paths, headers, bodies and authentication material are never logged.
        return

    def send_json(self, status, value):
        raw = json.dumps(value, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(raw)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Connection', 'close')
        self.end_headers()
        self.close_connection = True
        try:
            self.wfile.write(raw)
        except (BrokenPipeError, ConnectionResetError, socket.timeout):
            pass

    def error(self, status, code, message):
        self.send_json(status, {'error': {'code': code, 'message': message},
                                'simulation': True, 'lean_executed': False})

    def authorized(self):
        values = self.headers.get_all('Authorization', [])
        if len(values) != 1 or not values[0].startswith('Bearer '):
            return False
        supplied = values[0][7:].encode('utf-8')
        return hmac.compare_digest(supplied, self.server.internal_token)

    def do_GET(self):
        if self.path != '/healthz':
            self.error(404, 'NOT_FOUND', 'No such dummy compiler route')
            return
        self.send_json(200, {'status': 'ok', 'service': 'dummy-compiler',
                             'simulation': True, 'lean_executed': False})

    def do_POST(self):
        if self.path != '/compile':
            self.error(404, 'NOT_FOUND', 'No such dummy compiler route')
            return
        if not self.authorized():
            self.error(401, 'UNAUTHENTICATED', 'Internal compiler credential required')
            return
        if self.headers.get_all('Transfer-Encoding'):
            self.error(400, 'INVALID_REQUEST', 'Transfer-Encoding is unsupported')
            return
        lengths = self.headers.get_all('Content-Length', [])
        if len(lengths) != 1 or not re.fullmatch(r'[0-9]{1,10}', lengths[0]):
            self.error(400, 'INVALID_REQUEST', 'One valid Content-Length is required')
            return
        size = int(lengths[0])
        if not 1 <= size <= MAX_BODY_BYTES:
            self.error(413, 'PAYLOAD_TOO_LARGE', 'JSON body must be between 1 byte and 1 MiB')
            return
        types = self.headers.get_all('Content-Type', [])
        if len(types) != 1 or types[0].split(';', 1)[0].strip().lower() != 'application/json':
            self.error(415, 'UNSUPPORTED_MEDIA', 'Content-Type must be application/json')
            return
        try:
            raw = self.rfile.read(size)
            if len(raw) != size:
                raise ValueError('incomplete body')
            request = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_object,
                                 parse_constant=reject_constant)
        except (UnicodeError, ValueError, RecursionError, socket.timeout):
            self.error(400, 'INVALID_REQUEST', 'Malformed UTF-8 JSON object')
            return
        if (not isinstance(request, dict) or set(request) != FIELDS or
                not all(isinstance(request[field], str) for field in FIELDS) or
                not ATTEMPT_ID.fullmatch(request['attempt_id']) or
                not DIGEST.fullmatch(request['source_sha256']) or
                not DIGEST.fullmatch(request['expected_final_sha256'])):
            self.error(400, 'INVALID_REQUEST', 'Invalid dummy compilation request shape')
            return
        try:
            source_bytes = request['source_utf8'].encode('utf-8')
        except UnicodeError:
            self.error(400, 'INVALID_REQUEST', 'Source must encode as valid UTF-8')
            return
        actual = 'sha256:' + hashlib.sha256(source_bytes).hexdigest()
        if not hmac.compare_digest(actual, request['source_sha256']):
            self.error(400, 'SOURCE_HASH_MISMATCH', 'Source bytes do not match their digest')
            return
        time.sleep(self.server.compile_delay)
        self.send_json(200, simulate(request))


def main():
    token, delay = load_settings()
    server = CompilerServer((os.environ.get('COMPILER_BIND', '0.0.0.0'),
                             int(os.environ.get('COMPILER_PORT', '8081'))), token, delay)
    print('DUMMY_COMPILER_READY simulation=true lean_executed=false', flush=True)
    try:
        server.serve_forever(poll_interval=0.2)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()

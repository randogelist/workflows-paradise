#!/usr/bin/env python3
"""Bounded, read-only documentation infrastructure observation on authorized Netcup."""
import datetime
import hashlib
import ipaddress
import json
import os
import queue
import re
import socket
import stat
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

HOST = 'v2202607376101477840'
DOMAIN = 'randogelion.xyz'
SERVICES = ('spinal-native-https.service', 'spinal-native-api.service', 'caddy.service', 'nginx.service')
PORTS = (80, 443, 19435, 19436)
CONFIGS = ('/etc/spinal-native-https/Caddyfile', '/etc/caddy/Caddyfile')
ROUTES = ('/', '/docs', '/docs/*', '/redoc', '/openapi.json', '/api/v1/feed',
          '/api/v1/status', '/api/v1/status/*', '/api/v1/reset_target',
          '/api/v1/reset_local', '/api/v1/supply_identity')
LOAD_STATES = {'stub', 'loaded', 'not-found', 'bad-setting', 'error', 'merged', 'masked'}
ACTIVE_STATES = {'active', 'reloading', 'inactive', 'failed', 'activating', 'deactivating',
                 'maintenance', 'refreshing'}
MAX_CONFIG = 65536
BACKEND_ORIGIN = 'http://127.0.0.1:8100'
DOC_PATHS = ('/openapi.json', '/docs', '/redoc')
MAX_DOC_BODY = 2 * 1024 * 1024
DOC_METHODS = ('get', 'post', 'put', 'patch', 'delete', 'options', 'head', 'trace')
DOCS_UNIT = 'spinal-api-docs-https.service'
DOCS_UNIT_SHA = 'd22690d3c9817b9e1168059eb9cacd10d7a509ce79369f7fcad6f61fe1da63f3'
DOCS_DEPLOY_REVISION = '8588ed329312cc6dc7c6f967c939c17d3a1a2949'


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def summarize_doc_response(path, code, content_type, raw):
    """Inspect bounded response bytes without emitting content or unknown header values."""
    row = {'path': path, 'status': 'OBSERVED', 'http_status': code,
           'content_type': content_type if content_type in {'application/json', 'text/html', 'text/plain'} else 'OTHER',
           'size_bytes': len(raw), 'sha256': None}
    if len(raw) > MAX_DOC_BODY:
        row['status'] = 'REJECTED'
        return row
    row['sha256'] = hashlib.sha256(raw).hexdigest()
    if path != '/openapi.json' or not 200 <= code < 300:
        return row
    row['openapi_detected'] = False
    try:
        document = json.loads(raw)
    except (ValueError, UnicodeError):
        return row
    if (not isinstance(document, dict) or not isinstance(document.get('openapi'), str) or
            not re.fullmatch(r'3\.[0-9]{1,2}\.[0-9]{1,2}', document['openapi']) or
            not isinstance(document.get('info'), dict) or
            not isinstance(document['info'].get('title'), str) or
            not isinstance(document['info'].get('version'), str) or
            not isinstance(document.get('paths'), dict)):
        return row
    routes = []
    for route, operations in document['paths'].items():
        if (isinstance(route, str) and re.fullmatch(r'/[A-Za-z0-9_./{}:-]{0,199}', route) and
                isinstance(operations, dict)):
            methods = [method.upper() for method in DOC_METHODS
                       if isinstance(operations.get(method), dict)]
            routes.append({'path': route, 'methods': methods})
    row.update(openapi_detected=True, openapi_version=document['openapi'],
               paths_count=len(document['paths']), routes=routes[:32],
               routes_truncated=len(document['paths']) > len(routes[:32]))
    return row


def observe_backend8100():
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    responses = []
    for path in DOC_PATHS:
        request = urllib.request.Request(BACKEND_ORIGIN + path, method='GET',
                                         headers={'Accept': 'application/json' if path == '/openapi.json' else 'text/html'})
        try:
            try:
                response = opener.open(request, timeout=3)
            except urllib.error.HTTPError as error:
                # Redirects are reported as status codes, never followed.
                response = error
            with response:
                raw = response.read(MAX_DOC_BODY + 1)
                row = summarize_doc_response(path, response.code, response.headers.get_content_type(), raw)
        except (OSError, ValueError, urllib.error.URLError):
            row = {'path': path, 'status': 'UNAVAILABLE', 'http_status': None,
                   'content_type': None, 'size_bytes': 0, 'sha256': None}
        responses.append(row)
    return {'origin': BACKEND_ORIGIN, 'responses': responses}


def run_fixed(argv, max_bytes=16384):
    try:
        result = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, check=False, timeout=10)
        if len(result.stdout) > max_bytes:
            return None
        return result.returncode, result.stdout.decode('utf-8', 'strict')
    except (OSError, ValueError, UnicodeError, subprocess.TimeoutExpired):
        return None


def observe_dns():
    result = {'hostname': DOMAIN, 'status': 'UNAVAILABLE', 'ipv4': [], 'ipv6': [],
              'truncated': False}
    answers = queue.Queue(maxsize=1)

    def lookup():
        try:
            answers.put(socket.getaddrinfo(DOMAIN, 443, socket.AF_UNSPEC, socket.SOCK_STREAM))
        except OSError:
            answers.put(None)

    threading.Thread(target=lookup, daemon=True).start()
    try:
        rows = answers.get(timeout=10)
    except queue.Empty:
        return result
    if rows is None:
        return result
    addresses = {4: set(), 6: set()}
    for row in rows:
        try:
            address = ipaddress.ip_address(row[4][0])
            if '%' not in str(address):
                addresses[address.version].add(str(address))
        except (ValueError, IndexError, TypeError):
            continue
    result.update(status='OBSERVED', ipv4=sorted(addresses[4])[:16],
                  ipv6=sorted(addresses[6])[:16],
                  truncated=len(addresses[4]) > 16 or len(addresses[6]) > 16)
    return result


def observe_tcp(port):
    if port not in PORTS:
        raise ValueError('PORT_NOT_ALLOWLISTED')
    try:
        with socket.create_connection(('127.0.0.1', port), timeout=2):
            reachable = True
    except OSError:
        reachable = False
    return {'port': port, 'reachable': reachable}


def observe_service(name):
    if name not in SERVICES + (DOCS_UNIT,):
        raise ValueError('SERVICE_NOT_ALLOWLISTED')
    row = {'name': name, 'status': 'UNAVAILABLE'}
    observed = run_fixed(['/usr/bin/systemctl', 'show', name, '--no-pager',
                          '--property=LoadState,ActiveState,MainPID,FragmentPath'])
    if observed is None:
        return row
    code, text = observed
    # Absent units may return nonzero while supplying valid not-found state.
    if code not in {0, 1, 3, 4}:
        return row
    values = dict(line.split('=', 1) for line in text.splitlines() if '=' in line)
    if (values.get('LoadState') not in LOAD_STATES or
            values.get('ActiveState') not in ACTIVE_STATES or
            not re.fullmatch(r'[0-9]{1,10}', values.get('MainPID', ''))):
        return row
    fragment = values.get('FragmentPath', '')
    known = {'', '/etc/systemd/system/' + name, '/lib/systemd/system/' + name,
             '/usr/lib/systemd/system/' + name, '/run/systemd/system/' + name}
    row.update(status='OBSERVED', load_state=values['LoadState'],
               active_state=values['ActiveState'], main_pid=int(values['MainPID']),
               fragment_path=fragment if fragment in known else 'OTHER')
    return row


def classify_docs_journal(text):
    """Report fixed categories only, not journal messages or arbitrary matched values."""
    lowered = text.lower()
    release = '/opt/spinal/api-docs/releases/' + DOCS_DEPLOY_REVISION
    known_paths = {
        'docs_config': '/etc/spinal-api-docs/Caddyfile',
        'html_file': release + '/index.html',
        'openapi_file': release + '/openapi.json',
        'data_directory': '/var/lib/spinal-api-docs/data',
        'config_directory': '/var/lib/spinal-api-docs/config',
        'caddy_binary': '/usr/bin/caddy',
    }
    return {
        'permission_denied': bool(re.search(r'permission denied|operation not permitted|access is denied', lowered)),
        'startup_error': bool(re.search(r'failed to start|error during parsing|unrecognized directive|loading initial config|(?:loading|adapting) config.{0,100}(?:error|failed)|main process exited', lowered)),
        'bind_conflict': bool(re.search(r'address already in use|bind:.{0,50}(?:failed|error)', lowered)),
        'acme_error': bool(re.search(r'acme.{0,200}(?:error|failed)|(?:challenge|authorization).{0,200}(?:failed|invalid|timeout|timed out|connection)', lowered)),
        'connection_timeout_or_unreachable': bool(re.search(r'timeout during connect|i/o timeout|timed out|context deadline exceeded|connection refused|no route to host|network is unreachable', lowered)),
        'certificate_obtained': bool(re.search(r'certificate obtained successfully|certificate successfully obtained|certificate renewal succeeded', lowered)),
        'mentioned_paths': [key for key, path in known_paths.items() if path.lower() in lowered],
    }


def observe_docs_diagnostic():
    row = {'schema': 'api-docs-diagnostic-v1', 'unit_sha256_matches': False,
           'journal_status': 'NOT_READ'}
    path = Path('/etc/systemd/system') / DOCS_UNIT
    try:
        for parent in path.parents:
            info = parent.lstat()
            if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
                return row
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(descriptor, 'rb') as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022 or info.st_size > MAX_CONFIG:
                return row
            raw = stream.read(MAX_CONFIG + 1)
        if len(raw) > MAX_CONFIG or hashlib.sha256(raw).hexdigest() != DOCS_UNIT_SHA:
            return row
    except OSError:
        return row
    row['unit_sha256_matches'] = True
    service = observe_service(DOCS_UNIT)
    row['service_status'] = service['status']
    if service['status'] == 'OBSERVED':
        row.update(service_load=service['load_state'], service_active=service['active_state'],
                   service_main_pid=service['main_pid'])
    observed = run_fixed(['/usr/bin/journalctl', '-u', DOCS_UNIT, '-n', '100', '-o', 'cat', '--no-pager'],
                         max_bytes=262144)
    if observed is None or observed[0] != 0:
        row['journal_status'] = 'UNAVAILABLE'
        return row
    row.update(journal_status='OBSERVED', categories=classify_docs_journal(observed[1]))
    return row


def inspect_config_bytes(raw):
    """Return syntax hints only; this is deliberately not Caddy config validation."""
    text = raw.decode('utf-8', 'strict')
    lines = [line.split('#', 1)[0] for line in text.splitlines()]
    stripped = '\n'.join(lines)
    paths = {token.strip('"') for token in stripped.split()}
    upstream_ports = set()
    for line in lines:
        if re.search(r'\breverse_proxy\b', line):
            for found in re.findall(r'(?:127\.0\.0\.1|localhost|\[::1\]):([0-9]{1,5})\b', line):
                if 1 <= int(found) <= 65535:
                    upstream_ports.add(int(found))
    return {
        'hostname_mentioned': bool(re.search(r'(?<![A-Za-z0-9_.-])randogelion\.xyz(?![A-Za-z0-9_.-])', stripped)),
        'admin_off_mentioned': bool(re.search(r'(?m)^\s*admin\s+off\s*$', stripped)),
        'tls_directive_present': bool(re.search(r'(?m)^\s*tls(?:\s|$)', stripped)),
        'import_directive_present': bool(re.search(r'(?m)^\s*import(?:\s|$)', stripped)),
        'basic_auth_directive_present': bool(re.search(r'(?m)^\s*(?:basic_auth|basicauth)(?:\s|$)', stripped)),
        'route_paths': [route for route in ROUTES if route in paths],
        'local_upstream_ports': sorted(upstream_ports)[:32],
        'syntax_validated': False,
    }


def observe_config(name):
    if name not in CONFIGS:
        raise ValueError('CONFIG_NOT_ALLOWLISTED')
    row = {'path': name, 'status': 'UNAVAILABLE'}
    path = Path(name)
    try:
        for parent in reversed(path.parents):
            parent_stat = parent.lstat()
            if not stat.S_ISDIR(parent_stat.st_mode):
                row['status'] = 'REJECTED'
                return row
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(descriptor, 'rb') as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_CONFIG:
                row['status'] = 'REJECTED'
                return row
            raw = stream.read(MAX_CONFIG + 1)
        if len(raw) > MAX_CONFIG:
            row['status'] = 'REJECTED'
            return row
        row.update(inspect_config_bytes(raw))
        row.update(status='OBSERVED', size_bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
    except FileNotFoundError:
        row['status'] = 'ABSENT'
    except UnicodeError:
        row['status'] = 'REJECTED'
    except OSError:
        # O_NOFOLLOW rejects a final-component symlink; other I/O failures stay opaque.
        row['status'] = 'UNAVAILABLE'
    return row


def observe_caddy():
    name = '/usr/bin/caddy'
    row = {'path': name, 'status': 'UNAVAILABLE', 'version': None}
    try:
        info = Path(name).lstat()
    except FileNotFoundError:
        row['status'] = 'ABSENT'
        return row
    except OSError:
        return row
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022 or
            not info.st_mode & 0o111):
        row['status'] = 'REJECTED'
        return row
    observed = run_fixed([name, 'version'])
    if observed and observed[0] == 0:
        version = re.match(r'v[0-9]+\.[0-9]+\.[0-9]+(?:-[A-Za-z0-9.-]{1,64})?(?=\s|$)', observed[1])
        if version:
            row.update(status='OBSERVED', version=version[0])
    return row


def collect(revision):
    return {
        'schema': 'api-docs-preflight-v2', 'status': 'PASS', 'host': HOST,
        'source_revision': revision,
        'observed_at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'read_only': True, 'runtime_mutated': False, 'lean_executed': False,
        'credentials_read': False, 'api_requests_sent': True,
        'docs_requests_sent': True, 'worker_operations_sent': False,
        'backend8100': observe_backend8100(),
        'docs_diagnostic': observe_docs_diagnostic(),
        'dns': observe_dns(),
        'tcp_local': [observe_tcp(port) for port in PORTS],
        'services': [observe_service(name) for name in SERVICES],
        'configs': [observe_config(name) for name in CONFIGS],
        'caddy': observe_caddy(),
    }


def main():
    if len(sys.argv) != 2 or not re.fullmatch(r'[0-9a-f]{40}', sys.argv[1]):
        raise SystemExit('EXACT_SOURCE_REVISION_REQUIRED')
    if socket.gethostname().split('.')[0] != HOST or os.getuid() != 0:
        raise SystemExit('AUTHORIZED_NETCUP_ROOT_REQUIRED')
    value = collect(sys.argv[1])
    encoded = json.dumps(value, sort_keys=True, separators=(',', ':'))
    if len(encoded.encode('utf-8')) > 16384:
        raise SystemExit('API_DOCS_PREFLIGHT_OUTPUT_LIMIT')
    print('API_DOCS_PREFLIGHT=' + encoded)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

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


def run_fixed(argv):
    try:
        result = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, check=False, timeout=10)
        if len(result.stdout) > 16384:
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
    if name not in SERVICES:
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
        'schema': 'api-docs-preflight-v1', 'status': 'PASS', 'host': HOST,
        'source_revision': revision,
        'observed_at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'read_only': True, 'runtime_mutated': False, 'lean_executed': False,
        'credentials_read': False, 'api_requests_sent': False,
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

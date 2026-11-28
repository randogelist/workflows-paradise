#!/usr/bin/env python3
"""Fixed read-only Netcup observations. No privileged or compiler operations."""
import datetime
import hashlib
import json
import os
import pwd
import re
import socket
import stat
import subprocess
from pathlib import Path

EXPECTED_HOST = 'v2202607376101477840'
EXPECTED_USER = 'spinal-runner'
OPERATIONS = ['HOST_IDENTITY', 'SERVICE_STATES', 'LOOPBACK_TCP', 'LOOPBACK_HTTP']


def command(arguments, timeout=8):
    # No shell, caller commands, credentials or environment dump.
    try:
        completed = subprocess.run(arguments, capture_output=True, text=True,
                                   timeout=timeout, check=False)
        return completed.returncode, completed.stdout[:8192]
    except subprocess.TimeoutExpired:
        return 124, ''
    except OSError:
        return 127, ''


def service(unit):
    code, output = command(['/usr/bin/systemctl', 'show', unit,
                            '-p', 'Id', '-p', 'LoadState', '-p', 'ActiveState', '-p', 'SubState'])
    allowed = {'Id', 'LoadState', 'ActiveState', 'SubState'}
    fields = {}
    for line in output.splitlines():
        key, sep, value = line.partition('=')
        if sep and key in allowed:
            fields[key] = value
    return {'unit': unit, 'command_exit': code, 'properties': fields}


def tcp(port):
    try:
        with socket.create_connection(('127.0.0.1', port), timeout=2):
            return {'host': '127.0.0.1', 'port': port, 'state': 'ACCEPTED'}
    except ConnectionRefusedError:
        return {'host': '127.0.0.1', 'port': port, 'state': 'REFUSED'}
    except TimeoutError:
        return {'host': '127.0.0.1', 'port': port, 'state': 'TIMEOUT'}
    except OSError:
        return {'host': '127.0.0.1', 'port': port, 'state': 'UNAVAILABLE'}


def http(use_tls):
    url = ('https://randogelion.xyz/api/v1/status' if use_tls else
           'http://127.0.0.1:19435/api/v1/status')
    args = ['/usr/bin/curl', '-q', '--noproxy', '*', '--connect-timeout', '3', '--max-time', '7',
            '-sS', '-o', '/dev/null', '-w', '%{http_code}', '-H', 'Accept: application/json']
    if use_tls:
        args += ['--resolve', 'randogelion.xyz:443:127.0.0.1']
    code, output = command(args + [url], timeout=9)
    value = output.strip()
    status = int(value) if re.fullmatch(r'[1-5][0-9]{2}', value) else None
    return {'probe': 'LOOPBACK_HTTPS' if use_tls else 'LOOPBACK_API',
            'curl_exit': code, 'http_status': status,
            'authentication_sent': False, 'tls_verification_disabled': False}


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate request key')
        result[key] = value
    return result


def bounded_health(kind):
    # Only these fixed public health routes: never send tokens or request state.
    probes = {
        'dummy_lab': ('http://127.0.0.1:19436/healthz', 'LOOPBACK_DUMMY_LAB_HEALTH',
                      'Dummy service transport health only; not worker admission or proof.'),
        'binary_store': ('http://127.0.0.1:19437/healthz', 'LOOPBACK_BINARY_STORE_HEALTH',
                         'Storage service transport health only; not artifact integrity or certification.')
    }
    if kind not in probes:
        raise ValueError('Unsupported health probe')
    url, probe_name, scope = probes[kind]
    args = ['/usr/bin/curl', '-q', '--noproxy', '*', '--connect-timeout', '3',
            '--max-time', '7', '--max-filesize', '4096', '--max-redirs', '0',
            '--proto', '=http', '-sS', '-w', '\n%{http_code}',
            '-H', 'Accept: application/json', url]
    result = {'probe': probe_name, 'curl_exit': None,
              'http_status': None, 'authentication_sent': False,
              'response_fields': {}, 'response_limit_exceeded': False, 'health_verified': False,
              'scope': scope}
    process = None
    try:
        process = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        # Bound Python memory even if the local listener ignores Content-Length.
        # curl's own maximum duration bounds this read; no redirect is followed.
        output = process.stdout.read(4101)  # body<=4096 plus newline/status<=4
        if len(output) > 4100:
            process.kill()
            result['curl_exit'] = process.wait(timeout=2)
            result['response_limit_exceeded'] = True
            return result
        result['curl_exit'] = process.wait(timeout=2)
        body, separator, status = output.rpartition(b'\n')
        if separator and re.fullmatch(rb'[1-5][0-9]{2}', status):
            result['http_status'] = int(status)
        if result['curl_exit'] != 0 or len(body) > 4096:
            return result
        value = json.loads(body, object_pairs_hook=unique_object)
        if not isinstance(value, dict):
            return result
        if kind == 'dummy_lab':
            flags = {'simulation': True, 'proof_verified': False, 'lean_executed': False,
                     'binary_published': False, 'github_published': False}
            if (value.get('service') != 'dummy-api' or
                    value.get('status') not in {'ok', 'blocked'} or
                    type(value.get('worker_alive')) is not bool or
                    any(value.get(key) is not expected for key, expected in flags.items())):
                return result
            fields = ['status', 'service', 'worker_alive', *flags]
            healthy = value['status'] == 'ok' and value['worker_alive'] is True
        else:
            if (value.get('status') != 'ok' or value.get('service') != 'binary-store' or
                    value.get('persistent') is not True or
                    value.get('certified_admission') is not False):
                return result
            fields = ['status', 'service', 'persistent', 'certified_admission']
            healthy = True
        result['response_fields'] = {key: value[key] for key in fields}
        result['health_verified'] = result['http_status'] == 200 and healthy
    except subprocess.TimeoutExpired:
        result['curl_exit'] = 124
    except OSError:
        result['curl_exit'] = 127
    except (ValueError, UnicodeError, TypeError, RecursionError):
        pass  # Unknown or malformed bodies are never echoed into the report.
    finally:
        if process is not None:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=2)
            if process.stdout is not None:
                process.stdout.close()
    return result


def dummy_lab_health():
    return bounded_health('dummy_lab')


def binary_store_health():
    return bounded_health('binary_store')



def extraction_capacity():
    # Kernel counters and the existing Test03 cgroup. No containers are started.
    cg = Path('/sys/fs/cgroup')
    parent = cg / 'spinal.slice' / 'spinal-test03.slice'

    def value(path):
        try:
            return path.read_text().strip()
        except OSError:
            return None

    def counters(group):
        return {name: value(group / name) for name in
                ('cpu.max', 'cpuset.cpus.effective', 'memory.current', 'memory.max',
                 'memory.swap.max', 'pids.current')}

    memory = {}
    for line in Path('/proc/meminfo').read_text().splitlines():
        key, _, raw = line.partition(':')
        if key in ('MemTotal', 'MemAvailable', 'SwapTotal', 'SwapFree'):
            memory[key] = int(raw.split()[0]) * 1024
    scopes = []
    if parent.is_dir():
        for group in parent.glob('docker-*.scope'):
            if re.fullmatch(r'docker-[0-9a-f]{64}\.scope', group.name):
                scopes.append(counters(group))
    disk = os.statvfs('/opt')
    return {
        'logical_cpus_online': os.sysconf('SC_NPROCESSORS_ONLN'),
        'runner_cpu_affinity_count': len(os.sched_getaffinity(0)),
        'host_memory_bytes': memory,
        'opt_free_bytes': disk.f_bavail * disk.f_frsize,
        'docker': service('docker.service'),
        'slice_parent': counters(parent.parent),
        'test03_slice': counters(parent),
        'test03_docker_scopes': scopes,
    }


def main():
    host = socket.gethostname().split('.')[0]
    user = pwd.getpwuid(os.getuid()).pw_name
    if host != EXPECTED_HOST or user != EXPECTED_USER or os.getuid() == 0:
        raise SystemExit('OBSERVER_REFUSED: designated unprivileged Netcup runner required')
    request_path = Path(__file__).with_name('request.json')
    descriptor = os.open(request_path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(descriptor, 'rb') as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise SystemExit('OBSERVER_REFUSED: regular request file required')
        raw = stream.read(4097)
    if len(raw) > 4096:
        raise SystemExit('OBSERVER_REFUSED: request too large')
    request = json.loads(raw, object_pairs_hook=unique_object)
    if (not isinstance(request, dict) or set(request) != {'schema', 'request_id', 'expected_host', 'expected_user', 'read_only',
                        'operations', 'purpose'} or
            request['schema'] != 'netcup-connectivity-request-v1' or
            request['expected_host'] != EXPECTED_HOST or request['expected_user'] != EXPECTED_USER or
            request['read_only'] is not True or request['operations'] not in (OPERATIONS, OPERATIONS + ['EXTRACTION_CAPACITY']) or
            not isinstance(request['purpose'], str) or len(request['purpose']) > 512 or
            not isinstance(request['request_id'], str) or
            not re.fullmatch(r'NETCUP-CONNECTIVITY-[0-9]{8}-[0-9]{2}', request['request_id'])):
        raise SystemExit('OBSERVER_REFUSED: unsupported request')
    commit = os.environ.get('OBSERVER_COMMIT', '')
    run_id = os.environ.get('OBSERVER_RUN_ID', '')
    attempt = os.environ.get('OBSERVER_RUN_ATTEMPT', '')
    event = os.environ.get('OBSERVER_EVENT', '')
    if (not re.fullmatch(r'[0-9a-f]{40}', commit) or not run_id.isdecimal() or
            not attempt.isdecimal() or event not in {'push', 'workflow_dispatch'}):
        raise SystemExit('OBSERVER_REFUSED: authenticated workflow context required')
    runner_code, runner_text = command(['/usr/bin/systemctl', 'list-units', '--all', '--type=service',
                                       '--no-legend', '--no-pager', '--plain', '--full',
                                       'actions.runner.randogelist-workflows-paradise*'])
    runner_units = [line.split()[0] for line in runner_text.splitlines() if line.strip() and
                    re.fullmatch(r'actions\.runner\.randogelist-workflows-paradise[^\s/]*\.service',
                                 line.split()[0])]
    report = {
        'schema': 'netcup-connectivity-observation-v1',
        'request_id': request['request_id'],
        'request_sha256': 'sha256:' + hashlib.sha256(raw).hexdigest(),
        'observed_at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'provider_commit': commit, 'github_run_id': run_id, 'github_run_attempt': attempt,
        'github_event': event, 'runner_name': os.environ.get('OBSERVER_RUNNER'),
        'host': host, 'unix_user': user, 'uid': os.getuid(),
        'services': [service(unit) for unit in ['spinal-native-api.service',
                                               'spinal-native-https.service', 'ssh.service']],
        'runner_discovery_exit': runner_code,
        'runner_services': [service(unit) for unit in runner_units[:8]],
        'loopback_tcp': [tcp(port) for port in [22, 443, 19434, 19435, 19436, 19437]],
        'http': [http(False), http(True)],
        'dummy_lab_health': dummy_lab_health(),
        'binary_store_health': binary_store_health(),
        'observation_complete': True,
        'host_configuration_changed': False,
        'api_admission_verified': False,
        'lean_executed': False,
        'proof_evidence': False,
        'trust': 'GitHub workflow observation only; not a signed manager registration or proof receipt.'
    }
    if 'EXTRACTION_CAPACITY' in request['operations']:
        report['extraction_capacity'] = extraction_capacity()
    print('NETCUP_CONNECTIVITY_OBSERVATION=' + json.dumps(report, sort_keys=True))


if __name__ == '__main__':
    main()

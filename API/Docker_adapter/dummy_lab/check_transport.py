#!/usr/bin/env python3
"""Read-only Netcup check of actual lab ports, networks and host HTTP health."""
import datetime
import json
import os
import pwd
import re
import socket
import subprocess
import urllib.request
from pathlib import Path

PROJECT = 'spinal-system-dummy-v1'
PROFILE = 'system-joint-dummy-api-v1'
DOCKER = ['docker', '--host', 'unix:///var/run/docker.sock']
FLAGS = {'simulation': True, 'proof_verified': False, 'lean_executed': False,
         'binary_published': False, 'github_published': False}


class Obstruction(Exception):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def docker(*arguments):
    env = dict(os.environ)
    for name in ['DOCKER_CONTEXT', 'DOCKER_TLS_VERIFY', 'DOCKER_CERT_PATH']:
        env.pop(name, None)
    result = subprocess.run(DOCKER + list(arguments), capture_output=True, text=True,
                            timeout=10, env=env, check=False)
    if result.returncode:
        raise Obstruction('DOCKER_OBSERVATION_UNAVAILABLE')
    return result.stdout


def main():
    if (socket.gethostname().split('.')[0] != 'v2202607376101477840' or
            (os.getuid() != 0 and pwd.getpwuid(os.getuid()).pw_name != 'spinal-runner')):
        raise SystemExit('TRANSPORT_CHECK_REFUSED: authorized Netcup operator required')
    revision = os.environ.get('LAB_REVISION', '')
    if not re.fullmatch(r'[0-9a-f]{40}', revision):
        raise SystemExit('TRANSPORT_CHECK_REFUSED: exact source revision required')
    report = {'schema': 'dummy-lab-transport-v1', 'source_revision': revision,
              'status': 'FAIL', 'checks': [], 'authentication_sent': False, **FLAGS}

    def check(name, condition):
        report['checks'].append({'check': name, 'passed': bool(condition)})
        if not condition:
            raise Obstruction(name)

    try:
        ids = docker('ps', '-aq', '--filter', 'label=com.docker.compose.project=' + PROJECT).split()
        check('exactly_three_lab_containers', len(ids) == 3)
        containers = json.loads(docker('inspect', *ids))
        by_service = {item['Config']['Labels'].get('com.docker.compose.service'): item
                      for item in containers}
        check('expected_services', set(by_service) == {'api', 'compiler', 'binary-store'})
        check('matching_source_profile', all(
            item['Config']['Labels'].get('io.spinal.profile') == PROFILE and
            item['Config']['Labels'].get('io.spinal.source_revision') == revision
            for item in containers))
        check('containers_healthy', all(item['State']['Status'] == 'running' and
              item['State'].get('Health', {}).get('Status') == 'healthy' for item in containers))
        api, compiler, store = by_service['api'], by_service['compiler'], by_service['binary-store']
        expected_ports = {'8080/tcp': [{'HostIp': '127.0.0.1', 'HostPort': '19436'}]}
        check('api_actual_loopback_binding', api['NetworkSettings']['Ports'] == expected_ports)
        store_ports = {'8082/tcp': [{'HostIp': '127.0.0.1', 'HostPort': '19437'}]}
        check('store_actual_loopback_binding', store['NetworkSettings']['Ports'] == store_ports)
        check('store_frontend_and_backend', set(store['NetworkSettings']['Networks']) ==
              {PROJECT + '_frontend', PROJECT + '_backend'})
        check('store_persistent_volume', any(m.get('Type') == 'volume' and
              m.get('Name') == PROJECT + '_binary_store_data' and m.get('Destination') == '/data/store'
              for m in store['Mounts']))
        check('compiler_has_no_published_ports',
              all(not bindings for bindings in compiler['NetworkSettings']['Ports'].values()))
        check('api_frontend_and_backend',
              set(api['NetworkSettings']['Networks']) == {PROJECT + '_frontend', PROJECT + '_backend'})
        check('compiler_backend_only',
              set(compiler['NetworkSettings']['Networks']) == {PROJECT + '_backend'})
        networks = json.loads(docker('network', 'inspect', PROJECT + '_frontend', PROJECT + '_backend'))
        by_name = {item['Name']: item for item in networks}
        check('network_isolation', by_name[PROJECT + '_backend']['Internal'] is True and
              by_name[PROJECT + '_frontend']['Internal'] is False)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
        with opener.open('http://127.0.0.1:19436/healthz', timeout=5) as response:
            status = response.status
            raw = response.read(2049)
        check('host_health_http_200', status == 200 and len(raw) <= 2048)
        health = json.loads(raw.decode('utf-8'))
        check('host_health_identity', isinstance(health, dict) and
              health.get('service') == 'dummy-api' and health.get('status') == 'ok' and
              health.get('worker_alive') is True and
              all(health.get(key) is value for key, value in FLAGS.items()))
        with opener.open('http://127.0.0.1:19437/healthz', timeout=5) as response:
            store_status = response.status
            store_raw = response.read(2049)
        check('store_host_health_http_200', store_status == 200 and len(store_raw) <= 2048)
        store_health = json.loads(store_raw.decode('utf-8'))
        check('store_host_health_identity', isinstance(store_health, dict) and
              store_health.get('service') == 'binary-store' and store_health.get('status') == 'ok' and
              store_health.get('certified_admission') is False)
        report['store_published_ports'] = store_ports
        report['api_published_ports'] = expected_ports
        report['compiler_published_ports'] = []
        report['status'] = 'PASS'
    except Obstruction as error:
        report['obstruction'] = str(error)
    except Exception as error:
        report['obstruction'] = 'TRANSPORT_OBSERVATION_FAILED'
        report['exception_type'] = type(error).__name__
    report['observed_at_utc'] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    destination = Path(os.environ['TRANSPORT_REPORT_PATH'])
    temporary = destination.with_suffix('.tmp')
    temporary.write_text(json.dumps(report, indent=2) + '\n')
    temporary.chmod(0o600)
    temporary.replace(destination)
    print('DUMMY_LAB_TRANSPORT=' + json.dumps(report, sort_keys=True))
    return 0 if report['status'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())

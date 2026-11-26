#!/usr/bin/env python3
"""Inspect Docker capability on the designated Netcup runner without elevation."""
import json
import os
import pwd
import socket
import subprocess


def main():
    host = socket.gethostname().split('.')[0]
    user = pwd.getpwuid(os.getuid()).pw_name
    if host != 'v2202607376101477840' or user != 'spinal-runner' or os.getuid() == 0:
        raise SystemExit('Designated unprivileged Netcup runner required')
    os.environ.pop('DOCKER_CONTEXT', None)
    os.environ.pop('DOCKER_TLS_VERIFY', None)
    os.environ.pop('DOCKER_CERT_PATH', None)
    try:
        info = subprocess.run(['docker', '--host', 'unix:///var/run/docker.sock', 'info', '--format', '{{.ServerVersion}}'],
                              capture_output=True, text=True, timeout=10)
        compose = subprocess.run(['docker', '--host', 'unix:///var/run/docker.sock', 'compose', 'version', '--short'],
                                 capture_output=True, text=True, timeout=10)
        permitted = info.returncode == 0 and compose.returncode == 0
        reason = ('AVAILABLE' if permitted else
                  'DOCKER_PERMISSION_DENIED' if 'permission denied' in info.stderr.lower() else
                  'DOCKER_OR_COMPOSE_UNAVAILABLE')
    except (OSError, subprocess.TimeoutExpired):
        permitted, reason = False, 'DOCKER_OR_COMPOSE_UNAVAILABLE'
    report = {'schema': 'dummy-lab-preflight-v1', 'host': host, 'user': user,
              'docker_access': permitted, 'reason': reason, 'privileges_changed': False}
    print('DUMMY_LAB_PREFLIGHT=' + json.dumps(report, sort_keys=True))
    if os.environ.get('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a') as stream:
            stream.write('docker_access=' + str(permitted).lower() + '\n')


if __name__ == '__main__':
    main()

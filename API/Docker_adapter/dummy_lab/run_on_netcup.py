#!/usr/bin/env python3
"""Run the dummy integration test on Netcup without Docker authority or real Lean."""
import json
import os
import pwd
import secrets
import socket
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent


def port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def ready(url, process):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for _ in range(100):
        if process.poll() is not None:
            raise RuntimeError('Dummy service exited during startup')
        try:
            with opener.open(url, timeout=0.5) as r:
                if json.load(r).get('status') == 'ok':
                    return
        except Exception:
            time.sleep(0.1)
    raise RuntimeError('Dummy service startup timeout')


def main():
    if (socket.gethostname().split('.')[0] != 'v2202607376101477840' or
            pwd.getpwuid(os.getuid()).pw_name != 'spinal-runner' or os.getuid() == 0):
        raise SystemExit('Run only on the designated unprivileged Netcup runner')
    processes = []
    with tempfile.TemporaryDirectory(prefix='spinal-dummy-test-') as name:
        root = Path(name)
        for token in ['api_token', 'compiler_token']:
            p = root / token
            p.write_text(secrets.token_hex(32))
            p.chmod(0o600)
        compiler_port, api_port = port(), port()
        while compiler_port == api_port:
            api_port = port()
        env = os.environ.copy()
        env.update(API_BIND='127.0.0.1', API_PORT=str(api_port),
                   COMPILER_BIND='127.0.0.1', COMPILER_PORT=str(compiler_port),
                   API_TOKEN_FILE=str(root/'api_token'), COMPILER_TOKEN_FILE=str(root/'compiler_token'),
                   COMPILER_URL=f'http://127.0.0.1:{compiler_port}/compile',
                   FIXTURE_PATH=str(HERE.parents[1]/'spec/testbase/test01-mixed-feed/fixture.json'),
                   STATE_PATH=str(root/'lab.sqlite'), API_URL=f'http://127.0.0.1:{api_port}',
                   REPORT_PATH=str(root/'test-report.json'), PYTHONDONTWRITEBYTECODE='1')
        log = (root/'service.log').open('wb')
        try:
            compiler = subprocess.Popen(['python3', str(HERE/'compiler.py')], env=env, stdout=log, stderr=log)
            processes.append(compiler)
            ready(f'http://127.0.0.1:{compiler_port}/healthz', compiler)
            api = subprocess.Popen(['python3', str(HERE/'api.py')], env=env, stdout=log, stderr=log)
            processes.append(api)
            ready(f'http://127.0.0.1:{api_port}/healthz', api)
            subprocess.run(['python3', str(HERE/'test_e2e.py')], env=env, check=True, timeout=90)
            api.terminate()
            api.wait(timeout=10)
            api = subprocess.Popen(['python3', str(HERE/'api.py')], env=env, stdout=log, stderr=log)
            processes.append(api)
            ready(f'http://127.0.0.1:{api_port}/healthz', api)
            subprocess.run(['python3', str(HERE/'test_e2e.py'), '--verify-history', env['REPORT_PATH']],
                           env=env, check=True, timeout=20)
        finally:
            if (root/'test-report.json').exists():
                report = json.loads((root/'test-report.json').read_text())
                report['execution_environment'] = 'NETCUP_UNPRIVILEGED_PROCESS_INTEGRATION'
                report['docker_deployment_verified'] = False
                report['provider_commit'] = os.environ.get('GITHUB_SHA')
                (HERE/'netcup-test-report.json').write_text(json.dumps(report, indent=2)+'\n')
                print('DUMMY_LAB_INTEGRATION_REPORT='+json.dumps(report, sort_keys=True))
            for process in reversed(processes):
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
            log.close()


if __name__ == '__main__':
    main()

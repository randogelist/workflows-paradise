#!/usr/bin/env python3
"""Run three-service and storage-recovery tests on Netcup without Docker or Lean."""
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


def stop(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)


def main():
    if (socket.gethostname().split('.')[0] != 'v2202607376101477840' or
            pwd.getpwuid(os.getuid()).pw_name != 'spinal-runner' or os.getuid() == 0):
        raise SystemExit('Run only on the designated unprivileged Netcup runner')
    processes = []
    outage = {'store_stopped_before_workflow': False, 'pending_archival_observed': False,
              'api_restarted_while_pending': False, 'store_restarted': False}
    with tempfile.TemporaryDirectory(prefix='spinal-dummy-test-') as name:
        root = Path(name)
        for token in ['api_token', 'compiler_token', 'store_write_token', 'store_read_token']:
            p = root / token
            p.write_text(secrets.token_hex(32))
            p.chmod(0o600)
        ports = set()
        while len(ports) < 3:
            ports.add(port())
        compiler_port, api_port, store_port = sorted(ports)
        gate = root / 'gate'
        gate.mkdir(mode=0o700)
        env = os.environ.copy()
        env.update(API_BIND='127.0.0.1', API_PORT=str(api_port),
                   COMPILER_BIND='127.0.0.1', COMPILER_PORT=str(compiler_port),
                   API_TOKEN_FILE=str(root/'api_token'), COMPILER_TOKEN_FILE=str(root/'compiler_token'),
                   STORE_BIND='127.0.0.1', STORE_PORT=str(store_port), STORE_DATA_DIR=str(root/'store'),
                   STORE_URL=f'http://127.0.0.1:{store_port}',
                   STORE_WRITE_TOKEN_FILE=str(root/'store_write_token'),
                   STORE_READ_TOKEN_FILE=str(root/'store_read_token'),
                   COMPILER_URL=f'http://127.0.0.1:{compiler_port}/compile',
                   FIXTURE_PATH=str(HERE.parents[1]/'spec/testbase/test01-mixed-feed/fixture.json'),
                   STATE_PATH=str(root/'lab.sqlite'), API_URL=f'http://127.0.0.1:{api_port}',
                   REPORT_PATH=str(root/'test-report.json'), STORE_REPORT_PATH=str(root/'store-report.json'),
                   DUMMY_TEST_GATE_DIR=str(gate), PYTHONDONTWRITEBYTECODE='1')
        log = (root/'service.log').open('wb')

        def start(script, endpoint):
            process = subprocess.Popen(['python3', str(HERE/script)], env=env, stdout=log, stderr=log)
            processes.append(process)
            ready(endpoint, process)
            return process

        try:
            store = start('binary_store.py', env['STORE_URL'] + '/healthz')
            compiler = start('compiler.py', f'http://127.0.0.1:{compiler_port}/healthz')
            api = start('api.py', env['API_URL'] + '/healthz')
            subprocess.run(['python3', str(HERE/'test_store.py')], env=env, check=True, timeout=30)
            stop(store)
            outage['store_stopped_before_workflow'] = True
            workflow = subprocess.Popen(['python3', str(HERE/'test_e2e.py')], env=env)
            processes.append(workflow)
            deadline = time.monotonic() + 45
            while not (gate/'outbox-pending.json').exists():
                if workflow.poll() is not None:
                    raise RuntimeError('Workflow exited before pending archival was observed')
                if time.monotonic() >= deadline:
                    raise RuntimeError('Pending archival observation deadline')
                time.sleep(0.1)
            outage['pending_archival_observed'] = True
            stop(api)
            api = start('api.py', env['API_URL'] + '/healthz')
            outage['api_restarted_while_pending'] = True
            store = start('binary_store.py', env['STORE_URL'] + '/healthz')
            outage['store_restarted'] = True
            (gate/'recovery-complete.json').write_text('{"services_restarted":true}\n')
            if workflow.wait(timeout=75) != 0:
                raise RuntimeError('Workflow failed after storage recovery')
            # A second restart verifies completed metadata and object durability.
            stop(api)
            stop(store)
            store = start('binary_store.py', env['STORE_URL'] + '/healthz')
            api = start('api.py', env['API_URL'] + '/healthz')
            subprocess.run(['python3', str(HERE/'test_e2e.py'), '--verify-history', env['REPORT_PATH']],
                           env=env, check=True, timeout=30)
            subprocess.run(['python3', str(HERE/'test_store.py'), '--verify-history', env['STORE_REPORT_PATH']],
                           env=env, check=True, timeout=30)
        finally:
            for process in reversed(processes):
                stop(process)
            log.close()
            for source, destination, marker in [
                    ('test-report.json', 'netcup-test-report.json', 'DUMMY_LAB_INTEGRATION_REPORT='),
                    ('store-report.json', 'netcup-store-report.json', 'BINARY_STORE_INTEGRATION_REPORT=')]:
                if (root/source).exists():
                    report = json.loads((root/source).read_text())
                    report['execution_environment'] = 'NETCUP_UNPRIVILEGED_PROCESS_INTEGRATION'
                    report['docker_deployment_verified'] = False
                    report['provider_commit'] = os.environ.get('GITHUB_SHA')
                    if source == 'test-report.json':
                        report['storage_outage_driver'] = outage
                    (HERE/destination).write_text(json.dumps(report, indent=2)+'\n')
                    print(marker + json.dumps(report, sort_keys=True))


if __name__ == '__main__':
    main()

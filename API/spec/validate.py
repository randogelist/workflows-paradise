#!/usr/bin/env python3
"""Static provider checks. Never import a runtime or execute Lean/Docker."""
import argparse
import ast
import hashlib
import json
import re
import shlex
import subprocess
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
EXPECTED_ROUTES = {
    ('POST', '/api/v1/reset_target'), ('POST', '/api/v1/feed'),
    ('GET', '/api/v1/status/{request_id}'), ('POST', '/api/v1/reset_local'),
    ('POST', '/api/v1/supply_identity'),
}


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate JSON key: ' + key)
        result[key] = value
    return result


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=unique_object)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-tree-json', type=Path,
                        help='Authoritative GitHub source tree for pre-commit validation')
    args = parser.parse_args()
    state = read_json(ROOT / 'CURRENT_STATE.json')
    policy = read_json(ROOT / 'API/spec/workflow.json')
    snapshot = read_json(ROOT / 'API/Docker_adapter/legacy/SNAPSHOT.json')
    legacy = snapshot['snapshot_path']
    required = ['README.md', 'GPT.txt', 'INDEX-WORTHY.txt', 'VERSION',
                'PATCH-NOTES.json', 'GPT/spec/README.md', 'GPT/spec/GPT.txt',
                'API/spec/README.md', 'API/spec/workflow.json',
                'API/Docker_adapter/README.md', '.github/workflows/validate-provider.yml']
    for name in required:
        assert (ROOT / name).is_file(), 'missing: ' + name
    assert (ROOT / 'VERSION').read_text().strip() == state['provider']['version']
    assert state['provider']['branch'] == 'main'
    assert state['runtime']['admission_enabled'] is False
    assert state['proof_evidence_created'] is False
    assert state['migration']['downstream_pins_changed'] is False
    assert all(state['execution'][key] is False for key in
               ['local_lean', 'local_lake', 'local_kernel_audits', 'github_ci_lean'])
    assert {p.name for p in ROOT.iterdir() if p.is_dir() and not p.name.startswith('.')} == {'GPT', 'API'}
    assert len(policy['api']) == 5
    assert {(r['method'], r['path']) for r in policy['api']} == EXPECTED_ROUTES
    assert policy['work']['microgoals'] == ['M1', 'M2', 'M3']
    assert policy['work']['microgoal_submission_required'] is False
    assert policy['work']['microgoal_owner'] == 'GPT_WORKER_INTERNAL_REASONING'
    assert not any(name.startswith('microgoal_') for name in policy['work']['envelope'])
    assert policy['outcomes']['STRICT']['branch_rule'] == 'working_branch + "_unconditional"'
    assert policy['outcomes']['SOFT']['eligible_store'] == 'CONDITIONAL_ONLY'
    assert policy['outcomes']['DUMMY']['allowed_tiers'] == ['SOFT']
    assert 'sorryAx' in policy['work']['proof_policy']
    phases = set(policy['lifecycle']['phases'])
    reachable = {'DRAFT'}
    for start, end, condition in policy['lifecycle']['transitions']:
        assert start in phases and end in phases and condition
        assert end != 'COMPLETE' or start == 'PUBLISHING'
        assert not (start in {'FINALIZING', 'PUBLISHING'} and end in {'CANCELLING', 'ABORTED'})
    for _ in phases:
        reachable |= {end for start, end, _ in policy['lifecycle']['transitions'] if start in reachable}
    assert reachable == phases
    steps = [s[0] for s in policy['finalization']['steps']]
    order = ['CLAIM', 'LOCAL_COMMIT', 'CERTIFY', 'PACKAGE', 'DATABASE',
             'GITHUB_SOURCE', 'GITHUB_BINARY', 'GITHUB_FLAG', 'COMPLETE']
    assert [steps.index(s) for s in order] == sorted(steps.index(s) for s in order)
    assert len(steps) == len(set(steps)) and 'GITHUB_REGISTER' not in steps
    notes = read_json(ROOT / 'PATCH-NOTES.json')['notes']
    assert len({n['id'] for n in notes}) == len(notes)
    assert all(n['status'] in {'ACTIVE', 'CLEARED'} for n in notes)
    assert all(n['cleared_at_utc'] is not None for n in notes if n['status'] == 'CLEARED')

    source_paths = set()
    if args.source_tree_json:
        source = read_json(args.source_tree_json)
        assert source.get('truncated') is False
        assert source['sha'] in {snapshot['source_tree'], snapshot['source_commit']}
        children = [e for e in source['tree'] if '/' not in e['path']]
        children.sort(key=lambda e: e['path'] + ('/' if e['type'] == 'tree' else ''))
        raw = b''.join((e['mode'].lstrip('0') + ' ' + e['path']).encode() + b'\0' +
                       bytes.fromhex(e['sha']) for e in children)
        digest = hashlib.sha1(b'tree ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()
        assert digest == snapshot['source_tree'], 'source tree identity mismatch'
        assert sum(e['type'] == 'blob' for e in source['tree']) == snapshot['blob_count']
        source_paths = {e['path'] for e in source['tree']}
    else:
        result = subprocess.run(['git', 'ls-tree', 'HEAD', '--', legacy], cwd=ROOT,
                                check=True, capture_output=True, text=True)
        fields = result.stdout.strip().split()
        assert len(fields) == 4 and fields[:3] == ['040000', 'tree', snapshot['source_tree']], \
            'legacy snapshot must be the exact original tree'
        assert fields[3] == legacy

    active = [p for p in ROOT.rglob('*') if p.is_file()
              and not p.relative_to(ROOT).as_posix().startswith(legacy + '/')
              and '.git' not in p.relative_to(ROOT).parts]
    for path in active:
        if path.suffix == '.json':
            read_json(path)
        if path.suffix == '.md':
            for target in re.findall(r'\[[^\]]+\]\(([^)]+)\)', path.read_text()):
                if '://' in target or target.startswith('#'):
                    continue
                candidate = (path.parent / target.split('#')[0]).resolve()
                relative = candidate.relative_to(ROOT).as_posix()
                if candidate.exists():
                    continue
                assert relative.startswith(legacy + '/') and relative[len(legacy) + 1:] in source_paths, \
                    f'broken link: {path.relative_to(ROOT)} -> {target}'
    workflows = {p.name: p for p in (ROOT / '.github/workflows').glob('*')}
    assert set(workflows) == {'validate-provider.yml', 'netcup-connectivity.yml', 'netcup-dummy-lab.yml',
                              'netcup-root-admin.yml', 'publish-netcup-pilot-release.yml',
                              'netcup-primeroot1081.yml', 'netcup-response-v2.yml', 'netcup-score1081.yml',
                              'netcup-ranked-replication.yml', 'netcup-historical1081.yml', 'netcup-reverse-routes.yml', 'netcup-winner1081.yml'}
    winner = yaml.safe_load(workflows['netcup-winner1081.yml'].read_text())
    winner_events = winner.get('on', winner.get(True))
    assert winner_events == {'push': {'branches': ['main'], 'paths': ['API/Docker_adapter/root_admin/winner1081_request.json']}}
    assert winner['permissions'] == {'contents': 'read'}
    assert all(job['runs-on'] == ['self-hosted', 'linux', 'x64', 'spinal-relay'] for job in winner['jobs'].values())
    assert winner['jobs']['publish']['permissions'] == {'contents': 'write'}
    reverse = yaml.safe_load(workflows['netcup-reverse-routes.yml'].read_text())
    assert reverse.get('on', reverse.get(True)) == {'push': {'branches': ['main'], 'paths': [
        'API/Docker_adapter/root_admin/bitcoin_reverse_routes/request.json']}}
    assert reverse['permissions'] == {'contents': 'read'}
    assert all(j['runs-on'] == ['self-hosted','linux','x64','spinal-relay'] for j in reverse['jobs'].values())
    historical = yaml.safe_load(workflows['netcup-historical1081.yml'].read_text())
    historical_events = historical.get('on', historical.get(True))
    assert historical_events == {'push': {'branches': ['main'], 'paths': ['API/Docker_adapter/root_admin/historical1081_request.json']}}
    assert historical['permissions'] == {'contents': 'read'}
    assert all(job['runs-on'] == ['self-hosted', 'linux', 'x64', 'spinal-relay'] for job in historical['jobs'].values())
    assert historical['jobs']['publish']['permissions'] == {'contents': 'write'}
    ranked = yaml.safe_load(workflows['netcup-ranked-replication.yml'].read_text())
    ranked_events = ranked.get('on', ranked.get(True))
    assert ranked_events == {'push': {'branches': ['main'], 'paths': [
        'API/Docker_adapter/root_admin/bitcoin_ranked_replication/request.json']}}
    assert ranked['permissions'] == {'contents': 'read'}
    assert all(job['runs-on'] == ['self-hosted', 'linux', 'x64', 'spinal-relay']
               for job in ranked['jobs'].values())
    score = yaml.safe_load(workflows['netcup-score1081.yml'].read_text())
    score_events = score.get('on', score.get(True))
    assert set(score_events) == {'push', 'workflow_dispatch'}
    assert score_events['push'] == {'branches': ['main'], 'paths': ['API/Docker_adapter/root_admin/score1081_request.json']}
    score_operation = score_events['workflow_dispatch']['inputs']['operation']
    assert score_operation['default'] == 'status' and set(score_operation['options']) == {'start', 'status'}
    assert score['jobs']['score'].get('permissions', score['permissions']) == {'contents': 'read'}
    assert all(job['runs-on'] == ['self-hosted', 'linux', 'x64', 'spinal-relay'] for job in score['jobs'].values())
    response = yaml.safe_load(workflows['netcup-response-v2.yml'].read_text())
    triggers = response.get('on', response.get(True))
    assert set(triggers) == {'push'} and triggers['push']['branches'] == ['main']
    assert triggers['push']['paths'] == ['API/Docker_adapter/root_admin/bitcoin_response_v2/request.json']
    assert response['permissions'] == {'contents': 'read'}
    assert all(job['runs-on'] == ['self-hosted', 'linux', 'x64', 'spinal-relay']
               for job in response['jobs'].values())
    release_workflow = yaml.safe_load(workflows['publish-netcup-pilot-release.yml'].read_text())
    # PyYAML's YAML 1.1 loader also interprets the Actions "on" key as True.
    release_events = release_workflow.get('on', release_workflow.get(True))
    assert set(release_events) == {'workflow_call'} and release_workflow['permissions'] == {}
    assert set(release_workflow['jobs']) == {'publish'}
    release_job = release_workflow['jobs']['publish']
    assert release_job['runs-on'] == ['self-hosted', 'linux', 'x64', 'spinal-relay'] and release_job['permissions'] == {'contents': 'write'}
    assert 'refs/heads/main' in release_job['if'] and 'randogelist/workflows-paradise' in release_job['if']
    admin_model = yaml.safe_load(workflows['netcup-root-admin.yml'].read_text())
    assert admin_model['permissions'] == {'contents': 'read'}
    assert admin_model['jobs']['deploy'].get('permissions', admin_model['permissions']) == {'contents': 'read'}
    assert admin_model['jobs']['publish-pilot']['uses'] == './.github/workflows/publish-netcup-pilot-release.yml'
    workflow = workflows['validate-provider.yml'].read_text()
    assert 'workflow_dispatch:' in workflow and 'python3 API/spec/validate.py' in workflow
    assert 'persist-credentials: false' in workflow and 'contents: read' in workflow
    assert not re.search(r'^\s*(push|pull_request|schedule):', workflow, re.M)
    observer = workflows['netcup-connectivity.yml'].read_text()
    assert 'workflow_dispatch:' in observer
    assert 'branches: [main]' in observer
    assert 'paths:\n      - API/Docker_adapter/recovery/request.json' in observer
    assert 'runs-on: [self-hosted, linux, x64, spinal-relay]' in observer
    assert "github.repository == 'randogelist/workflows-paradise'" in observer
    assert "github.ref == 'refs/heads/main'" in observer
    assert 'persist-credentials: false' in observer and 'contents: read' in observer
    assert 'timeout-minutes: 3' in observer and 'cancel-in-progress: false' in observer
    assert not re.search(r'^\s*(pull_request|pull_request_target|schedule):', observer, re.M)
    assert 'secrets.' not in observer and 'sudo' not in observer
    recovery = ROOT / 'API/Docker_adapter/recovery'
    request = read_json(recovery / 'request.json')
    assert request['schema'] == 'netcup-connectivity-request-v1'
    assert request['read_only'] is True
    assert request['expected_host'] == 'v2202607376101477840'
    assert request['expected_user'] == 'spinal-runner'
    assert request['operations'] == ['HOST_IDENTITY', 'SERVICE_STATES', 'LOOPBACK_TCP', 'LOOPBACK_HTTP']
    observer_code = (recovery / 'observe.py').read_text()
    ast.parse(observer_code)  # Do not import or execute the host observer locally.
    assert "os.O_RDONLY | os.O_NOFOLLOW" in observer_code
    assert "object_pairs_hook=unique_object" in observer_code
    assert "'127.0.0.1'" in observer_code and "'--noproxy', '*'" in observer_code
    assert "['/usr/bin/curl', '-q', '--noproxy'" in observer_code
    assert 'shell=True' not in observer_code and 'sudo' not in observer_code
    lab = ROOT / 'API/Docker_adapter/dummy_lab'
    for script in lab.glob('*.py'):
        ast.parse(script.read_text())
    dockerignore = (lab / '.dockerignore').read_text().splitlines()
    assert dockerignore[0] == '*' and all(re.fullmatch(r'![A-Za-z0-9_.-]+', line) for line in dockerignore[1:])
    build_context_files = {line[1:] for line in dockerignore[1:]}
    for name in ['Dockerfile.api', 'Dockerfile.compiler', 'Dockerfile.store']:
        dockerfile = (lab / name).read_text()
        assert 'python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64' in dockerfile
        assert 'USER 10001:10001' in dockerfile
        for line in dockerfile.splitlines():
            if line.startswith('COPY '):
                copy_paths = [part for part in shlex.split(line)[1:] if not part.startswith('--')]
                assert all(path in build_context_files for path in copy_paths[:-1]), name + ': COPY source excluded by .dockerignore'
    compose = (lab / 'compose.yaml').read_text()
    compose_model = yaml.safe_load(compose)
    services = compose_model['services']
    assert set(services) == {'api', 'compiler', 'binary-store'}
    for service, config in services.items():
        mounts = config.get('tmpfs')
        assert mounts == ['/tmp:size=16m,mode=1777'], service + ': split or invalid tmpfs mount'
    assert set(services['api']['networks']) == {'frontend', 'backend'}
    assert services['compiler']['networks'] == ['backend']
    assert set(services['binary-store']['networks']) == {'frontend', 'backend'}
    assert services['binary-store']['ports'] == ['127.0.0.1:19437:8082']
    assert services['binary-store']['volumes'] == ['binary_store_data:/data/store']
    assert 'store_read_token' not in services['api']['secrets']
    assert services['compiler']['secrets'] == ['compiler_token']
    assert services['api']['ports'] == ['127.0.0.1:19436:8080']
    assert not services['compiler'].get('ports')
    assert compose_model['networks']['backend']['internal'] is True
    assert not compose_model['networks']['frontend'].get('internal', False)
    assert '127.0.0.1:19436:8080' in compose and 'internal: true' in compose
    assert compose.count('read_only: true') == 3 and compose.count('cap_drop: [ALL]') == 3
    assert 'docker.sock' not in compose and 'privileged:' not in compose
    lab_workflow = workflows['netcup-dummy-lab.yml'].read_text()
    assert 'paths:\n      - API/Docker_adapter/dummy_lab/deployment-request.json' in lab_workflow
    assert "steps.preflight.outputs.docker_access == 'true'" in lab_workflow
    assert 'runs-on: [self-hosted, linux, x64, spinal-relay]' in lab_workflow
    assert 'persist-credentials: false' in lab_workflow and 'contents: read' in lab_workflow
    assert 'sudo' not in lab_workflow and 'secrets.' not in lab_workflow
    assert not re.search(r'^\s*(pull_request|pull_request_target|schedule):', lab_workflow, re.M)
    assert read_json(lab / 'contract.json')['production_compatible'] is False
    store_contract = read_json(lab / 'store-contract.json')
    assert store_contract['certified_admission'] is False
    assert store_contract['eligible_for_supply'] is False
    assert store_contract['manifest']['classification'] == ['DUMMY', 'UNVERIFIED']
    assert store_contract['worker_operations_changed'] is False
    admin = ROOT / 'API/Docker_adapter/root_admin'
    for script in admin.glob('*.py'):
        ast.parse(script.read_text())
    admin_workflow = workflows['netcup-root-admin.yml'].read_text()
    assert 'branches: [main]' in admin_workflow
    assert 'API/Docker_adapter/root_admin/request.json' in admin_workflow
    assert 'runs-on: [self-hosted, linux, x64, spinal-relay]' in admin_workflow
    assert 'persist-credentials: false' in admin_workflow and 'contents: read' in admin_workflow
    assert not re.search(r'^\s*(pull_request|pull_request_target|schedule):', admin_workflow, re.M)
    assert 'secrets.' not in admin_workflow
    assert state['root_administration']['public_domain_enabled'] is False
    assert state['root_administration']['worker_operations_changed'] is False
    print('ROOT_ADMIN_STATIC_INSPECTION=PASS; ROOT_EXECUTION=NOT_RUN_LOCALLY')
    publisher = ROOT / 'API/Docker_adapter/testboke_publisher'
    for script in publisher.glob('*.py'):
        ast.parse(script.read_text())
    assert (publisher / 'install.sh').is_file()
    assert (publisher / 'selftest_publish.py').is_file()
    publication_contract = read_json(publisher / 'contract.json')
    assert 'randogelist/Testboke' in json.dumps(publication_contract)
    assert services['api']['environment']['PUBLISHER_TOKEN_FILE'] == '/run/secrets/publisher_token'
    assert services['api']['environment']['TESTBOKE_POLICY_FILE'] == '/run/secrets/testboke_policy'
    assert 'publisher_token' not in services['compiler']['secrets']
    print('TESTBOKE_PUBLISHER_STATIC_INSPECTION=PASS; GITHUB_PUBLICATION=NOT_RUN_LOCALLY')
    real_lab = ROOT / 'API/Docker_adapter/lean_lab'
    for script in real_lab.glob('*.py'):
        ast.parse(script.read_text())
    real_compose = yaml.safe_load((real_lab / 'compose.yaml').read_text())
    assert set(real_compose['services']) == {'api', 'compiler'}
    assert real_compose['services']['api']['ports'] == ['127.0.0.1:19450:8080']
    assert not real_compose['services']['compiler'].get('ports')
    assert real_compose['services']['compiler']['secrets'] == ['compiler_token']
    assert real_compose['networks']['backend']['internal'] is True
    assert 'docker.sock' not in (real_lab / 'compose.yaml').read_text()
    allowed = {line[1:] for line in (real_lab / '.dockerignore').read_text().splitlines() if line.startswith('!')}
    for name in ['Dockerfile.api', 'Dockerfile.compiler']:
        for line in (real_lab / name).read_text().splitlines():
            if line.startswith('COPY '):
                arguments = shlex.split(line)[1:]
                while arguments and arguments[0].startswith('--'):
                    assert arguments[0].startswith(('--chown=', '--chmod='))
                    arguments.pop(0)
                assert len(arguments) >= 2
                assert all(path in allowed and (real_lab / path).is_file() for path in arguments[:-1])
    assert (real_lab / 'Audit.lean').is_file()
    assert state['test02']['certified_admission'] is False
    print('TEST02_STATIC_INSPECTION=PASS; LEAN_EXECUTION=NOT_RUN_LOCALLY')
    print('DUMMY_LAB_STATIC_INSPECTION=PASS; DUMMY_RUNTIME=NOT_RUN_LOCALLY')
    print('NETCUP_OBSERVER_STATIC_INSPECTION=PASS; OBSERVER_EXECUTION=NOT_RUN_LOCALLY')
    subprocess.run(['python3', str(ROOT / 'API/spec/testbase/validate.py')], check=True)
    subprocess.run(['python3', str(ROOT / 'API/spec/check_api.py')], check=True)
    print('PROVIDER_STATIC_VALIDATION=PASS')
    print('LAYOUT=GPT/spec,API/spec,API/Docker_adapter')
    print('PUBLIC_OPERATIONS=5; LEGACY_TREE=VERIFIED; LEAN_EXECUTION=NONE')


if __name__ == '__main__':
    main()

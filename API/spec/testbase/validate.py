#!/usr/bin/env python3
"""Validate source fixtures statically. This script never invokes Lean or Lake."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from source_metrics import analyze

ROOT = Path(__file__).resolve().parent
SOURCE_COMMIT = 'db584cd6d46c92f209a44c0f1c829460d327499d'


def no_duplicates(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate JSON key: ' + key)
        result[key] = value
    return result


def main():
    manifest = json.loads((ROOT / 'manifest.json').read_text(), object_pairs_hook=no_duplicates)
    assert manifest['source']['commit'] == SOURCE_COMMIT
    assert manifest['source']['repository'] == 'leanprover-community/mathlib4'
    assert manifest['source']['toolchain'] == 'leanprover/lean4:v4.33.0'
    cases = manifest['cases']
    assert len(cases) == 100
    template_bytes = (ROOT / 'snap-contract.json').read_bytes()
    template = json.loads(template_bytes, object_pairs_hook=no_duplicates)
    template_sha = hashlib.sha256(template_bytes).hexdigest()
    assert template['template_only'] is True
    assert template['initial_status'] == 'UNARMED'
    assert template['intended_terminal_event'] == 'SUCCESS_SNAP'
    assert template['tier'] == 'STRICT' and template['construction'] == 'ROOT'
    assert template['required_test_profile'] == 'PRODUCTION_NON_DUMMY'
    assert all(value is None for value in template['receipt_defaults'].values())
    assert manifest['snap_contracts']['template_sha256'] == template_sha
    assert manifest['snap_contracts']['count'] == 100
    assert all(manifest['snap_contracts'][key] == 0 for key in ['actual_registrations', 'triggered', 'completed'])
    assert len({c['snap_contract']['fixture_contract_id'] for c in cases}) == 100
    assert len({c['snap_contract']['suggested_publication_branch'] for c in cases}) == 100
    assert [c['id'] for c in cases] == [f'CASE{i:03}' for i in range(1, 101)]
    assert len({c['source_path'] for c in cases}) == len(cases)
    assert len({c['sha256'] for c in cases}) == len(cases)
    expected_paths = {c['path'] for c in cases}
    actual_paths = {p.relative_to(ROOT).as_posix() for p in (ROOT / 'cases').rglob('*.lean')}
    assert actual_paths == expected_paths
    counts = []
    for case in cases:
        relative = Path(case['path'])
        assert not relative.is_absolute() and '..' not in relative.parts
        assert case['path'] == 'cases/' + case['source_path']
        assert case['source_path'].startswith('Mathlib/') and case['source_path'].endswith('.lean')
        assert case['module'] == case['source_path'][:-5].replace('/', '.')
        data = (ROOT / relative).read_bytes()
        actual = analyze(data)
        for key in actual:
            assert case[key] == actual[key], f'{case["id"]}: {key} mismatch'
        assert 80 <= actual['code_lines'] <= 120
        assert actual['declaration_count'] >= 1 and not actual['forbidden_tokens']
        assert 'Copyright' in data.decode()[:1000]
        assert 'Apache 2.0' in data.decode()[:1000]
        assert actual['git_blob_sha'] == case['upstream_blob_sha']
        assert case['source_url'] == f'https://github.com/leanprover-community/mathlib4/blob/{SOURCE_COMMIT}/{case["source_path"]}'
        assert case['execution_status'] == 'NOT_RUN'
        assert case['certificate'] is None
        snap = case['snap_contract']
        assert snap['fixture_contract_id'] == case['id'] + '-SUCCESS_SNAP'
        assert snap['template'] == 'snap-contract.json' and snap['template_sha256'] == template_sha
        assert snap['source_path'] == case['source_path'] and snap['source_sha256'] == case['sha256']
        assert snap['intended_terminal_event'] == 'SUCCESS_SNAP' and snap['initial_status'] == 'UNARMED'
        assert all(snap[key] is None for key in ['target_binding', 'registration_id', 'trigger_receipt', 'terminal_receipt'])
        assert snap['suggested_publication_branch'] == snap['suggested_working_branch'] + '_unconditional'
        assert snap['branches_created'] is False
        counts.append(actual['code_lines'])
    for item in manifest['upstream_files']:
        data = (ROOT / item['path']).read_bytes()
        assert hashlib.sha256(data).hexdigest() == item['sha256']
        assert hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest() == item['upstream_blob_sha']
    assert (ROOT / 'upstream/lean-toolchain').read_text().strip() == manifest['source']['toolchain']
    assert manifest['statistics']['total_code_lines'] == sum(counts)
    assert manifest['statistics']['min_code_lines'] == min(counts)
    assert manifest['statistics']['max_code_lines'] == max(counts)
    assert manifest['classification'] == 'EXEMPLARY_SOURCE_FIXTURES_NOT_CERTIFIED_SUPPLY'
    subprocess.run([sys.executable, str(ROOT / 'test01-mixed-feed/validate.py')], check=True)
    print(f'TESTBASE_STATIC_VALIDATION=PASS; CASES=100; CODE_LINES={min(counts)}..{max(counts)}')
    print('LEAN_EXECUTION=NONE; NETCUP_COMPILATION=NOT_RUN')
    print('SNAP_CONTRACTS=100; INITIAL_STATE=UNARMED; ACTUAL_SUCCESS_SNAPS=0')


if __name__ == '__main__':
    main()

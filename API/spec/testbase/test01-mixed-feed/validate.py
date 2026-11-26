#!/usr/bin/env python3
"""Reconstruct the proposed FEED sequence as text; never execute Lean."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TB = ROOT.parent


def digest(data):
    return hashlib.sha256(data).hexdigest()


def main():
    fixture_bytes = (ROOT / 'fixture.json').read_bytes()
    fixture = json.loads(fixture_bytes)
    protocol = json.loads((ROOT / 'protocol.json').read_text())
    manifest = json.loads((TB / 'manifest.json').read_text())
    case = next(c for c in manifest['cases'] if c['id'] == 'CASE016')
    original = (TB / case['path']).read_bytes()
    original_lines = original.decode().splitlines(keepends=True)
    assert digest(fixture_bytes) == protocol['fixture_sha256']
    assert fixture['source_case'] == case['id']
    assert fixture['source_path'] == case['source_path']
    assert fixture['upstream_blob_sha'] == case['upstream_blob_sha']
    assert digest(original) == fixture['final_source_sha256'] == case['sha256']
    assert (ROOT / fixture['case_path']).resolve() == (TB / case['path']).resolve()
    assert len(original_lines) == 150 and fixture['batch_lines'] == 25
    assert fixture['windows'] == 6 and fixture['batch_count'] == 12
    assert fixture['wrong_batches'] == fixture['correct_batches'] == 6
    assert fixture['baseline_counts_as_feed'] is False
    assert fixture['retry_counts_as_new_batch'] is False
    assert fixture['expectations_are_observations'] is False
    assert fixture['expected_full_module_failures'] == 11
    assert fixture['expected_full_module_passes'] == 1
    anchors = fixture['fault_lines_1based']
    assert anchors == [8, 37, 53, 77, 107, 146]
    # These are source selections, not canonical elaborated-type verification.
    assert original_lines[144].startswith('theorem mulCayley_compl_singleton_one ')
    assert protocol['target']['qualified_declaration'] == 'SimpleGraph.mulCayley_compl_singleton_one'
    assert protocol['target']['elaborated_type_digest'] is None
    assert [g['id'] for g in protocol['microgoals']] == ['M1', 'M2', 'M3']
    assert protocol['registration']['path'] == '/api/v1/reset_target'
    assert protocol['feed_protocol']['path'] == '/api/v1/feed'
    assert protocol['observation']['path'] == '/api/v1/status/{request_id}'
    assert protocol['snap_contract']['blueprint_sha256'] == digest((TB / 'snap-contract.json').read_bytes())
    assert protocol['snap_contract']['fixture_contract_id'] == case['snap_contract']['fixture_contract_id']
    assert protocol['snap_contract']['current_status'] == 'UNARMED'
    assert protocol['setup']['registration_id'] is None
    assert protocol['setup']['actual_working_branch'] is None
    assert protocol['setup']['actual_publication_branch'] is None

    baseline = fixture['baseline_utf8'].encode()
    assert digest(baseline) == fixture['baseline_sha256']
    state = baseline.decode().splitlines(keepends=True)
    assert len(state) == 150
    changed = [i + 1 for i, pair in enumerate(zip(state, original_lines)) if pair[0] != pair[1]]
    assert changed == anchors
    for i, line in enumerate(anchors, 1):
        assert state[line - 1] == f'__TEST01_SEED_WINDOW_{i:02d}__\n'
    labels = set()
    batches = fixture['batches']
    assert len(batches) == 12
    for seq, batch in enumerate(batches, 1):
        window = (seq + 1) // 2
        kind = 'WRONG' if seq % 2 else 'CORRECT'
        start = (window - 1) * 25
        assert batch['sequence'] == seq and batch['window'] == window
        assert batch['intentional_class'] == kind
        assert batch['line_count'] == 25 and batch['line_start_1based'] == start + 1
        assert batch['submission_label'] not in labels
        labels.add(batch['submission_label'])
        assert digest(''.join(state).encode()) == batch['expected_before_source_sha256']
        payload = batch['replacement_utf8'].encode()
        assert digest(payload) == batch['replacement_sha256']
        replacement = payload.decode().splitlines(keepends=True)
        assert len(replacement) == 25 and all(line.endswith('\n') for line in replacement)
        expected = original_lines[start:start + 25].copy()
        if kind == 'WRONG':
            expected[anchors[window - 1] - 1 - start] = f'__TEST01_BAD_WINDOW_{window:02d}__\n'
        assert replacement == expected
        state[start:start + 25] = replacement
        assert len(state) == 150
        assert digest(''.join(state).encode()) == batch['expected_after_source_sha256']
        remaining = sum('__TEST01_' in line for line in state)
        assert remaining == batch['remaining_seed_or_bad_markers']
        assert (remaining > 0) == (seq < 12)
        assert batch['expected_full_module_result'] == ('FAIL_NO_SNAP' if seq < 12 else 'PASS_AND_EXACT_TARGET_AUDIT')
        assert all(batch[k] is None for k in ['observed_result', 'request_id', 'attempt_id'])
    assert ''.join(state).encode() == original
    assert protocol['status'] == 'PREPARED_NOT_RUN'
    result = protocol['result']
    assert result['status'] == 'NOT_RUN' and result['e2e_pass'] is False
    assert result['observed_attempts'] == [] and result['poll_independence'] == 'NOT_OBSERVED'
    assert all(value is None for key, value in result.items() if key.endswith('receipt') or key in {'final_certificate', 'database_admission'})
    print('TEST01_STATIC_RECONSTRUCTION=PASS; BATCHES=12; WRONG=6; CORRECT=6; LINES_PER_BATCH=25')
    print('FINAL_SOURCE=EXACT_UPSTREAM_BYTES; LEAN_EXECUTION=NONE; E2E_STATUS=NOT_RUN')


if __name__ == '__main__':
    main()

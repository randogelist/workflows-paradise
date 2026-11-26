"""Pure Test02 protocol helpers; no process, network or Lean execution."""
import base64
import hashlib
import json
import re
from pathlib import PurePosixPath

WIRE = 'testboke-real-lean-binary-v1'
# Evidence validators frozen at Test02 provider 410c42874f5190621c570fe61872ce01f97b6afa.
PROFILE = 'TEST03_PARALLEL_EXECUTION_V1'
COMPILERS = ('compiler_1', 'compiler_2')
MAX_BINARY_BYTES = 20 * 1024 * 1024
TARGET = 'SimpleGraph.mulCayley_compl_singleton_one'
MODULE_PATH = 'Mathlib/Combinatorics/SimpleGraph/Cayley'
ERROR_CODES = {'BINDING_MISMATCH', 'ARTIFACT_INVALID', 'BRANCH_COLLISION',
               'BASE_UNAVAILABLE', 'STORE_RETRY', 'REUSE_FAILED', 'PUBLISHER_RETRY',
               'PACKAGE_TOO_LARGE', 'CONFIG_INVALID', 'API_RESTARTED_DURING_ATTEMPT',
               'COMPILER_UNAVAILABLE', 'COMPILER_RESPONSE_INVALID', 'STAGING_FAILED'}


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':'), allow_nan=False).encode('utf-8')


def sha(raw):
    if isinstance(raw, str):
        raw = raw.encode('utf-8')
    return 'sha256:' + hashlib.sha256(raw).hexdigest()


def object_sha(value):
    return sha(canonical(value))


def is_digest(value):
    return isinstance(value, str) and re.fullmatch(r'sha256:[0-9a-f]{64}', value) is not None


def is_hex(value, length):
    return isinstance(value, str) and re.fullmatch('[0-9a-f]{' + str(length) + '}', value) is not None


def identifier(value):
    return isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}', value) is not None


def require(condition, code='BINDING_MISMATCH'):
    if not condition:
        raise ValueError(code)


def inventory(files):
    return [{'path': f['path'], 'size_bytes': f['size_bytes'], 'sha256': f['sha256']}
            for f in sorted(files, key=lambda x: x['path'])]


def validate_selected_files(files, expected_inventory):
    require(isinstance(files, list) and 0 < len(files) <= 32, 'ARTIFACT_INVALID')
    paths, total = set(), 0
    decoded = []
    for item in files:
        require(isinstance(item, dict) and set(item) == {'path', 'size_bytes', 'sha256', 'bytes_base64'}, 'ARTIFACT_INVALID')
        path = item['path']
        require(isinstance(path, str) and len(path) <= 240 and '\\' not in path and
                not PurePosixPath(path).is_absolute() and '..' not in PurePosixPath(path).parts and
                path.startswith(MODULE_PATH + '.') and path not in paths, 'ARTIFACT_INVALID')
        require(re.fullmatch(re.escape(MODULE_PATH) + r'\.[A-Za-z0-9_.-]+', path) is not None, 'ARTIFACT_INVALID')
        require(type(item['size_bytes']) is int and 0 < item['size_bytes'] <= MAX_BINARY_BYTES and
                is_digest(item['sha256']) and isinstance(item['bytes_base64'], str), 'ARTIFACT_INVALID')
        try:
            raw = base64.b64decode(item['bytes_base64'], validate=True)
        except (ValueError, TypeError):
            raise ValueError('ARTIFACT_INVALID') from None
        require(len(raw) == item['size_bytes'] and sha(raw) == item['sha256'], 'ARTIFACT_INVALID')
        total += len(raw)
        require(total <= MAX_BINARY_BYTES, 'PACKAGE_TOO_LARGE')
        paths.add(path)
        decoded.append((path, raw))
    require(MODULE_PATH + '.olean' in paths, 'ARTIFACT_INVALID')
    require(inventory(files) == expected_inventory, 'ARTIFACT_INVALID')
    return decoded


def validate_compiler_result(result, binding):
    require(isinstance(result, dict) and result.get('schema') == 'test02-compile-result-v1' and
            result.get('binding') == binding and result.get('simulation') is False and
            result.get('lean_executed') is True, 'COMPILER_RESPONSE_INVALID')
    pair = result.get('compiler_results')
    require(isinstance(pair, dict) and set(pair) == set(COMPILERS), 'COMPILER_RESPONSE_INVALID')
    for name in COMPILERS:
        item = pair[name]
        require(isinstance(item, dict) and item.get('binding') == binding and
                item.get('compiler_id') == name and identifier(item.get('job_id')) and
                item.get('lean_executed') is True and item.get('simulation') is False and
                item.get('outcome') in {'PASS', 'FAIL', 'UNKNOWN'} and
                type(item.get('exit_code')) is int and
                isinstance(item.get('tail'), list) and len(item['tail']) <= 15 and
                all(isinstance(line, str) and len(line) <= 2000 and '\n' not in line and '\r' not in line for line in item['tail']),
                'COMPILER_RESPONSE_INVALID')
        require(item.get('receipt_sha256') == object_sha({k: v for k, v in item.items() if k != 'receipt_sha256'}),
                'COMPILER_RESPONSE_INVALID')
        require(isinstance(item.get('output_inventory'), list) and
                item.get('output_inventory_sha256') == object_sha(item['output_inventory']), 'COMPILER_RESPONSE_INVALID')
        if item['outcome'] == 'PASS':
            audit = item.get('audit', {})
            require(isinstance(audit, dict) and item['exit_code'] == 0 and audit.get('status') == 'PASS' and
                    audit.get('target_name') == TARGET and
                    audit.get('target_type_sha256') == binding['target_type_sha256'] and
                    audit.get('target_is_theorem') is True and audit.get('consumer_exit_code') == 0 and
                    audit.get('origins_verified') is True and isinstance(audit.get('axioms'), list) and
                    all(x in {'propext', 'Classical.choice', 'Quot.sound'} for x in audit['axioms']) and
                    isinstance(item.get('output_inventory'), list) and
                    item['output_inventory'], 'COMPILER_RESPONSE_INVALID')
    require(pair['compiler_1']['job_id'] != pair['compiler_2']['job_id'], 'COMPILER_RESPONSE_INVALID')
    passed = all(pair[name]['outcome'] == 'PASS' for name in COMPILERS)
    require(result.get('outcome') == ('PASS' if passed else 'FAIL'), 'COMPILER_RESPONSE_INVALID')
    if passed:
        selected = inventory(pair['compiler_1']['output_inventory'])
        validate_selected_files(result.get('selected_files'), selected)
        require(result.get('selected_inventory_sha256') == object_sha(selected), 'COMPILER_RESPONSE_INVALID')
    else:
        require(not result.get('selected_files'), 'COMPILER_RESPONSE_INVALID')
    return passed


def validate_delivery_receipt(stage, receipt, payload, receipts):
    require(isinstance(receipt, dict), 'ARTIFACT_INVALID')
    require(all(receipt.get(key, False) is False for key in
                ['simulation', 'certified', 'eligible_for_supply', 'proof_verified', 'real_success_snap', 'certified_admission']), 'ARTIFACT_INVALID')
    require(receipt.get('success_lock_sha256') == payload['success_lock']['success_lock_sha256'], 'BINDING_MISMATCH')
    if stage == 'STORED':
        require(is_hex(receipt.get('artifact_id'), 64) and is_hex(receipt.get('object_sha256'), 64) and
                receipt.get('classification') == 'UNVERIFIED' and receipt.get('certified') is False and
                receipt.get('eligible_for_supply') is False and
                type(receipt.get('size_bytes')) is int and 0 < receipt['size_bytes'] <= MAX_BINARY_BYTES and
                receipt.get('source_sha256') == payload['source_sha256'] and
                receipt.get('selected_output_inventory_sha256') == payload['selected_output_inventory_sha256'] and
                receipt.get('readback_verified') is True, 'ARTIFACT_INVALID')
    elif stage == 'REUSE_PASS':
        stored = receipts.get('STORED')
        require(isinstance(stored, dict) and all(receipt.get(k) == stored[k] for k in ['artifact_id', 'object_sha256']),
                'BINDING_MISMATCH')
        require(all(receipt.get(k) == payload['common_binding'][k] for k in
                    ['environment_sha256', 'dependency_lock_sha256', 'target_type_sha256']) and
                receipt.get('imported_inventory_sha256') == payload['selected_output_inventory_sha256'] and
                receipt.get('lean_executed') is True and receipt.get('import_pass') is True, 'REUSE_FAILED')
        original = receipt.get('compiler_receipt')
        require(isinstance(original, dict) and original.get('receipt_sha256') ==
                object_sha({k: v for k, v in original.items() if k != 'receipt_sha256'}) and
                receipt.get('reuse_receipt_sha256') == object_sha({k: v for k, v in receipt.items() if k != 'reuse_receipt_sha256'}) and
                all(receipt.get(k) == value for k, value in original.items() if k != 'receipt_sha256'), 'REUSE_FAILED')
    elif stage == 'PUBLISHED':
        stored, reuse = receipts.get('STORED'), receipts.get('REUSE_PASS')
        require(isinstance(stored, dict) and isinstance(reuse, dict), 'BINDING_MISMATCH')
        require(all(receipt.get(k) == payload[k] for k in ['repository', 'branch', 'base_commit', 'source_sha256']) and
                all(receipt.get(k) == stored[k] for k in ['artifact_id', 'object_sha256']) and
                is_hex(receipt.get('commit_sha'), 40) and is_hex(receipt.get('tree_sha'), 40) and
                receipt.get('binary_readback_verified') is True and receipt.get('readback_verified') is True,
                'BINDING_MISMATCH')
    else:
        raise ValueError('BINDING_MISMATCH')
    return True

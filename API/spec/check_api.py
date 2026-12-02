#!/usr/bin/env python3
"""Offline wire-schema/fixture checks. Not a server, signer or Lean runner."""
import base64
import copy
import hashlib
import json
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

SPEC = Path(__file__).resolve().parent
WIRE = 'system-joint-api-v1'
COUNT = 0


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate JSON key: ' + key)
        result[key] = value
    return result


def read(path):
    return json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=unique_object)


def canonical(value):
    """Test implementation of the restricted JSON domain, preserving source text."""
    def validate(item):
        if item is None or isinstance(item, bool):
            return
        if isinstance(item, int) and abs(item) <= 9007199254740991:
            return
        if isinstance(item, str):
            item.encode('utf-8')  # rejects unpaired surrogates
            return
        if isinstance(item, list):
            for child in item:
                validate(child)
            return
        if isinstance(item, dict):
            for key, child in item.items():
                if not isinstance(key, str) or not key.isascii():
                    raise ValueError('canonical field names must be ASCII')
                validate(child)
            return
        raise ValueError('outside restricted JSON domain')
    validate(value)
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      separators=(',', ':'), allow_nan=False).encode('utf-8')


def digest(raw):
    return 'sha256:' + hashlib.sha256(raw).hexdigest()


def stamp(value, field):
    value[field] = digest(canonical({k: v for k, v in value.items() if k != field}))
    return value


DOCUMENT = read(SPEC / 'openapi.json')
SCHEMAS = DOCUMENT['components']['schemas']


def check(name, value, valid=True):
    global COUNT
    wrapper = {'$ref': '#/components/schemas/' + name, 'components': {'schemas': SCHEMAS}}
    errors = list(Draft202012Validator(wrapper, format_checker=FormatChecker()).iter_errors(value))
    assert bool(errors) != valid, (name, valid, [e.message[:300] for e in errors[:2]])
    COUNT += 1


def mutated(value, path, new):
    value = copy.deepcopy(value)
    cursor = value
    for key in path[:-1]:
        cursor = cursor[key]
    cursor[path[-1]] = new
    return value


def main():
    assert DOCUMENT['openapi'] == '3.1.0'
    assert DOCUMENT['jsonSchemaDialect'] == 'https://json-schema.org/draft/2020-12/schema'
    assert DOCUMENT['x-status'] == 'PROPOSED_NOT_IMPLEMENTED'
    policy = read(SPEC / 'workflow.json')['runner_policy']
    assert policy['scope'] == 'ALL_CONSUMERS_ALL_NEW_JOBS'
    assert DOCUMENT['x-execution-host'] == policy['target'] == 'WSL_LEANER_E_ONLY'
    assert (policy['distribution'], policy['volume']) == ('Leaner', 'E:')
    assert policy['legacy_netcup'] == 'RETIRED' and policy['fallback'] == []
    assert DOCUMENT['x-production-available'] is policy['production_api_available'] is False
    assert policy['lean_execution_enabled'] is False
    assert DOCUMENT['x-github-artifact-uploads'] is policy['github_artifact_uploads'] is False
    assert policy['cache']['storage'] == 'NATIVE_WSL_E' and policy['cache']['github_cache'] is False
    worker = SCHEMAS['RegistrationBinding']['properties']['netcup_worker_instance_id']
    assert worker['x-verified-worker-target'] == policy['target']
    store = SCHEMAS['PublicationPlan']['properties']['artifact_destination']
    assert store['x-authorized-storage'] == policy['cache']['storage']
    expected = {('/api/v1/reset_target', 'post', 'RESET_TARGET'),
                ('/api/v1/feed', 'post', 'FEED'),
                ('/api/v1/status/{request_id}', 'get', 'STATUS'),
                ('/api/v1/reset_local', 'post', 'RESET_LOCAL'),
                ('/api/v1/supply_identity', 'post', 'SUPPLY_IDENTITY')}
    assert {(p, m, v['operationId']) for p, methods in DOCUMENT['paths'].items()
            for m, v in methods.items()} == expected
    assert DOCUMENT['security'] == [{'workerBearer': []}]
    assert 'servers' not in DOCUMENT  # no invented deployment address
    for schema in SCHEMAS.values():
        Draft202012Validator.check_schema(schema)

    def references(value):
        if isinstance(value, dict):
            if '$ref' in value:
                prefix = '#/components/schemas/'
                assert value['$ref'].startswith(prefix)
                assert value['$ref'][len(prefix):] in SCHEMAS
            for child in value.values():
                references(child)
        elif isinstance(value, list):
            for child in value:
                references(child)
    references(DOCUMENT)

    # Microgoals are GPT reasoning state. Omission never blocks a native
    # request or signed receipt; legacy annotations carry no validation rules.
    legacy_fields = {
        'GenericFeedRequest': ['microgoal_plan', 'expected_microgoal_plan_revision'],
        'Test01FeedRequest': ['microgoal_plan', 'expected_microgoal_plan_revision'],
        'RegistrationReadyPayload': ['initial_microgoal_plan_revision'],
        'StatusPayload': ['resulting_microgoal_plan_revision'],
    }
    for schema_name, names in legacy_fields.items():
        schema = SCHEMAS[schema_name]
        for name in names:
            assert name not in schema['required']
            assert schema['properties'][name].get('deprecated') is True
            assert set(schema['properties'][name]) == {'deprecated', 'description'}
    assert SCHEMAS['ResetLocalRequest']['required'] == [
        'wire_version', 'request_id', 'request_sha256', 'fence']
    for schema_name in ['Microgoal', 'MicrogoalPlan']:
        assert SCHEMAS[schema_name].get('deprecated') is True
        assert set(SCHEMAS[schema_name]) == {'deprecated', 'description'}

    fixture_path = SPEC / 'testbase/test01-mixed-feed/fixture.json'
    fixture = read(fixture_path)
    protocol = read(SPEC / 'testbase/test01-mixed-feed/protocol.json')
    fixture_digest = digest(fixture_path.read_bytes())
    assert fixture_digest == 'sha256:' + protocol['fixture_sha256']
    # Deliberately synthetic, in-memory schema vectors. Never written as receipts.
    fake_hash = digest(b'OFFLINE_SCHEMA_VECTOR_NOT_EVIDENCE')
    fence = {'assignment_sha256': fake_hash, 'registration_id': fake_hash,
             'workspace_id': 'STATIC.workspace', 'lease_id': 'STATIC.lease',
             'lease_generation': 7, 'workspace_epoch': 3, 'source_revision': 41,
             'source_sha256': 'sha256:' + fixture['baseline_sha256'],
             'library_lock_sha256': fake_hash}
    env = {'wire_version': WIRE, 'request_id': 'STATIC.request', 'request_sha256': fake_hash}
    bootstrap = {'kind': 'BOOTSTRAP', 'provisioning_ticket_id': 'STATIC.ticket', 'slot_revision': 9}
    active = {'kind': 'ACTIVE', 'fence': fence}
    register = stamp(env | {'scope': bootstrap, 'target_assignment_sha256': fake_hash,
                           'target_construction_mode': 'ROOT'}, 'request_sha256')
    check('ResetTargetRequest', register)
    check('ResetTargetRequest', mutated(register, ['scope'], active))
    clear = env | {'scope': active, 'target_assignment_sha256': None, 'target_construction_mode': None}
    check('ResetTargetRequest', clear)
    check('ResetTargetRequest', mutated(clear, ['scope'], bootstrap), False)
    check('ResetTargetRequest', mutated(register, ['target_construction_mode'], None), False)
    check('ResetTargetRequest', mutated(register, ['target_assignment_sha256'], None), False)
    check('ResetTargetRequest', mutated(register, ['scope', 'fence'], fence), False)
    check('ResetTargetRequest', mutated(register, ['shell_command'], 'not allowed'), False)
    check('ResetTargetRequest', mutated(register, ['request_sha256'], '0' * 64), False)
    check('ResetLocalRequest', env | {'fence': fence})
    check('ResetLocalRequest', env, False)
    check('ResetLocalRequest', mutated(env | {'fence': fence}, ['request_id'], 'bad\n'), False)
    selector = {'kind': 'EXACT', 'canonical_id': 'STATIC.identity', 'version': '1.0.0', 'package_sha256': fake_hash}
    supply = env | {'fence': fence, 'selector': selector}
    check('SupplyIdentityRequest', supply)
    alias = {'kind': 'PINNED_ALIAS', 'alias_id': 'STATIC.alias', 'alias_lock_sha256': fake_hash,
             'expected_package_sha256': fake_hash}
    check('SupplyIdentityRequest', supply | {'selector': alias})
    check('SupplyIdentityRequest', mutated(supply, ['selector', 'alias_id'], 'ambiguous'), False)
    check('SupplyIdentityRequest', mutated(supply, ['selector', 'package_sha256'], None), False)

    source = fixture['baseline_utf8']
    requests = []
    for i, batch in enumerate(fixture['batches'], 1):
        before = digest(source.encode('utf-8'))
        assert before == 'sha256:' + batch['expected_before_source_sha256']
        assert fence['source_sha256'] == before
        patch = {'path': fixture['source_path'], 'start_line': batch['line_start_1based'],
                 'line_count': 25, 'replacement_utf8': batch['replacement_utf8'],
                 'replacement_sha256': 'sha256:' + batch['replacement_sha256'],
                 'expected_result_sha256': 'sha256:' + batch['expected_after_source_sha256']}
        assert digest(patch['replacement_utf8'].encode('utf-8')) == patch['replacement_sha256']
        request = env | {'request_id': 'STATIC.feed.' + str(i), 'fence': copy.deepcopy(fence),
                         'feed_profile': 'TEST01_MIXED_FEED_25_V1',
                         'patch': patch, 'test_context': {'case_id': 'CASE016', 'submission_index': i,
                                                        'fixture_sha256': fixture_digest}}
        stamp(request, 'request_sha256')
        check('FeedRequest', request)
        check('Test01FeedRequest', request)
        # Reconstruct the whole file; no Lean compiler or success simulation.
        lines = source.splitlines(keepends=True)
        start = patch['start_line'] - 1
        lines[start:start + 25] = patch['replacement_utf8'].splitlines(keepends=True)
        source = ''.join(lines)
        assert digest(source.encode('utf-8')) == patch['expected_result_sha256']
        fence['source_sha256'] = patch['expected_result_sha256']
        fence['source_revision'] += 1
        requests.append(request)
    assert digest(source.encode('utf-8')) == 'sha256:' + fixture['final_source_sha256']
    for count in [24, 26]:
        check('FeedRequest', mutated(requests[0], ['patch', 'replacement_utf8'], 'x\n' * count), False)
    for payload in ['x\r\n' * 25, 'x\n' * 24 + 'x', 'x\n' * 25 + '\n']:
        check('FeedRequest', mutated(requests[0], ['patch', 'replacement_utf8'], payload), False)
    for path, value in [(['patch', 'start_line'], 2), (['patch', 'line_count'], 24),
                        (['patch', 'path'], '../Cayley.lean'), (['test_context', 'submission_index'], 13),
                        (['test_context', 'case_id'], 'CASE001'), (['fence'], None),
                        (['patch', 'replacement_sha256'], 'sha256:' + 'G' * 64)]:
        check('FeedRequest', mutated(requests[0], path, value), False)
    # Legacy metadata is opaque: neither a plan shape, three-goal count,
    # VERIFIED evidence, a plan digest nor a revision CAS is an API condition.
    for metadata in [None, {}, [], 'ignored', False, -7,
                     {'revision': -7, 'plan_sha256': 'not-evidence',
                      'goals': [{'id': 'untracked', 'state': 'VERIFIED', 'evidence': None}]}]:
        annotated = stamp(copy.deepcopy(requests[0]) | {
            'microgoal_plan': metadata, 'expected_microgoal_plan_revision': metadata}, 'request_sha256')
        check('FeedRequest', annotated)
        check('Test01FeedRequest', annotated)
        assert annotated['fence'] == requests[0]['fence']
        assert annotated['patch'] == requests[0]['patch']
        assert annotated['request_sha256'] != requests[0]['request_sha256']
    generic = copy.deepcopy(requests[0])
    generic.pop('test_context')
    generic['feed_profile'] = 'REPLACE_LINES_V1'
    generic['patch'].update(start_line=4, line_count=1, replacement_utf8='bad Lean is valid transport\n')
    check('FeedRequest', generic)
    check('FeedRequest', generic | {'microgoal_plan': 'ignored', 'expected_microgoal_plan_revision': None})

    def evidence(kind):
        return {'kind': kind, 'evidence_id': 'STATIC.' + kind, 'sha256': fake_hash}
    signature = {'algorithm': 'Ed25519', 'key_id': 'STATIC.NOT_TRUSTED',
                 'value': base64.b64encode(bytes(64)).decode()}
    def signed(payload):
        # Signature field shape only: this is intentionally NOT a valid signature.
        return {'payload': payload, 'payload_sha256': digest(canonical(payload)), 'signature': signature}
    receipt = {'wire_version': WIRE, 'receipt_id': 'STATIC.receipt', 'issued_at': '2026-11-26T00:00:00Z',
               'ordering_domain': 'STATIC.journal', 'event_sequence': 50,
               'request_id': 'STATIC.request', 'request_sha256': fake_hash, 'fence': fence}
    target = {'canonical_id': 'STATIC.target', 'declaration': protocol['target']['qualified_declaration'],
              'type_sha256': fake_hash, 'interface_versions': [], 'allowed_axioms': [], 'external_obligations': []}
    publication = {'branch': 'STATIC/test_unconditional', 'source_ref_precondition': {'kind': 'ABSENT'},
                   'flag_path': '.spinal/UNCONDITIONAL.json', 'artifact_destination': 'STATIC.store',
                   'visibility': 'PUBLIC', 'authorization_sha256': fake_hash}
    provider = {'repository': 'randogelist/workflows-paradise', 'commit': '0' * 40}
    binding = {'assignment_digest': fake_hash, 'prompt_session_id': 'STATIC.prompt',
               'prompt_artifact_sha256': fake_hash, 'netcup_worker_instance_id': 'STATIC.worker',
               'workspace_id': fence['workspace_id'], 'lease_id': fence['lease_id'],
               'lease_generation': fence['lease_generation'], 'snap_policy_sha256': fake_hash,
               'server_nonce_256bit': '0' * 64}
    ready = signed(receipt | {'kind': 'REGISTRATION_READY', 'signal': 'LEANER_REGISTERED',
                             'snap_status': 'ARMED', 'proof_closed': False, 'binding': binding,
                             'target': target, 'construction': 'ROOT', 'tier': 'STRICT',
                             'test_profile': 'PRODUCTION', 'provider_pin': provider, 'publication': publication})
    check('RegistrationReadyReceipt', ready)
    check('RegistrationReadyReceipt', signed(ready['payload'] | {'initial_microgoal_plan_revision': 'ignored'}))
    check('RegistrationReadyReceipt', mutated(ready, ['payload', 'proof_closed'], True), False)
    check('RegistrationReadyReceipt', mutated(ready, ['payload', 'target', 'type_sha256'], None), False)
    check('RegistrationReadyReceipt', {k: v for k, v in ready.items() if k != 'signature'}, False)
    check('RegistrationReadyReceipt', mutated(ready, ['signature', 'algorithm'], 'none'), False)
    trigger = signed(receipt | {'kind': 'SNAP_TRIGGERED', 'event': 'SUCCESS_SNAP_TRIGGERED',
                               'transaction_id': 'STATIC.transaction', 'attempt_id': 'STATIC.attempt',
                               'work_audit': evidence('WORK_AUDIT')})
    check('TriggerReceipt', trigger)
    check('TriggerReceipt', mutated(trigger, ['payload', 'event'], 'SUCCESS_SNAP'), False)
    terminal = signed(receipt | {'kind': 'TERMINAL', 'event': 'SUCCESS_SNAP',
                                'transaction_id': 'STATIC.transaction', 'attempt_id': 'STATIC.attempt',
                                'work_source_sha256': fence['source_sha256'],
                                'final_source_sha256': fence['source_sha256'], 'source_lineage': None,
                                'final_certificate': evidence('FINAL_CERTIFICATE'),
                                'database_admission': evidence('DATABASE_ADMISSION'),
                                'publication_readback': evidence('PUBLICATION_READBACK'),
                                'publication_branch': publication['branch'], 'source_commit': '1' * 40,
                                'flag_commit': '2' * 40, 'package_sha256': fake_hash,
                                'scope_label': 'ROOT-CLOSED', 'catalog_class': 'UNCONDITIONAL',
                                'external_obligations': []})
    check('TerminalReceipt', terminal)
    for field in ['final_certificate', 'database_admission', 'publication_readback']:
        bad = copy.deepcopy(terminal)
        bad['payload'].pop(field)
        check('TerminalReceipt', bad, False)
    check('TerminalReceipt', mutated(terminal, ['payload', 'external_obligations'], [fake_hash]), False)
    soft = copy.deepcopy(terminal)
    soft['payload'].update(event='SOFT_SNAP', catalog_class='CONDITIONAL_ONLY',
                           scope_label=None, external_obligations=[fake_hash])
    check('TerminalReceipt', soft)
    check('TerminalReceipt', mutated(soft, ['payload', 'scope_label'], 'ROOT-CLOSED'), False)
    dummy = copy.deepcopy(soft)
    dummy['payload'].update(event='DUMMY_SOFT_SNAP', catalog_class='DUMMY_ISOLATED')
    check('TerminalReceipt', dummy)
    compiler = {'state': 'EXITED', 'exit_code': 1, 'tail': [{'sequence': 1, 'stream': 'STDERR',
                                                        'text': 'STATIC schema test line'}], 'tail_truncated': False}
    attempt = {'attempt_id': 'STATIC.attempt', 'request_id': 'STATIC.request', 'fence': fence,
               'state': 'FINISHED', 'outcome': 'FAIL', 'compiler_1': compiler,
               'compiler_2': {'state': 'NOT_STARTED', 'exit_code': None, 'tail': [], 'tail_truncated': False},
               'work_audit': None}
    status_payload = {'wire_version': WIRE, 'request_id': 'STATIC.request', 'request_sha256': fake_hash,
                      'operation': 'FEED', 'original_scope': active, 'resulting_fence': fence,
                      'request_state': 'FINISHED',
                      'accepted_sequence': 10, 'ordering_domain': 'STATIC.journal', 'observation_sequence': 52,
                      'status_arrival_sequence': 51, 'observed_at': '2026-11-26T00:00:00Z', 'phase': 'ACTIVE',
                      'blocker': None, 'autonomy': None, 'attempt': attempt, 'registration': ready, 'trigger': None,
                      'terminal': None, 'supply': None, 'release_state': 'NOT_REQUESTED', 'release': None}
    status = signed(status_payload)
    check('Status', status)
    check('Status', signed(status_payload | {'resulting_microgoal_plan_revision': {'ignored': True}}))
    check('Status', mutated(status, ['payload', 'status_arrival_sequence'], None))
    check('Status', mutated(status, ['payload', 'attempt', 'compiler_1', 'tail'], compiler['tail'] * 16), False)
    # Unexpected early PASS/SNAP remains representable; test expectations cannot falsify observations.
    early = copy.deepcopy(status_payload)
    early.update(phase='COMPLETE', trigger=trigger, terminal=terminal)
    early['attempt'].update(outcome='PASS', work_audit=evidence('WORK_AUDIT'))
    early['attempt']['compiler_1']['exit_code'] = 0
    check('Status', signed(early))
    check('Status', mutated(status, ['payload', 'phase'], 'COMPLETE'), False)
    check('Status', mutated(status, ['payload', 'release_state'], 'RELEASED'), False)
    autonomy = {'final_request_id': 'STATIC.request', 'final_feed_accepted_sequence': 10,
                'first_status_arrival_after_final_feed_sequence': 51, 'terminal_sequence': 50,
                'verdict': 'ESTABLISHED'}
    check('Status', signed(early | {'autonomy': autonomy}))
    check('Status', mutated(status, ['payload', 'attempt', 'compiler_1', 'tail', 0, 'text'], 'two\nlines'), False)

    assignment = {'principal_id': 'STATIC.principal', 'prompt_session_id': 'STATIC.prompt',
                  'prompt_artifact_sha256': fake_hash, 'provider_pin': provider,
                  'derivation_readiness_sha256': fake_hash, 'construction': 'ROOT', 'tier': 'STRICT',
                  'test_profile': 'PRODUCTION', 'target': target,
                  'source': {'repository_id': 'STATIC.repo', 'repository': 'STATIC/example',
                             'working_branch': 'STATIC/test', 'base_head': '0' * 40, 'base_tree': '0' * 40,
                             'allowed_paths': [fixture['source_path']], 'baseline_inventory_sha256': fake_hash},
                  'environment': {'lean_toolchain': protocol['setup']['toolchain'],
                                  'foundation_profile': 'SEPARATE_PINNED_MATHLIB_TEST_PROFILE',
                                  **{k: fake_hash for k in ['compiler_sha256', 'image_sha256', 'foundation_lock_sha256',
                                                           'baseline_library_lock_sha256', 'authorized_supply_policy_sha256']}},
                  'publication': publication, 'snap_policy_sha256': fake_hash,
                  'scenario': {'id': protocol['test_id'], 'fixture_sha256': fixture_digest,
                               'source_path': fixture['source_path'],
                               'baseline_source_sha256': 'sha256:' + fixture['baseline_sha256'],
                               'final_source_sha256': 'sha256:' + fixture['final_source_sha256'],
                               'no_poll_interval_seconds': 30, 'observation_deadline_seconds': 300}}
    check('Assignment', assignment)
    for path, value in [(['target', 'type_sha256'], None), (['test_profile'], 'DUMMY'),
                        (['target', 'external_obligations'], [fake_hash]), (['tier'], 'SOFT'),
                        (['environment', 'foundation_profile'], 'OWN_CERTIFIED_LIBRARY'),
                        (['scenario', 'no_poll_interval_seconds'], None),
                        (['source', 'allowed_paths'], [fixture['source_path'], 'Extra.lean'])]:
        check('Assignment', mutated(assignment, path, value), False)

    assert canonical({'z': 1, 'a': 'e\u0301'}) == canonical({'a': 'e\u0301', 'z': 1})
    assert digest(canonical({'source': 'e\u0301'})) != digest(canonical({'source': '\u00e9'}))
    for invalid in [1.0, float('nan'), 9007199254740992, '\ud800', {'\u00e9': 1}]:
        try:
            canonical(invalid)
        except (ValueError, UnicodeError):
            pass
        else:
            raise AssertionError('invalid canonical JSON accepted')
    try:
        json.loads('{"x":1,"x":2}', object_pairs_hook=unique_object)
    except ValueError:
        pass
    else:
        raise AssertionError('duplicate keys accepted')
    blueprint = SPEC / 'examples/test01-blueprint.json'
    assert blueprint.is_file()
    blueprint = read(blueprint)
    assert blueprint['template_only'] is True and blueprint['actual']['e2e_pass'] is False
    assert blueprint['execution']['host'] == policy['target']
    assert blueprint['execution']['github_artifact_uploads'] is False
    assert blueprint['contracts']['fixture_sha256'] == fixture_digest
    assert len(blueprint['batch_mapping']['sequence']) == 12
    assert blueprint['gpt_reasoning']['submission_required'] is False
    assert [g['id'] for g in blueprint['gpt_reasoning']['microgoals']] == ['M1', 'M2', 'M3']
    assert not any('microgoal' in field for field in blueprint['templates']['feed']['body'])
    assert not any('microgoal' in field for field in blueprint['templates']['reset_local']['body'])

    def instantiate(template, values):
        if isinstance(template, dict):
            if '$slot' in template:
                cursor = values
                for segment in template['$slot'].split('.'):
                    cursor = cursor[segment]
                return copy.deepcopy(cursor)
            return {k: instantiate(v, values) for k, v in template.items()}
        if isinstance(template, list):
            return [instantiate(v, values) for v in template]
        return template

    for batch, request, mapping in zip(fixture['batches'], requests, blueprint['batch_mapping']['sequence']):
        values = {'logical_request_id': request['request_id'], 'computed_request_sha256': fake_hash,
                  'assignment_sha256': fake_hash,
                  'active_fence': request['fence'], 'fixture_batch': batch,
                  'prefixed_fixture_batch': {k: 'sha256:' + batch[k] for k in
                                            ['replacement_sha256', 'expected_after_source_sha256']}}
        rendered = instantiate(blueprint['templates']['feed']['body'], values)
        stamp(rendered, 'request_sha256')
        check('FeedRequest', rendered)
        assert rendered['patch'] == request['patch']
        assert rendered['fence'] == request['fence']
        assert mapping['submission_index'] == batch['sequence']
        assert mapping['expected_before_source_sha256'] == request['fence']['source_sha256']
        assert mapping['expected_result_sha256'] == request['patch']['expected_result_sha256']
    slots = {'logical_request_id': 'STATIC.request', 'computed_request_sha256': fake_hash,
             'assignment_sha256': fake_hash, 'provisioning_ticket_id': 'STATIC.ticket',
             'slot_revision': 9, 'active_fence': fence, 'authorized_supply': selector}
    for name in ['register', 'reset_local', 'supply_identity']:
        template = blueprint['templates'][name]
        check(template['request_schema'].rsplit('/', 1)[1],
              stamp(instantiate(template['body'], slots), 'request_sha256'))
        check(template['request_schema'].rsplit('/', 1)[1], template['body'], False)
    print(f'API_WIRE_STATIC_VALIDATION=PASS; SCHEMAS={len(SCHEMAS)}; CONFORMANCE_VECTORS={COUNT}')
    print('FIXTURE_REQUESTS=12; SOURCE_HASH_CHAIN=PASS; PUBLIC_OPERATIONS=5')
    print('SCOPE=JSON_SCHEMA_AND_TEXT_ONLY; SIGNATURE_VERIFICATION=NOT_TESTED; LIVE_API=NOT_RUN; LEAN=NONE')


if __name__ == '__main__':
    main()

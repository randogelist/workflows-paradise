"""Package one previously verified native Netcup result for release, without logging its bytes."""
import base64
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import tarfile

SOURCE = '9469c29d5a7459bd4a3c47b8d412aa1c184726eb'
REQUEST = 'ROOT-ADMIN-DEPLOY-20261128-73'
BODY = 'a5be8d48f0cf3cb241297fcf8ffc9df8042f9523adc90a8e9ba12eed515cf0ae'
BINARY = '69c0e2c1f81e0b9bebdf1741d5b0b819fa2b16a4a2e4cb54c7034a0d23b261db'
REPORT = '3e322b3a44b117660914fb50cd5a8de5a058a944d83d15a85225bf1e3437d362'
CHECKSUMS = '0c3affb85936ba72fe0895b91b9baa7070b9fd0db9035c98bdc10c1c56a5bb5c'
FILES = tuple(sorted(('BitcoinPrimeRootPilot.c', 'BitcoinPrimeRootPilot', 'compiler.txt',
                      'build.log', 'self-check.txt', 'parity-native.json', 'parity-reference.json',
                      'report.json', 'receipt.txt', 'SHA256SUMS', 'ci-receipt.json')))


def check(ok):
    if not ok:
        raise ValueError('PILOT_RELEASE_BINDING')


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def exact_saved_request(request):
    return (request['operation'] == 'RUN_BITCOIN_PRIME_ROOT_PILOT' and
            request['source_revision'] == SOURCE and request['request_id'] == REQUEST and
            request['enabled'] is True and request.get('observe_only') is True)


def write_outputs(request, receipt, stream):
    check(exact_saved_request(request))
    check((receipt['source_revision'], receipt['request_id'], receipt['request_sha256'],
           receipt['report_sha256'], receipt['binary_sha256'], receipt['checksums_sha256']) ==
          (SOURCE, REQUEST, BODY, REPORT, BINARY, CHECKSUMS))
    run_id, attempt = os.environ['GITHUB_RUN_ID'], os.environ['GITHUB_RUN_ATTEMPT']
    check(run_id.isdecimal() and attempt.isdecimal())
    folder = Path(os.environ['RUNNER_TEMP']) / ('prime-root-pilot-' + run_id + '-' + attempt)
    check(folder.is_dir() and not folder.is_symlink() and sorted(p.name for p in folder.iterdir()) == list(FILES))
    entries = {}
    for name in FILES:
        path = folder / name
        check(stat.S_ISREG(path.lstat().st_mode) and path.stat().st_size <= 145000)
        entries[name] = path.read_bytes()
    check(sum(map(len, entries.values())) <= 160000 and json.loads(entries['ci-receipt.json']) == receipt)
    check((digest(entries['BitcoinPrimeRootPilot']), digest(entries['report.json']), digest(entries['SHA256SUMS'])) ==
          (BINARY, REPORT, CHECKSUMS))
    buffer = io.BytesIO()
    with gzip.GzipFile(filename='', mode='wb', fileobj=buffer, mtime=0, compresslevel=9) as compressed:
        with tarfile.open(fileobj=compressed, mode='w|', format=tarfile.USTAR_FORMAT) as archive:
            for name, raw in entries.items():
                member = tarfile.TarInfo(name)
                member.mode = 0o755 if name == 'BitcoinPrimeRootPilot' else 0o644
                member.size = len(raw)
                archive.addfile(member, io.BytesIO(raw))
    packed = buffer.getvalue()
    # Stay below the workflow-call secret limit as well as the job-output budget.
    check(0 < len(packed) <= 36000)
    print('release_archive_size=' + str(len(packed)), file=stream)
    print('release_archive_sha256=' + digest(packed), file=stream)
    print('release_archive_b64=' + base64.b64encode(packed).decode('ascii'), file=stream)
    print('release_verified=true', file=stream)

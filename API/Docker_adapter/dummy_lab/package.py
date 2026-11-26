#!/usr/bin/env python3
"""Prepare a deterministic, secret-free three-container source package. Static only."""
import argparse
import hashlib
import io
import json
import re
import shlex
import subprocess
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
FILES = ['api.py', 'compiler.py', 'Dockerfile.api', 'Dockerfile.compiler', 'Dockerfile.store', 'binary_store.py', 'compose.yaml',
         '.dockerignore', 'test_e2e.py', 'test_store.py', 'test_success_lock.py', 'test_publication.py', 'archive_runtime.py', 'check_transport.py',
         'README.md', 'contract.json', 'BINARY-STORE.md', 'store-contract.json']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--revision', required=True)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    if not re.fullmatch(r'[0-9a-f]{40}', args.revision):
        parser.error('exact Git revision required')
    repository = HERE.parents[2]
    head = subprocess.check_output(['git', '-C', str(repository), 'rev-parse', 'HEAD'], text=True).strip()
    if head != args.revision:
        raise SystemExit('Package revision must equal the exact checked-out commit')
    def committed(path):
        return subprocess.check_output(['git', '-C', str(repository), 'show', args.revision + ':' + path])
    data = {name: committed('API/Docker_adapter/dummy_lab/' + name) for name in FILES}
    data['fixture.json'] = committed('API/spec/testbase/test01-mixed-feed/fixture.json')
    ignore_lines = data['.dockerignore'].decode().splitlines()
    if not ignore_lines or ignore_lines[0] != '*' or any(not re.fullmatch(r'![A-Za-z0-9_.-]+', line) for line in ignore_lines[1:]):
        raise SystemExit('Expected an explicit Docker build-context allowlist')
    included = {line[1:] for line in ignore_lines[1:]}
    for dockerfile in ['Dockerfile.api', 'Dockerfile.compiler', 'Dockerfile.store']:
        for line in data[dockerfile].decode().splitlines():
            if line.startswith('COPY '):
                paths = [part for part in shlex.split(line)[1:] if not part.startswith('--')]
                if any(path not in data or path not in included for path in paths[:-1]):
                    raise SystemExit(dockerfile + ': COPY source missing or excluded from build context')
    manifest = {'schema': 'system-dummy-lab-package-v1', 'source_revision': args.revision,
                'wire_version': 'system-joint-dummy-api-v1', 'simulation': True, 'lean_included': False,
                'files': {name: hashlib.sha256(raw).hexdigest() for name, raw in sorted(data.items())}}
    data['PACKAGE.json'] = (json.dumps(manifest, indent=2) + '\n').encode()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    bundle = output / args.revision
    if bundle.is_symlink():
        raise SystemExit('Refusing a symlink package directory')
    bundle.mkdir(exist_ok=True)
    for name, raw in data.items():
        target = bundle / name
        if target.is_symlink() or (target.exists() and target.read_bytes() != raw):
            raise SystemExit('Refusing to replace a different existing package member')
        target.write_bytes(raw)
        # Source bundles contain no credentials. Match the archive's modes even
        # when the root administration service uses a restrictive umask.
        target.chmod(0o644)
    archive = output / ('system-dummy-lab-' + args.revision + '.tar')
    memory = io.BytesIO()
    with tarfile.open(fileobj=memory, mode='w', format=tarfile.USTAR_FORMAT) as tar:
        for name, raw in sorted(data.items()):
            info = tarfile.TarInfo(name)
            info.size = len(raw)
            info.mode = 0o644
            info.mtime = 0
            tar.addfile(info, io.BytesIO(raw))
    archive.write_bytes(memory.getvalue())
    archive.with_suffix('.tar.sha256').write_text(hashlib.sha256(memory.getvalue()).hexdigest() + '  ' + archive.name + '\n')
    print(json.dumps({'package': str(archive), 'bundle': str(bundle),
                      'sha256': hashlib.sha256(memory.getvalue()).hexdigest(), 'simulation': True}))


if __name__ == '__main__':
    main()

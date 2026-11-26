#!/usr/bin/env python3
"""Prepare a pinned dependency copy on Netcup. This helper never invokes Lean or Lake."""
import argparse
import hashlib
import json
import os
import shutil
import socket
import subprocess
import uuid
from pathlib import Path

HOST = 'v2202607376101477840'
MATHLIB = 'db584cd6d46c92f209a44c0f1c829460d327499d'
TOOLCHAIN = 'leanprover/lean4:v4.33.0'
MODULE = 'Mathlib/Combinatorics/SimpleGraph/Cayley'
REFERENCE = 'sha256:ec21f972d2a9d4c43c339d6793228b04b500b3bc21a3852a9416f6b29eb3486d'
AXIOMS = ['propext', 'Classical.choice', 'Quot.sound']


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()


def digest(raw):
    return 'sha256:' + hashlib.sha256(raw).hexdigest()


def hash_file(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        while raw := stream.read(1024 * 1024):
            h.update(raw)
    return 'sha256:' + h.hexdigest()


def require(value, code):
    if not value:
        raise ValueError(code)


def atomic_json(path, value):
    path = Path(path)
    temporary = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    with temporary.open('xb') as stream:
        stream.write(canonical(value) + b'\n')
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)
    path.chmod(0o444)


def files(root):
    return sorted(path for path in root.rglob('*') if path.is_file() or path.is_symlink())


def inventory(root):
    result = []
    for path in files(root):
        relative = path.relative_to(root).as_posix()
        require(path.is_file() and not path.is_symlink(), 'SYMLINK_IN_PREPARED_DEPENDENCIES')
        result.append({'path': relative, 'size_bytes': path.stat().st_size, 'sha256': hash_file(path)})
    return result


def copy_cache(source, destination):
    destination.mkdir(parents=True, exist_ok=True)
    destination.chmod(0o755)
    for path in files(source):
        relative = path.relative_to(source)
        name = relative.as_posix()
        if name.startswith(MODULE + '.'):
            continue
        require(path.resolve().is_relative_to(source.resolve()) and path.is_file(), 'UNSAFE_CACHE_SYMLINK')
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        for ancestor in [target.parent, *target.parent.parents]:
            if ancestor == destination or destination in ancestor.parents:
                ancestor.chmod(0o755)
        if target.exists():
            require(target.stat().st_size == path.stat().st_size and hash_file(target) == hash_file(path),
                    'DEPENDENCY_NAMESPACE_COLLISION')
        else:
            # Copy rather than hard-link: changes in an original cache cannot change this release.
            shutil.copyfile(path, target)
            target.chmod(0o444)


def main():
    require(socket.gethostname().split('.')[0] == HOST and os.geteuid() == 0, 'NETCUP_ROOT_REQUIRED')
    parser = argparse.ArgumentParser()
    parser.add_argument('--toolchain', required=True)
    parser.add_argument('--mathlib', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--image-digest', required=True)
    args = parser.parse_args()
    toolchain, mathlib, output = map(lambda p: Path(p).resolve(),
                                    [args.toolchain, args.mathlib, args.output])
    require(toolchain.is_dir() and mathlib.is_dir(), 'FOUNDATION_PATH_MISSING')
    require((mathlib / 'lean-toolchain').read_text().strip() == TOOLCHAIN, 'FOUNDATION_TOOLCHAIN_MISMATCH')
    commit = subprocess.check_output(['git', '-c', 'safe.directory=' + str(mathlib), '-C', str(mathlib),
                                      'rev-parse', 'HEAD'], text=True).strip()
    require(commit == MATHLIB, 'FOUNDATION_COMMIT_MISMATCH')
    require(args.image_digest.startswith('sha256:') and len(args.image_digest) == 71, 'IMAGE_PIN_INVALID')
    source = (mathlib / (MODULE + '.lean')).read_bytes()
    require(digest(source) == REFERENCE, 'FOUNDATION_TARGET_SOURCE_MISMATCH')
    audit = Path(__file__).with_name('Audit.lean').read_bytes()
    output.mkdir(parents=True, exist_ok=True)
    output.chmod(0o755)
    require(not (output / 'environment.json').exists(), 'ENVIRONMENT_ALREADY_EXISTS')
    libraries = [mathlib / '.lake/build/lib/lean']
    packages = []
    for package in sorted((mathlib / '.lake/packages').iterdir()):
        library = package / '.lake/build/lib/lean'
        if library.is_dir():
            libraries.append(library)
            revision = subprocess.check_output(['git', '-c', 'safe.directory=' + str(package), '-C',
                str(package), 'rev-parse', 'HEAD'], text=True).strip()
            packages.append({'name': package.name, 'commit': revision})
    for library in libraries:
        require(library.is_dir(), 'DEPENDENCY_CACHE_MISSING')
        copy_cache(library, output / 'deps')
    # Native tactic plugins, if any, are copied independently and remain read-only.
    native = output / 'native'
    native.mkdir(exist_ok=True)
    native.chmod(0o755)
    native_records = []
    for library in libraries:
        for path in sorted(library.parent.glob('*.so')):
            target = native / path.name
            if target.exists():
                require(hash_file(target) == hash_file(path), 'NATIVE_LIBRARY_COLLISION')
            else:
                shutil.copyfile(path, target)
                target.chmod(0o444)
            native_records.append({'path': path.name, 'size_bytes': target.stat().st_size,
                                   'sha256': hash_file(target)})
    dep_members = inventory(output / 'deps')
    require(dep_members and not any(item['path'].startswith(MODULE + '.') for item in dep_members),
            'TARGET_CACHE_NOT_EXCLUDED')
    # Toolchain links resolve within the immutable extracted installation; record resolved bytes.
    tool_members = []
    tool_links = []
    for path in files(toolchain):
        if path.is_symlink():
            require(path.resolve().is_relative_to(toolchain), 'EXTERNAL_TOOLCHAIN_SYMLINK')
            tool_links.append({'path': path.relative_to(toolchain).as_posix(), 'target': os.readlink(path)})
        else:
            tool_members.append({'path': path.relative_to(toolchain).as_posix(),
                                 'size_bytes': path.stat().st_size, 'sha256': hash_file(path)})
    dependency_lock = {'schema': 'test02-dependency-lock-v1', 'mathlib_commit': MATHLIB,
                      'toolchain': TOOLCHAIN, 'packages': packages,
                      'excluded_owned_modules': [MODULE.replace('/', '.')],
                      'members': dep_members,
                      'native_members': sorted({item['path']: item for item in native_records}.values(),
                                                key=lambda item: item['path'])}
    toolchain_lock = {'schema': 'test02-toolchain-lock-v1', 'toolchain': TOOLCHAIN,
                      'members': tool_members, 'symlinks': tool_links}
    atomic_json(output / 'dependency-lock.json', dependency_lock)
    atomic_json(output / 'toolchain-lock.json', toolchain_lock)
    (output / 'Target.reference.lean').write_bytes(source)
    (output / 'LICENSE.mathlib').write_bytes((mathlib / 'LICENSE').read_bytes())
    (output / 'Target.reference.lean').chmod(0o444)
    (output / 'LICENSE.mathlib').chmod(0o444)
    config = {'schema': 'test02-environment-v1', 'ready': False,
              'toolchain': TOOLCHAIN, 'mathlib_commit': MATHLIB,
              'compiler_sha256': hash_file(toolchain / 'bin/lean'),
              'image_digest': args.image_digest, 'allowed_axioms': AXIOMS,
              'worker_instance_id': 'test02-real-compiler-v1',
              'reference_source_sha256': REFERENCE,
              'audit_source_sha256': digest(audit),
              'target_type_sha256': None,
              'dependency_lock_sha256': digest(canonical(dependency_lock)),
              'toolchain_lock_sha256': digest(canonical(toolchain_lock))}
    atomic_json(output / 'environment.json', config)
    print('TEST02_DEPENDENCIES_PREPARED=' + json.dumps({'status': 'PASS',
          'mathlib_commit': MATHLIB, 'dependency_members': len(dep_members),
          'toolchain_members': len(tool_members), 'dependency_lock_sha256': config['dependency_lock_sha256'],
          'image_digest': args.image_digest, 'lean_executed': False,
          'target_cache_excluded': True}, sort_keys=True), flush=True)


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        code = str(error)
        if not code.isupper() or len(code) > 80:
            code = type(error).__name__
        raise SystemExit('TEST02_PREPARATION_BLOCKED:' + code) from None

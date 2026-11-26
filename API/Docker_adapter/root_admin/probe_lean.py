#!/usr/bin/env python3
"""Read-only, bounded Netcup inventory for the real Lean binary testcase."""
import datetime
import json
import os
import re
import shutil
import socket
import subprocess
import sys
from pathlib import Path

HOST = 'v2202607376101477840'
ROOTS = ['/opt', '/srv', '/home/spinal-runner', '/root']
SKIP = {'.git', '.ssh', '.gnupg', '.config', '.cache', 'secrets', 'node_modules',
        'objects', 'blobs', 'overlay2', 'proc', 'sys', 'dev'}
HEX40 = re.compile(r'[0-9a-f]{40}\Z')


def command(argv, timeout=10):
    try:
        result = subprocess.run(argv, capture_output=True, text=True, timeout=timeout,
                                stdin=subprocess.DEVNULL, check=False)
        return result.stdout[:131072] if result.returncode == 0 else ''
    except (OSError, subprocess.SubprocessError):
        return ''


def safe_path(value):
    text = str(value)
    return len(text) <= 512 and re.fullmatch(r'/[A-Za-z0-9._/+@=:-]+', text) is not None


def git_head(path):
    head = command(['git', '-c', 'safe.directory=' + str(path), '-C', str(path),
                    'rev-parse', 'HEAD']).strip()
    return head if HEX40.fullmatch(head) else None


def project(path):
    path = Path(path)
    if not safe_path(path):
        return None
    value = {'path': str(path), 'git_commit': git_head(path), 'mathlib_tree': (path/'Mathlib').is_dir()}
    try:
        toolchain = (path/'lean-toolchain').read_text()[:256].strip()
        if re.fullmatch(r'[A-Za-z0-9._:/+-]{1,256}', toolchain):
            value['lean_toolchain'] = toolchain
    except OSError:
        pass
    cache = path/'.lake/build/lib/lean'
    value['cache_path'] = str(cache)
    value['cache_present'] = cache.is_dir()
    if cache.is_dir():
        count = 0
        for _, dirs, names in os.walk(cache, followlinks=False):
            dirs[:] = [name for name in dirs if name not in SKIP]
            count += sum(name.endswith('.olean') for name in names)
            if count >= 50000:
                break
        value['olean_count'] = count
    return value


def main():
    if socket.gethostname().split('.')[0] != HOST or os.getuid() != 0:
        raise SystemExit('AUTHORIZED_NETCUP_ROOT_REQUIRED')
    revision = sys.argv[1] if len(sys.argv) == 2 else ''
    if not HEX40.fullmatch(revision):
        raise SystemExit('EXACT_SOURCE_REVISION_REQUIRED')
    found = set()
    visited = 0
    scan_truncated = False
    for root in ROOTS:
        root_depth = len(Path(root).parts)
        for directory, dirs, names in os.walk(root, followlinks=False):
            visited += 1
            depth = len(Path(directory).parts) - root_depth
            dirs[:] = sorted(name for name in dirs if name not in SKIP and not name.startswith('.'))
            if depth >= 7:
                dirs[:] = []
            if 'lean-toolchain' in names:
                candidate = Path(directory)
                found.add(str(candidate))
                nested = candidate/'.lake/packages/mathlib'
                if (nested/'lean-toolchain').is_file():
                    found.add(str(nested))
                dirs[:] = []
            if visited >= 50000:
                scan_truncated = True
                break
        if scan_truncated:
            break
    projects = [entry for entry in (project(p) for p in sorted(found)[:80]) if entry]
    toolchains = []
    for base in ['/root/.elan/toolchains', '/home/spinal-runner/.elan/toolchains', '/opt/lean', '/opt/lean4']:
        path = Path(base)
        if not path.is_dir():
            continue
        candidates = [path] + sorted(path.iterdir())[:80]
        for candidate in candidates:
            if safe_path(candidate) and (candidate/'bin/lean').is_file():
                toolchains.append({'path': str(candidate), 'lean_binary': str(candidate/'bin/lean'),
                                   'lake_present': (candidate/'bin/lake').is_file(),
                                   'lean_library_present': (candidate/'lib/lean').is_dir()})
    images = []
    raw = command(['docker', '--host', 'unix:///var/run/docker.sock', 'image', 'ls', '--no-trunc',
                   '--format', '{{json .}}'])
    for line in raw.splitlines()[:80]:
        try:
            item = json.loads(line)
        except ValueError:
            continue
        clean = {}
        for name in ['ID', 'Repository', 'Tag', 'Size']:
            value = item.get(name)
            if isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9._/:<>+ -]{1,256}', value):
                clean[name] = value
        if clean:
            images.append(clean)
    memory = {}
    for line in Path('/proc/meminfo').read_text().splitlines():
        key, _, value = line.partition(':')
        if key in {'MemTotal', 'MemAvailable', 'SwapTotal', 'SwapFree'}:
            memory[key + '_kib'] = int(value.split()[0])
    disks = []
    for path in ['/root', '/opt', '/home/spinal-runner']:
        if Path(path).is_dir():
            usage = shutil.disk_usage(path)
            disks.append({'path': path, 'total_bytes': usage.total, 'free_bytes': usage.free})
    report = {'schema': 'test02-netcup-environment-v1', 'status': 'PASS', 'host': HOST,
              'source_revision': revision, 'observed_at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
              'read_only': True, 'lean_executed': False, 'runtime_ready': False,
              'scan_truncated': scan_truncated or len(found) > 80, 'directories_inspected': visited,
              'projects': projects, 'toolchains': toolchains, 'docker_images': images,
              'memory': memory, 'disks': disks,
              'scope': 'Filesystem and Docker inventory only; no Lean execution or readiness claim.'}
    print('TEST02_ENVIRONMENT=' + json.dumps(report, sort_keys=True))


if __name__ == '__main__':
    main()

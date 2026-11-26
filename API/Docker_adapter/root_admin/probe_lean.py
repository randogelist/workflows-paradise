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
MATHLIB_IMAGE = 'sha256:e26ea40a60ac33aa560df302b1d2c23f2eefdd275bca49354ee61244a0d4eb38'
LEAN_BASE_IMAGE = 'sha256:3fc233b25c67dfe398deec1a216578207735a5c4dbb0b218a53cfe4beb6b0159'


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


def image_inventory(image_id):
    script = r"""set -eu
+for root in /opt /workspace /app /home /root; do
+ test ! -d "$root" || find "$root" -maxdepth 9 -type f -name lean-toolchain -not -path '*/.git/*' 2>/dev/null
+done | sort -u | head -n 80 | while IFS= read -r file; do
+ dir=$(dirname "$file")
+ printf 'PROJECT\t%s\t' "$dir"
+ head -c 256 "$file" | tr -d '\r\n'
+ printf '\t'
+ git -c safe.directory="$dir" -C "$dir" rev-parse HEAD 2>/dev/null | tr -d '\r\n' || true
+ printf '\t'
+ if test -d "$dir/Mathlib"; then printf true; else printf false; fi
+ printf '\t'
+ if test -d "$dir/.lake/build/lib/lean"; then
+  find "$dir/.lake/build/lib/lean" -type f -name '*.olean' 2>/dev/null | wc -l | tr -d ' \r\n'
+ else printf 0; fi
+ printf '\n'
+done
+for root in /opt /workspace /app /home /root /usr/local; do
+ test ! -d "$root" || find "$root" -maxdepth 9 -type f -path '*/bin/lean' 2>/dev/null
+done | sort -u | head -n 40 | while IFS= read -r file; do printf 'LEAN\t%s\n' "$file"; done
+printf 'PYTHON\t'; command -v python3 || true
+if test -f /etc/os-release; then
+ sed -n 's/^ID=/OS_ID\t/p;s/^VERSION_ID=/OS_VERSION_ID\t/p' /etc/os-release
+fi
+printf 'IMAGE_PROBE_COMPLETE\n'
+""".replace('\n+', '\n')
    raw = command(['docker', '--host', 'unix:///var/run/docker.sock', 'run', '--rm', '--read-only',
                   '--network', 'none', '--user', '0:0', '--cap-drop', 'ALL', '--security-opt',
                   'no-new-privileges', '--pids-limit', '64', '--memory', '1g', '--tmpfs',
                   '/tmp:rw,nosuid,nodev,size=16m', '--entrypoint', '/bin/sh', image_id, '-c', script], timeout=90)
    working = command(['docker', '--host', 'unix:///var/run/docker.sock', 'image', 'inspect',
                       '--format', '{{json .Config.WorkingDir}}', image_id]).strip()
    try:
        working = json.loads(working)
    except ValueError:
        working = ''
    result = {'image_id': image_id, 'inspection_complete': 'IMAGE_PROBE_COMPLETE' in raw.splitlines(),
              'projects': [], 'lean_binaries': [], 'read_only': True, 'network_disabled': True, 'lean_executed': False}
    if isinstance(working, str) and safe_path(working):
        result['working_directory'] = working
    for line in raw.splitlines():
        parts = line.split('\t')
        if len(parts) == 6 and parts[0] == 'PROJECT' and safe_path(parts[1]):
            item = {'path': parts[1], 'cache_path': parts[1]+'/.lake/build/lib/lean',
                    'mathlib_tree': parts[4] == 'true'}
            if re.fullmatch(r'[A-Za-z0-9._:/+-]{1,256}', parts[2]):
                item['lean_toolchain'] = parts[2]
            if HEX40.fullmatch(parts[3]):
                item['git_commit'] = parts[3]
            if parts[5].isdecimal():
                item['olean_count'] = int(parts[5]); item['cache_present'] = int(parts[5]) > 0
            result['projects'].append(item)
        elif len(parts) == 2 and parts[0] == 'PYTHON' and safe_path(parts[1]):
            result['python3_binary'] = parts[1]
        elif len(parts) == 2 and parts[0] in {'OS_ID', 'OS_VERSION_ID'}:
            val = parts[1].strip(chr(34))
            if re.fullmatch(r'[A-Za-z0-9._-]{1,64}', val):
                result[parts[0].lower()] = val
        elif len(parts) == 2 and parts[0] == 'LEAN' and safe_path(parts[1]):
            result['lean_binaries'].append(parts[1])
    return result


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
              'memory': memory, 'disks': disks, 'docker_environment': image_inventory(MATHLIB_IMAGE),
              'lean_base_environment': image_inventory(LEAN_BASE_IMAGE),
              'scope': 'Filesystem and Docker inventory only; no Lean execution or readiness claim.'}
    print('TEST02_ENVIRONMENT=' + json.dumps(report, sort_keys=True))


if __name__ == '__main__':
    main()

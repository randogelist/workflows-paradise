# Execute on Windows, never on the compiler host or CI.
param(
    [Parameter(Mandatory=$true)][ValidatePattern('^[0-9a-f]{40}$')][string]$Revision,
    [string]$Server = 'v2202607376101477840.nicesrv.de',
    [switch]$InstallAdminBroker,
    [switch]$InstallDockerAdapter,
    [switch]$BuildMathlibProfile,
    [switch]$InstallConstructionSnap,
    [switch]$InstallDummyLive
)
$ErrorActionPreference = 'Stop'
$modeCount = [int][bool]$InstallAdminBroker + [int][bool]$InstallDockerAdapter + [int][bool]$BuildMathlibProfile + [int][bool]$InstallConstructionSnap + [int][bool]$InstallDummyLive
if ($modeCount -gt 1) { throw 'SELECT_ONE_INSTALL_MODE' }
if ($Server -ne 'v2202607376101477840.nicesrv.de') { throw 'WRONG_SERVER' }
foreach ($cmd in 'git','ssh','scp') {
    Get-Command $cmd -ErrorAction Stop | Out-Null
}
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$remote = & git -C $repo remote get-url origin
if ($LASTEXITCODE -ne 0 -or $remote -notmatch '^(https://github\.com/|git@github\.com:)randogelist/workflows-paradise(\.git)?$') { throw 'WRONG_REPOSITORY' }
& git -C $repo fetch origin main
if ($LASTEXITCODE -ne 0) { throw 'FETCH_FAILED' }
& git -C $repo merge-base --is-ancestor $Revision refs/remotes/origin/main
if ($LASTEXITCODE -ne 0) { throw 'REVISION_NOT_ON_MAIN' }

$paths = @('ops/netcup-manual','ops/netcup-admin-broker','ops/netcup-docker-adapter','ops/netcup-mathlib-perf','ops/netcup-native-api/candidate-v5',
           'templates/LEANER_DEFAULT_433_LIBRARY_PROFILE.json',
           'schemas/NETCUP_LIBRARY_FINAL_PASS_RECEIPT.schema.json',
           'schemas/SPINAL_LIBRARY_PACKAGE_MANIFEST.schema.json',
           'schemas/LEANER_BRANCH_UNCONDITIONAL_FLAG.schema.json')
if ($InstallConstructionSnap) {
    $paths += @('ops/netcup-construction-snap','ops/netcup-native-api/candidate-v6',
                'schemas/LEANER_CONSTRUCTION_ASSIGNMENT.schema.json',
                'schemas/LEANER_CONSTRUCTION_UNCONDITIONAL_FLAG.schema.json',
                'schemas/NETCUP_CONSTRUCTION_WORK_AUDIT.schema.json',
                'schemas/NETCUP_CONSTRUCTION_PREPARED.schema.json',
                'schemas/NETCUP_CONSTRUCTION_FINAL_PASS_RECEIPT.schema.json',
                'schemas/NETCUP_CONSTRUCTION_REGISTRY_ADMISSION.schema.json',
                'schemas/NETCUP_CONSTRUCTION_RELEASE.schema.json',
                'schemas/SPINAL_CONSTRUCTION_PACKAGE_MANIFEST.schema.json')
}
if ($InstallDummyLive) {
    $paths += @('ops/netcup-dummy-live','ops/netcup-dummy-e2e','ops/netcup-construction-dummy',
                'ops/netcup-construction-snap','ops/netcup-native-api/candidate-v6')
}
$rows = @(& git -C $repo ls-tree --full-tree -r $Revision -- $paths)
if ($LASTEXITCODE -ne 0 -or $rows.Count -eq 0) { throw 'TREE_UNAVAILABLE' }
foreach ($row in $rows) {
    if ($row -notmatch '^100(644|755) blob [0-9a-f]{40}\t[A-Za-z0-9_./+@-]+$') { throw 'NONREGULAR_OR_UNSUPPORTED_SOURCE_PATH' }
}

$nonce = [guid]::NewGuid().ToString('N')
$name = "spinal-$Revision-$nonce"
$tar = Join-Path $env:TEMP "$name.tar"
$manifest = Join-Path $env:TEMP "$name.git-tree.txt"
$remoteTar = "/root/$name.tar"
$remoteManifest = "/root/$name.git-tree.txt"
$remoteDir = "/root/spinal-manual/$name"
$hostUser = "root@$Server"

# Check exact bytes before creating staged files.
$verifier = @'
import hashlib
import os
from pathlib import Path, PurePosixPath
import re
import stat
import sys
import tarfile

archive, manifest, tar_hash, manifest_hash, dest = sys.argv[1:]
archive, manifest, dest = map(Path, (archive, manifest, dest))
root = Path("/root/spinal-manual")

def require(ok, message):
    if not ok:
        raise SystemExit(message)

def verify_transfer(path, expected):
    s = path.lstat()
    require(stat.S_ISREG(s.st_mode) and s.st_uid == 0 and
            s.st_size <= 32 * 1024 * 1024, "UNSAFE_TRANSFER_FILE")
    with path.open("rb") as f:
        actual = hashlib.file_digest(f, "sha256").hexdigest()
    require(actual == expected, "TRANSFER_SHA256_MISMATCH")
    print("TRANSFER_SHA256_VERIFIED=" + actual, flush=True)

require(os.getuid() == 0 and os.uname().nodename.split(".")[0] ==
        "v2202607376101477840", "AUTHORIZED_NETCUP_ADMIN_REQUIRED")
require(dest.parent == root and
        re.fullmatch(r"spinal-[0-9a-f]{40}-[0-9a-f]{32}", dest.name),
        "INVALID_STAGE_DESTINATION")
require(archive == Path("/root") / (dest.name + ".tar") and
        manifest == Path("/root") / (dest.name + ".git-tree.txt"),
        "TRANSFER_PATH_MISMATCH")
verify_transfer(archive, tar_hash)
verify_transfer(manifest, manifest_hash)

expected = {}
directories = set()
for line in manifest.read_bytes().decode("ascii", "strict").splitlines():
    m = re.fullmatch(r"(100644|100755) blob ([0-9a-f]{40})\t([A-Za-z0-9_./+@-]+)", line)
    require(m is not None, "INVALID_GIT_TREE_ROW")
    mode, oid, name = m.groups()
    p = PurePosixPath(name)
    require(not p.is_absolute() and p.as_posix() == name and
            all(x not in ("", ".", "..") for x in name.split("/")) and
            name not in expected, "INVALID_OR_DUPLICATE_GIT_PATH")
    expected[name] = (mode, oid)
    directories.update(q.as_posix() for q in p.parents if q.as_posix() != ".")
require(0 < len(expected) <= 256, "INVALID_MEMBER_COUNT")

def git_blob_id(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode("ascii") +
                        b"\x00" + data).hexdigest()

payload = {}
total = 0
with tarfile.open(archive, "r:") as tf:
    for m in tf:
        name = m.name.rstrip("/") if m.isdir() else m.name
        if m.isdir():
            require(name in directories, "UNEXPECTED_ARCHIVE_DIRECTORY")
            continue
        require(m.isfile() and name in expected and name not in payload and
                0 <= m.size <= 4 * 1024 * 1024, "UNEXPECTED_ARCHIVE_MEMBER")
        total += m.size
        require(total <= 16 * 1024 * 1024, "ARCHIVE_PAYLOAD_LIMIT")
        f = tf.extractfile(m)
        require(f is not None, "ARCHIVE_READ_FAILED")
        data = f.read(m.size + 1)
        require(len(data) == m.size, "ARCHIVE_MEMBER_SIZE_MISMATCH")
        require(git_blob_id(data) == expected[name][1],
                "GIT_BLOB_MISMATCH=" + name)
        if name.endswith(".sh"):
            require(b"\r" not in data and not data.startswith(b"\xef\xbb\xbf"),
                    "POSIX_LINE_ENDING_MISMATCH=" + name)
        payload[name] = data
require(set(payload) == set(expected), "MISSING_ARCHIVE_MEMBER")
print("EXACT_GIT_BLOBS_VERIFIED=" + str(len(payload)), flush=True)

os.umask(0o077)
root.mkdir(mode=0o700, exist_ok=True)
s = root.lstat()
require(stat.S_ISDIR(s.st_mode) and s.st_uid == 0 and
        not s.st_mode & 0o077, "UNSAFE_STAGE_ROOT")
dest.mkdir(mode=0o700)
for name, data in sorted(payload.items()):
    target = dest / name
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with target.open("xb") as f:
        os.fchmod(f.fileno(), 0o700 if expected[name][0] == "100755" else 0o600)
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    require(git_blob_id(target.read_bytes()) == expected[name][1],
            "STAGED_BLOB_READBACK_MISMATCH=" + name)
print("STAGED_GIT_BLOB_READBACK=PASS", flush=True)
print("STAGED=" + str(dest), flush=True)
'@

try {
    # Override Windows checkout EOL conversion for the archive operation.
    & git -C $repo -c core.autocrlf=false -c core.eol=lf archive --format=tar "--output=$tar" $Revision -- $paths
    if ($LASTEXITCODE -ne 0) { throw 'ARCHIVE_FAILED' }
    $utf8 = [System.Text.UTF8Encoding]::new($false)
    $lf = [string][char]10
    [System.IO.File]::WriteAllText($manifest, (($rows -join $lf) + $lf), $utf8)
    $sha = (Get-FileHash -LiteralPath $tar -Algorithm SHA256).Hash.ToLowerInvariant()
    $treeSha = (Get-FileHash -LiteralPath $manifest -Algorithm SHA256).Hash.ToLowerInvariant()
    Write-Host "APPROVED_REVISION=$Revision"
    Write-Host "TRANSFER_SHA256=$sha"
    Write-Host "GIT_TREE_MANIFEST_SHA256=$treeSha"
    # OpenSSH prompts interactively; never pass secrets as arguments.
    & scp -o StrictHostKeyChecking=yes $tar $manifest ("{0}:/root/" -f $hostUser)
    if ($LASTEXITCODE -ne 0) { throw 'SCP_FAILED' }
    # Base64 preserves verifier text across Windows native argument handling.
    $encoded = [Convert]::ToBase64String($utf8.GetBytes($verifier))
    $remoteCommand = "printf '%s' '$encoded' | base64 -d | python3 -I - '$remoteTar' '$remoteManifest' '$sha' '$treeSha' '$remoteDir'"
    # Capture actual remote stdout once. Do not scrape Write-Host or $Matches.
    $stageLines = @(& ssh -o StrictHostKeyChecking=yes $hostUser $remoteCommand)
    $stageExit = $LASTEXITCODE
    foreach ($line in $stageLines) { Write-Host "$line" }
    if ($stageExit -ne 0) { throw "REMOTE_STAGING_FAILED_EXIT_$stageExit" }
    $verified = @($stageLines | Where-Object { "$_" -ceq 'STAGED_GIT_BLOB_READBACK=PASS' })
    $stagePaths = @($stageLines | Where-Object { "$_" -clike 'STAGED=*' })
    $verifiedCounts = @($stageLines | Where-Object { "$_" -ceq ("EXACT_GIT_BLOBS_VERIFIED=" + $rows.Count) })
    if ($verified.Count -ne 1 -or $verifiedCounts.Count -ne 1 -or
        $stagePaths.Count -ne 1 -or "$($stagePaths[0])" -cne "STAGED=$remoteDir") {
        throw 'VERIFIED_STAGE_NOT_FOUND'
    }

    if ($InstallAdminBroker) {
        # Explicit operator-authorized root bootstrap, only after exact
        # byte verification. This does not activate Lean or the public API.
        $installCommand = "cd '$remoteDir' && bash -n ops/netcup-admin-broker/install.sh && bash ops/netcup-admin-broker/install.sh '$Revision'"
        Write-Host "INSTALLING_APPROVED_ADMIN_BROKER=$Revision"
        & ssh -t -o StrictHostKeyChecking=yes $hostUser $installCommand
        $installExit = $LASTEXITCODE
        if ($installExit -ne 0) { throw "ADMIN_BROKER_INSTALL_FAILED_EXIT_$installExit" }
        Write-Host 'ADMIN_BROKER_INSTALL_COMMAND_COMPLETED'
    } elseif ($InstallDockerAdapter) {
        $installCommand = "cd '$remoteDir' && bash -n ops/netcup-docker-adapter/install.sh && bash ops/netcup-docker-adapter/install.sh '$Revision'"
        Write-Host "INSTALLING_APPROVED_DOCKER_ADAPTER=$Revision"
        & ssh -t -o StrictHostKeyChecking=yes $hostUser $installCommand
        $installExit = $LASTEXITCODE
        if ($installExit -ne 0) { throw "DOCKER_ADAPTER_INSTALL_FAILED_EXIT_$installExit" }
        Write-Host 'DOCKER_ADAPTER_INSTALL_COMMAND_COMPLETED'
    } elseif ($InstallConstructionSnap) {
        $installCommand = "cd '$remoteDir' && bash -n ops/netcup-construction-snap/install-stage.sh && bash ops/netcup-construction-snap/install-stage.sh '$Revision'"
        Write-Host "STAGING_APPROVED_CONSTRUCTION_RELEASE=$Revision"
        & ssh -t -o StrictHostKeyChecking=yes $hostUser $installCommand
        if ($LASTEXITCODE -ne 0) { throw 'CONSTRUCTION_RELEASE_STAGE_FAILED' }
        Write-Host 'CONSTRUCTION_RELEASE_STAGE_COMMAND_COMPLETED'
    } elseif ($InstallDummyLive) {
        $installCommand = "cd '$remoteDir' && bash -n ops/netcup-dummy-live/install-stage.sh && bash ops/netcup-dummy-live/install-stage.sh '$Revision'"
        Write-Host "STAGING_APPROVED_DUMMY_LIVE_RELEASE=$Revision"
        & ssh -t -o StrictHostKeyChecking=yes $hostUser $installCommand
        if ($LASTEXITCODE -ne 0) { throw 'DUMMY_LIVE_STAGE_FAILED' }
        Write-Host 'DUMMY_LIVE_STAGE_COMMAND_COMPLETED_SERVICE_NOT_STARTED'
    } elseif ($BuildMathlibProfile) {
        $installCommand = "cd '$remoteDir' && bash -n ops/netcup-mathlib-perf/install.sh && bash ops/netcup-mathlib-perf/install.sh '$Revision'"
        Write-Host "STARTING_APPROVED_MATHLIB_PROFILE_BUILD=$Revision"
        & ssh -t -o StrictHostKeyChecking=yes $hostUser $installCommand
        $installExit = $LASTEXITCODE
        if ($installExit -ne 0) { throw "MATHLIB_PROFILE_INSTALL_FAILED_EXIT_$installExit" }
        Write-Host 'MATHLIB_PROFILE_INSTALL_COMMAND_COMPLETED'
    } else {
        Write-Host "On Netcup, review the files and execute:"
    }
    if (-not $InstallAdminBroker -and -not $InstallDockerAdapter -and -not $BuildMathlibProfile -and -not $InstallConstructionSnap -and -not $InstallDummyLive) {
        Write-Host "cd '$remoteDir'"
        Write-Host "bash -n ops/netcup-manual/install-api-loopback.sh && bash -n ops/netcup-manual/build-leaner.sh && bash -n ops/netcup-manual/archive-binary.sh"
        Write-Host "bash ops/netcup-manual/install-api-loopback.sh '$Revision'"
        Write-Host "bash ops/netcup-manual/build-leaner.sh '$Revision'"
    }
    Write-Output "STAGED=$remoteDir"
    Write-Host 'No Lean or Docker operation was executed by Windows.'
} finally {
    foreach ($file in @($tar,$manifest)) {
        if (Test-Path -LiteralPath $file) { Remove-Item -LiteralPath $file -Force }
    }
}

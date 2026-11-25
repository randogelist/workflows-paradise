# Execute on Windows, never on the compiler host or CI.
param(
    [Parameter(Mandatory=$true)][ValidatePattern('^[0-9a-f]{40}$')][string]$Revision,
    [string]$Server = 'v2202607376101477840.nicesrv.de'
)
$ErrorActionPreference = 'Stop'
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
$paths = @('ops/netcup-manual','ops/netcup-native-api/candidate-v5',
           'templates/LEANER_DEFAULT_433_LIBRARY_PROFILE.json',
           'schemas/NETCUP_LIBRARY_FINAL_PASS_RECEIPT.schema.json',
           'schemas/SPINAL_LIBRARY_PACKAGE_MANIFEST.schema.json',
           'schemas/LEANER_BRANCH_UNCONDITIONAL_FLAG.schema.json')
$rows = & git -C $repo ls-tree -r $Revision -- $paths
if ($LASTEXITCODE -ne 0 -or -not $rows) { throw 'TREE_UNAVAILABLE' }
foreach ($row in $rows) {
    if ($row -notmatch '^100(644|755) blob [0-9a-f]{40}\t') { throw 'NONREGULAR_SOURCE' }
}
$nonce = [guid]::NewGuid().ToString('N')
$name = "spinal-$Revision-$nonce"
$tar = Join-Path $env:TEMP "$name.tar"
$remoteTar = "/root/$name.tar"
$remoteDir = "/root/spinal-manual/$name"
$hostUser = "root@$Server"
try {
    & git -C $repo archive --format=tar "--output=$tar" $Revision -- $paths
    if ($LASTEXITCODE -ne 0) { throw 'ARCHIVE_FAILED' }
    $sha = (Get-FileHash -LiteralPath $tar -Algorithm SHA256).Hash.ToLowerInvariant()
    Write-Host "APPROVED_REVISION=$Revision"
    Write-Host "TRANSFER_SHA256=$sha"
    # OpenSSH prompts interactively; do not put passwords in scripts or chat.
    & scp -o StrictHostKeyChecking=yes $tar ("{0}:{1}" -f $hostUser,$remoteTar)
    if ($LASTEXITCODE -ne 0) { throw 'SCP_FAILED' }
    $remoteCommand = "set -eu; umask 077; printf '%s  %s\n' '$sha' '$remoteTar' | sha256sum -c -; test ! -L /root/spinal-manual; mkdir -p /root/spinal-manual; mkdir -m 0700 '$remoteDir'; tar -xf '$remoteTar' --no-same-owner --no-same-permissions -C '$remoteDir'; printf '%s\n' 'STAGED=$remoteDir';"
    & ssh -o StrictHostKeyChecking=yes $hostUser $remoteCommand
    if ($LASTEXITCODE -ne 0) { throw 'REMOTE_STAGING_FAILED' }
    Write-Host "On Netcup, review the files and execute:"
    Write-Host "cd '$remoteDir'"
    Write-Host "bash -n ops/netcup-manual/install-api-loopback.sh; bash -n ops/netcup-manual/build-leaner.sh; bash -n ops/netcup-manual/archive-binary.sh"
    Write-Host "bash ops/netcup-manual/install-api-loopback.sh '$Revision'"
    Write-Host "bash ops/netcup-manual/build-leaner.sh '$Revision'"
    Write-Host 'No Lean or Docker operation was executed by Windows.'
} finally {
    if (Test-Path -LiteralPath $tar) { Remove-Item -LiteralPath $tar -Force }
}

# NETCUP_PATCH_MANAGER — infrastructure patch transport

Provider main owns the patch source and CI; the independent Netcup host
owns installation. This increment stages and installs versioned native
v5 release files only. No activation, TLS/sshd change, active Leaner
mutation, credentials in Git, mathematical evidence change or CI Lean.

A single immutable addition at ops/netcup-patch-manager/events/ID.json
triggers the central netcup-patch-relay workflow on spinal-relay.
Event schema: spinal-netcup-patch-event-v1; fields event_id, revision
(full commit), operation STAGE_NATIVE_V5 or APPLY_APPROVED_NATIVE_V5.
Require the event as the only changed file. No routine push applies.

The runner reads a fixed allowlist of regular Git blobs at the exact
revision, statically validates Python and JSON, five API routes and
Mathlib-free Lean 4.33.0 profile with admission disabled, and stages
a manifest-bound copy under its private ~/.spinal-patch-inbox/REV.
PATCH_STAGED is not administrator approval or service deployment.

APPLY_APPROVED_NATIVE_V5 additionally needs a root-approved exact
revision. An independently provisioned trusted root-owned read-only
clone at /root/workflows-paradise-provider must contain the reviewed
revision. After independently fetching and reviewing REV, including
patch.py and all payload files, the administrator can run:

    git -C /root/workflows-paradise-provider show REV:ops/netcup-patch-manager/patch.py > /root/spinal-reviewed-patch.py
    chmod 0600 /root/spinal-reviewed-patch.py
    python3 -I /root/spinal-reviewed-patch.py authorize REV

Replace REV with the full approved SHA. The script checks its own
exact bytes against that revision, reads the fixed payload from the
root-owned Git objects, and snapshots it. It provisions a 45-minute,
one-use loopback-only forced-command SSH grant. The client key remains
on Netcup; the runner cannot authorize itself. Pin the actual local SSH
host key, forbid forwarding, PTY, unrestricted shell and passwords.
No GitHub Actions secret or sshd configuration change.

The CI then requests exactly "spinal-patch-v1 REV" over SSH to
root@127.0.0.1. The forced command consumes the grant and installs only
the immutable root-owned release directory /opt/spinal/native-v5/releases/REV,
with fixed member allowlist and readback. A matching SSH receipt must
bind the same manifest digest as CI staging. A consumed, expired or
conflicting grant requires administrator reconciliation, not automatic
rearming. A missing grant blocks SSH, preserving staged bytes.
Expired key lines can be removed by their exact spinal-patch-REV comment.

No service start/restart, symlink switch, runtime manager, credential
installation or Docker execution is part of this operation. Those
require separate reviewed deployment gates. Release contents remain
private to root until authorized runtime installation. Prior provider
pins and all evidence remain unchanged. Future patch classes require
reviewed fixed operations, never general root shell access.

PATCH_STAGED != PATCH_RELEASE_INSTALLED != API_DEPLOYED != PROOF_PASS.
Rotate any previously exposed root password outside this workflow.

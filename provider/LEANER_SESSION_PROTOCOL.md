# Persistent Leaner session protocol

**Profile scope (v1.8.0):** For newly explicitly adopted native sessions, [COMPILE_ONCE_PROTOCOL.md](COMPILE_ONCE_PROTOCOL.md) is authoritative for certification, publication, observation and release. Earlier CI job, repeated rebuild and replay requirements apply only to legacy pinned CI profiles. All shared source, dependency, scope, proof-audit and safety requirements remain in force. No automatic migration.


## 1. Reservation and persistent container

Each Leaner has one authorized B-Tier-derived bridge and one persistent,
isolated Netcup Docker workspace per exact reservation. Bind session ID to
the entire lease (worker, reservation, generation, controller, repository,
branch, obligation and provider pin), B-Tier chain, exact Lean patch version,
image digest, platform, environment/dependency lock and canonical interfaces.
Record actual container and workspace identities. Attach verified immutable
toolchain, Mathlib and frozen binary caches read-only. Candidate output alone
is writable. No per-request toolchain installation, lake update or hidden
dependency drift. Do not expose host credentials, unrestricted mounts or
Docker sockets to proof code or the CI relay.

Lean register reserves slot and obligation atomically as RESERVED_PENDING,
acquires a fenced backend lease, and authorizes an explicit start/attach
event. The independent Netcup manager starts or reattaches the container.
Only matching container readiness and a live lease permit REGISTERED/ACTIVE
work. Failed or ambiguous startup is an obstruction, not a free slot or
accessible A-Tier. No automatically spawned GPT. The logical session is
bound to the target bridge branch. CI runs reviewed workflow code only from workflows-paradise/main; the assigned
project repository and branch are exact source data, not an authorization
to execute local project workflows or shell scripts.

## 2. CI observation and compiler control

Registration explicitly triggers a GitHub Actions observation session when
the dispatcher is available. Use the reviewed immutable request mailbox if
direct dispatch is unavailable; no ordinary source push implies compilation.
GitHub jobs relay authenticated requests, observe status, retrieve bounded
diagnostics and publish artifacts. The independently installed Netcup manager,
not a GitHub job or any child/container of it, starts and operates the
compiler. No local Lean, Lake or kernel audit.

Keep the Netcup session/container lifetime independent of CI run lifetime.
The observer template uses a 240-minute job timeout and a 210-minute
observation window as conservative defaults. An expired observer returns
WINDOW_EXPIRED; a subsequent authorized run attaches to the same container,
reservation and generation. A verified timeout of the current session run or one of its session-owned
jobs initiates automatic safe ABORT/unregistration per LEANER_TIMEOUT_PROTOCOL.md.
Ordinary cancellation without timeout, disconnection or planned window expiry
only detaches the observer. No event alone establishes proof closure or safe
permission to reassign. Automatic renewal requires a reviewed authorized dispatcher;
this release does not provide one.

Use separate restricted runner capacity for short control/status/exit and
publication requests; eight long observers must not starve those requests.
The durable Netcup queue owns compiler scheduling. Eight logical leases do
not guarantee eight concurrent heavy compiles. Preserve the shared CPU/RAM
budget and isolated workspaces. GPT chooses up to three microscopic source
preparation targets during polling; default one outstanding compiler request
per lease. No implicit background GPT execution.

## 3. Durable exit and unregistration

EXIT_TRIGGER is a durable authenticated control record, not a mutable
environment variable in an already-running process. Modes: NONE, FINALIZE,
ABORT. Bind each event to an immutable event ID, session, reservation,
generation, monotonically increasing sequence and explicit authorization.
Reject stale/conflicting events; reconcile identical retries idempotently.
Do not store credentials in Git or exit records.

Normal Lean unregister requests FINALIZE unless matching indexed unconditional
closure already exists. The service rejects new work, drains and reconciles
outstanding requests, and retains the slot. Require the matching TRIGGER_READY
event, exact clean committed source/tree, environment and proof target.
Commit an authorized overlay before finalization or retain it as a candidate.
If readiness or exact source is missing, report obstruction and keep
candidate and lease. Never release solely because the exit flag was set.

Lean unregister abort is the distinct explicit ABORT path: preserve candidates
and Last-Good, stop or reconcile active jobs, verify the old generation is
fenced and the container cannot execute further work, then release safely.
No green proof signal. Failed release remains RELEASE_PENDING. A verified
current CI timeout authorizes the automatic timeout-abort path defined in
LEANER_TIMEOUT_PROTOCOL.md; cancellation without such evidence does not.

## 4. Finalization, packaging and replay

On an authorized FINALIZE event, the independent Netcup finalizer freezes
the exact source, revalidates or cleanly builds the exact target, and produces
a matching authenticated NETCUP_FINAL_PASS and immutable archive containing
Lean sources, compiled modules and required dependency objects, manifest,
receipt and audit evidence. Mutable work output is not final evidence.

The authorized exit may automatically continue the existing CI call after
the matching final receipt exists; this is not a bypass of its contract.
CI checks out exact source, authenticates and hash-checks the package, safely
unpacks and repacks its outer transport envelope, and uploads a quarantined
artifact. An independent fresh Netcup replay container with the exact
compatible toolchain and dependency lock downloads that actual artifact by
immutable ID and digest. It verifies/extracts it, imports canonical modules,
checks exact theorem type and transitive axioms and performs the required
independent kernel replay using a reviewed checker. No mutable work-container
mount and no silent proof rebuild during replay.

Only after authenticated replay and final publication of the unchanged inner
binary with matching evidence and a verified durable index/location may the
complete FROZEN_UNCONDITIONAL contract produce BRIDGE-CLOSED. Bind publication
claims to session, generation, trigger, source and receipt; reconcile repeated
or concurrent attempts idempotently instead of issuing competing evidence.
Record closure before safe release of that exact generation and tear down or
detach the workspace only after evidence and candidate state are preserved.
A release failure does not invalidate independently valid evidence, but keeps
the slot unavailable. Failed finalization, replay or publication retains the
candidate and reservation; no closure signal. All bridges frozen is not a
sealed Spine.

## 5. State and implementation handoff

Session phases are operational, not proof evidence: STARTING, ACTIVE, DRAINING,
FINALIZING, FINAL_PASS_READY, PUBLISHING, REPLAYING, CERTIFIED_RELEASE_PENDING,
ABORTING, ABORT_READY, FAILED_RETAINED, RELEASED. Observer attachment is a
separate state. Global occupation remains RESERVED_PENDING during acquisition,
REGISTERED during work/finalization, RELEASE_PENDING during safe teardown,
then UNREGISTERED only after confirmed fencing and release. Keep history.

Use the centrally installed .github/workflows/spinal-leaner-session.yml and
.github/workflows/spinal-publication.yml on workflows-paradise/main. Never
copy/install these workflows in mathematical projects. The session observer requires a
restricted spinal-session runner; control, publication and finish use a
separate spinal-relay capacity. Enforce runner access outside workflow YAML.

The root-owned, administrator-installed /opt/spinal/bin/session-relay adapter
and independent Netcup session manager must implement and verify these
allowlisted operations before admission is enabled:

observe --control-repository R --control-commit W --session-id S
        --reservation-id L --generation G --project-repository P
        --project-branch B --provider-commit V --event-id E
        --run-id U --run-attempt A --observe-seconds N
        --poll-default-seconds 300 --poll-policy soft --output O

Accept an authorized start/reattach event and matching RESERVED_PENDING or
REGISTERED lease; reconcile idempotently. Return bounded JSON binding
control_repository, control_commit, project_repository, project_branch,
provider_commit, event_id, session_id, reservation_id, generation and outcome. Allowed
outcomes: WINDOW_EXPIRED (retain lease), FINAL_PASS_READY (matching
trigger_id, receipt_id, source_commit and scoped publication authorization),
ABORT_READY (safe abort reconciliation ready). Blocked or failed returns
nonzero. The service authenticates all claims; JSON shape is not authentication.

finish --control-repository R --control-commit W --session-id S
       --reservation-id L --generation G --project-repository P
       --project-branch B --provider-commit V --event-id E
       --run-id U --run-attempt A --outcome K --output O

For FINAL_PASS_READY, independently verify the actual published artifact and
replay, exact unconditional closure, durable index/location and matching lease
before recording closure and safely releasing. For ABORT_READY, confirm safe
abort with no evidence promotion. Reconcile idempotently; retain lease if any
release step is uncertain. Registry transitions must use the authorized global
CAS mechanism; absence of a trusted writer is a release obstruction. Return a
bounded receipt without secrets. Never release on job exit code alone.

The adapter relays to the independent service; no direct compiler or container
launch. The previous central control gateway does not implement these new
session/exit/finalization operations. The templates are prepared configuration,
not proof of deployment. No live session manager, adapter, automatic renewal,
runner capacity, finalizer or replay pass is asserted by this release.

## 7. Timeout reconciliation

Install the pinned timeout workflow alongside the session and publication
workflows. A separate trusted completion observer must independently verify
the current run/attempt and a genuine GitHub timeout, resolve the assigned
branch from the exact live lease, fence the old Netcup generation, preserve
candidates, record branch status and safely release the global registry.
See [timeout protocol](LEANER_TIMEOUT_PROTOCOL.md). A stale run cannot
unregister a newer observer or lease. Runtime adapter remains required.

Central session start/reattach uses an immutable event under
ops/netcup-control/session-events/ or dispatch of an existing event ID.
The adapter checks the authorized reservation and exact project/provider
pin compatibility, not only the JSON shape. See CENTRAL_CI_PROTOCOL.md.

## 8. Container heartbeat and adaptive observation

The independent lightweight worker control agent remains responsive during
compilation and returns authenticated-channel status/heartbeat snapshots to
the manager. The central observer reports them to GitHub on a soft 300-second
default, adapting earlier or later as useful; terminal events and exit
requests are processed promptly. This is not the 210-minute observation
window or 240-minute CI timeout. Missing heartbeat means STALE/obstruction,
not automatic timeout or release. See LEANER_CONTAINER_TRANSPORT_PROTOCOL.md.
The new observer CLI flags are a proposed adapter contract; runtime support
must be verified before admission.


## Branch-bound Leaner job (v1.6.3)

See LEANER_JOB_PROTOCOL.md for branch junction, commit-light iteration and the exact job exit condition. FINALIZE means candidate readiness; freeze/commit exact source before certification. Under v1.6.3 fresh verification requires original artifact binary/kernel replay and separate clean source rebuild of packaged bridge modules in isolated Netcup state using pinned caches. Bind the additional authenticated rebuild evidence before publication/finish; no mutable candidate reuse or silent artifact replacement. A CI observer is not a compiler; use matching sequenced status when live logs are unavailable.


## JSON and clean parallel bridge extension (v1.6.4)

Under the new job protocol use typed JSON source packets and reviewed
internal dependency-DAG scheduling within the same assigned bridge and
lease. Require original A replay, separate clean source rebuild, own final
receipt and independent replay of clean B, and unchanged final B publication
with complete lineage before job closure. Prior v1.6.3 gate is refined,
not retroactively changed. Timing metadata and 30-second source views
are scheduling hints only. No runtime deployment or evidence promotion.
See LEANER_CODE_PACKET_PROTOCOL.md and LEANER_PARALLEL_BUILD_PROTOCOL.md.

## Native delivery (v1.7.3)

Native COMMIT is the authorized bridge delivery transaction: drain/freeze candidate, trusted Netcup minimal source export with CAS/readback, then existing authenticated FINALIZE and certification. Normal native unregister uses this delivery lifecycle when required. Legacy administrative Commit and pinned CI exit contracts remain distinct. User-visible central CI observation mirrors exact host status; display-only status is not a current session-owned CI timeout. No additional lease or parallel compiler queue.
See LEANER_NATIVE_COMMIT_PROTOCOL.md. Runtime implementation remains pending.

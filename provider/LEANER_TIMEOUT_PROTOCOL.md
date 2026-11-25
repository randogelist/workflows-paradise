# Automatic CI timeout unregistration

**Profile scope (v1.8.0):** For newly explicitly adopted native sessions, [COMPILE_ONCE_PROTOCOL.md](COMPILE_ONCE_PROTOCOL.md) is authoritative for certification, publication, observation and release. Earlier CI job, repeated rebuild and replay requirements apply only to legacy pinned CI profiles. All shared source, dependency, scope, proof-audit and safety requirements remain in force. No automatic migration.


## Trigger and ownership

A confirmed terminal GitHub Actions timeout of the current branch-bound
Leaner session run, or a job owned by that run (including publication or
finish), automatically authorizes a scoped timeout ABORT and unregistration.
It does not authorize another compiler request, proof finalization or closure.

Distinguish a planned WINDOW_EXPIRED (successful renewable observation
window), ordinary cancellation without verified timeout, network disconnect,
and an unknown result from an actual timeout. These are detach-only or
obstructions, not timeout release events. A queued or missing run is not a
timeout. Confirm the actual run/job conclusion via the authenticated GitHub
API; workflow-level failure/cancellation may conceal a timed-out job.
Do not infer timeout from elapsed wall time alone.

Bind the event to repository, reviewed workflow identity, run ID, run
attempt, current session/observer epoch, exact reservation ID and fencing
generation. Resolve the target project branch from the authorized lease and
session ledger, not from the event's workflow branch or an arbitrary input.
The reviewed workflow runs in workflows-paradise/main, never in the
assigned mathematical project branch. Ignore stale, duplicate, unrelated or already
released runs idempotently. A newer authorized observer or generation
must not be released by an old timeout.

## Safe timeout exit and GitHub reconciliation

1. Record an authenticated timeout exit event and transition the matching
   occupation to RELEASE_PENDING (same-commit global history/README view).
   Stop accepting new work; retain the slot and obligation ownership.
2. Fence the matching Netcup generation, stop or reconcile its active
   compiler, finalizer and replay requests and container. Preserve candidate
   sources, available work artifacts, immutable evidence and Last-Good.
   Confirm the old generation can no longer execute or publish.
3. Write an idempotent TIMEOUT_UNREGISTERED operational record on the
   exact assigned downstream project branch (not the workflow default
   branch unless that is the assignment). Use the project's branch-state
   surface plus durable history, exact expected parent, scoped authorization
   and non-force compare-and-swap. Record reservation/generation, session,
   run/attempt, timeout evidence and preserved candidate references; clear
   only its matching active assignment. Do not change theorem source,
   project goal, provider pin or mathematical evidence status. If the branch
   was removed, changed ownership or cannot be written, do not silently
   redirect to another branch.
4. Once host fencing, cleanup and branch reconciliation are confirmed,
   atomically clear only the matching reservation/obligation in
   workflows-paradise/main workers/OCCUPATION.json, append the history
   record and regenerate README from that revision. Use the exact expected
   parent and non-force CAS; retry after rereading concurrent changes.

Cross-repository writes are not atomic. Retain a durable reconciliation
journal and idempotent operation IDs. If any required step is unavailable
or ambiguous, retain RELEASE_PENDING, report the obstruction and reconcile
the same generation later. Never expose a free slot while work may still
run or its branch state is unreconciled. An already completed and indexed
certificate remains valid; timeout supplies no new proof evidence, and
no BRIDGE-CLOSED signal may be emitted merely from the timeout.

## Separate completion workflow

Use the installed .github/workflows/spinal-leaner-timeout.yml only in
workflows-paradise/main. It observes completed runs of the exact named session
workflow, including failures/cancellations so an underlying actual timed-out
job can be checked. It runs on separate restricted spinal-relay capacity,
never inside the job that timed out. No checkout or untrusted artifact
execution. It relays only to an administrator-installed reviewed adapter.

The session-relay adapter needs a new fixed operation:

reconcile-timeout --control-repository R --control-commit W
                  --run-id U --run-attempt A --output O

The adapter/service must retrieve authenticated run and job metadata, verify
the actual timeout, match the current session ledger and fencing generation,
and perform the above scoped host and GitHub reconciliation. Return a
bounded nonsecret receipt with run/attempt/control_repository, outcome, and evidence
references. Valid outcomes: NO_TIMEOUT, STALE_OR_ALREADY_RELEASED,
TIMEOUT_UNREGISTERED. RELEASE_PENDING/blocked outcomes return nonzero,
with preserved state and diagnostics. The service needs reviewed scoped
GitHub write authorization for the assigned branch and global registry;
the workflow token itself is read-only. No local or GitHub-job Lean/Lake,
kernel audit, privileged container launch or arbitrary command execution.
The adapter, completion workflow and cleanup behavior require deployment
and runtime verification before this automatic release path is operational.

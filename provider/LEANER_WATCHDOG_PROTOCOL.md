# SPINAL_WATCHDOG_V1 — independent request supervision

## Authority and lifetime

The independent Netcup manager owns the execution watchdog. GitHub Actions
relays requests, status, diagnostics and result artifacts; it does not own
the compiler, run a compiler child, acquire Docker authority or implement
termination by cancelling a relay job. GPT is not the runtime supervisor.
The watchdog remains active for the entire request including when the
GPT interaction or CI observer is absent.

The watchdog's internal event-driven control path is separate from the
soft 300-second reporting/polling cadence. Use prompt events and short
bounded sampling where events are unavailable; 2 seconds is an initial
host sampling target, subject to measured overhead, not a delivery or
hard-real-time guarantee. No artificial sleep to meet a report boundary.

## Mandatory cache-only preflight

Ordinary work is CACHE_ONLY for dependencies; project-local changed modules
and their explicitly authorized dependent closure may compile. A separate
administrator-approved bootstrap is required for missing dependencies,
cache hydration, dependency update or toolchain installation. A work request
must never silently switch to bootstrap. No automatic fallback or rebuild
from scratch.

Before launching any Lean/Lake operation, independently verify:

- exact lease, generation, request digest, source inventory and authorized
  build plan; exact image, Lean toolchain, environment lock, package revisions
  and required import/native object closure (including Mathlib);
- actual content-bound cache inventory and compatible build traces/artifacts;
  cached objects alone do not guarantee Lake will not rebuild;
- verified read-only toolchain, dependency sources/objects and frozen binary
  mounts at the paths that the actual compiler/Lake build will resolve;
  no writable dependency shadow, no network or dynamic elan provisioning;
- dependency-only tasks must not be scheduled for ordinary work; authorize
  project compilation targets and the affected local dependent closure;
- measured per-request CPU/RAM/PID/disk/runtime budgets, a controllable
  execution identity and a responsive independent host supervisor.

Preflight is fail-closed. Missing or unknown evidence yields a terminal
BLOCKED_PRECHECK for that request, no compiler launch, candidate retained.
Never claim the cache is valid just because a directory exists or a previous
CI was green. Reuse verified immutable inventory metadata when its identity
and immutability are independently established, rather than repeatedly
hashing gigabytes of unchanged files.

## Runtime detection and action

Consume trusted host observations bound to exact request_sha256,
lease_sha256, generation, execution_epoch, container/process-tree identity
and monotonic observation sequence. Discard stale/mismatched observations.
Separate supervisor observations from untrusted proof output; stdout alone
cannot attest a dependency build, safe cleanup, proof or timeout.

Stop on confirmed unauthorized dependency compilation (Mathlib or another
pinned dependency), attempted dependency update/install/hydration,
immutable-cache mutation or shadowing, forbidden build target, exhausted
resource budget, or lost execution control. Inspect actual scheduler/exec
identity and dependency provenance, not merely a string containing Mathlib.
Lake's output or trace may be a useful early warning. Suspicious progress
lines such as "Building Mathlib..." may conservatively stop a request as
SUSPECTED_DEPENDENCY_REBUILD; preserve the line and do not label it a
confirmed rebuild without corroborating trusted evidence. Ordinary Lean
errors are diagnostics, not watchdog incidents by themselves.

## Automatic stop and reconciliation

1. Atomically record the first intervention reason and exact execution
   binding, mark CANCEL_REQUESTED and prevent further work for that request.
2. Stop the independently managed compiler process tree/cgroup using a
   reviewed request-bound mechanism. Send graceful termination, then
   escalate after a bounded administrator-configured grace period. Killing
   a Docker CLI client alone is insufficient. If request-level isolation
   cannot be guaranteed, stop the exact designated container and retain
   its persistent workspace; recover only after reconciliation.
3. Verify the exact execution and all descendants have stopped, no further
   writes can occur, and the immutable cache and Last-Good were preserved.
   Unverified or ambiguous cleanup stays INTERRUPTED, blocks further work
   and retains the lease. Do not retry automatically or mark a slot free.
4. Preserve immutable submitted source, bounded diagnostics, trigger
   evidence, actual stop/exit state and candidate/Last-Good references.
   Quarantine partial build objects; do not reuse them as verified output.
5. Persist a matching terminal response promptly. A reconciled watchdog
   cancellation is operational WORK_CANCELLED with the reason; map it to
   the existing gateway's FAILED/NETCUP_WORK_FAILED result only when stop
   and identity are confirmed, never to NETCUP_WORK_PASS. BLOCKED_PRECHECK
   is likewise a non-pass. Unknown cleanup is INTERRUPTED.

The request remains distinct from its lease/session. An ordinary watchdog
stop retains the reservation and permits a later explicitly authorized
repair request only after safe reconciliation. It does NOT finalize,
unregister or promote proof evidence. The existing verified current
GitHub-session timeout protocol remains a distinct automatic unregister
path. No watchdog event or elapsed time fabricates a CI timeout.

## Responses without GPT involvement

Persist sequenced status and terminal diagnostics in the independent
Netcup ledger even if no observer is attached. Report RUNNING,
CANCEL_REQUESTED, WORK_CANCELLED, BLOCKED_PRECHECK or INTERRUPTED and the
reason promptly via the authorized central status relay. A reviewed
observer/status publisher can surface them automatically in GitHub when
deployed; the currently available short explicit status request can retrieve
the durable result. No claim of push notification to an inactive GPT or of
continuous GPT polling. The watchdog must not wait for GitHub or GPT before
protecting the host. Preserve run, attempt, request and artifact identities.

## Deployment gate

templates/LEANER_WATCHDOG_POLICY.json records the policy.
ops/netcup-containers/candidate-v1/manager/watchdog_policy.py is a pure
decision-policy candidate only: it launches or kills no process, verifies
no actual cache and is not a trusted event collector. Its tests describe
fail-closed decisions. The independent manager must implement authenticated
preflight evidence collection, scheduler/process observation, persistent
sequenced cancellation, actual termination and reconciliation, result
mapping and status publication. Do not wire untrusted events directly into
privileged actions. Require Netcup fault-injection tests (warm cache reuse,
missing/incompatible cache, attempted rebuild, stale event, ambiguous
cleanup, normal type error) before enabling admission. No local Lean/Lake,
CI compilation, or evidence promotion is authorized.

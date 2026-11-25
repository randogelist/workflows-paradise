# SPINAL_CONTAINER_V1 / SPINAL_TRANSPORT_V1

## 1. Lifetime and minimal image

The independent Netcup session manager and the restricted central runner
infrastructure remain permanently available when deployed. A Leaner work
container is persistent for one exact reservation; replace or tear it down
only after matching safe release. A containerized GitHub runner is transport
infrastructure, not a Leaner or a compiler. All governed CI is executed in
workflows-paradise/main.

Use a lightweight Ubuntu 24.04-based candidate image (final selection
requires an exact base/image digest, package lock, platform and measured
compatibility). Pin the project Lean patch version, image, native ABI and
environment lock. Mount the verified toolchain and dependency binaries
read-only instead of installing them separately for every Leaner. At idle,
run only a lightweight reviewed supervisor/control agent; invoke Lean on
demand. No systemd, GUI, SSH server, GitHub runner or Docker daemon inside
the compiler container.

Minimal tooling: Lean, Lake, leanc; cc (GCC or reviewed compatible C compiler),
make, ar, ranlib, readelf, libc development headers as required; Python 3 for
the control agent; tar, gzip, sha256sum, git for controlled source metadata.
Use an exact OS package lock, no dependency installation/update during
ordinary work. C/native tooling is included in the proposed profile;
native outputs are required only where the authorized target needs them.
No public network, privileged execution or host credentials in a proof
workspace. Keep toolchain and shared dependency/frozen binary mounts
read-only. Apply CPU/RAM/PID/disk limits and isolate compiler processes
from the supervisor's control channel. Do not share signing keys or
unrestricted host files with compiler code.

Logical paths:
  /opt/lean/            exact verified read-only toolchain
  /opt/spinal/          reviewed read-only supervisor
  /cache/mathlib/       verified read-only dependency objects
  /cache/binaries/      verified read-only certified module closure
  /work/source/         exact source and authorized candidate overlay
  /work/build/          private candidate outputs
  /work/last-good/      recoverable checkpoint (host-preserved)
  /output/              private candidate binary output
  /control/             supervisor-only scoped channel/state

The host maintains persistent sessions, requests, results, caches, binaries
and receipts under an administrator-owned storage root. No worker may access
another lease's private workspace. Persist request identities, candidate
references and Last-Good across observer renewal and safe recovery.

## 2. GitHub Actions <-> Netcup <-> designated container

Preferred runner-to-manager transport: authenticated restricted Unix domain
socket /run/spinal/gateway.sock, mounted through a dedicated narrowly scoped
socket directory if the runner is Dockerized. Enforce OS peer permissions,
scoped application authorization and request validation; never mount the
Docker socket. Keep the gateway inaccessible from the public network.
The current gateway/relay source still uses authenticated host loopback
127.0.0.1:19434. That is an alternative only for independently verified
host-local transport; container loopback is not host loopback. Migration to
Unix socket and peer/lease authorization requires reviewed implementation.

The independent manager resolves the designated container from its durable
lease/session ledger, not from a caller-selected container ID. Requests bind
the exact worker ID, reservation ID, generation, controller, session, project
repository/branch, obligation, provider commit, request ID, exact source
commit/tree and overlay digest, environment/toolchain and reviewed plan.
Also bind the central control commit, workflow/run/attempt where applicable.
The existing spinal-work-request-v1 payload can be wrapped in a scoped
session transport; do not silently change its current strict gateway schema.
The manager verifies source/dependency pins and authorization independently.
Use immutable request IDs and payload hashes; identical retries are
idempotent, conflicting reuse is rejected. No arbitrary shell RPC.

Allowlisted logical operations:
  REGISTER / START_OR_ATTACH, SUBMIT, POLL, RESULT, HEALTH,
  FINALIZE, ABORT, RELEASE and RECONCILE_TIMEOUT.
These are the target vocabulary, not claims that all API routes exist.
The manager owns the durable queue and safely delivers each request to
the designated container through a private per-reservation channel.
Container control uses only its assigned channel; keep compiler subprocesses
from writing authenticated control state or accessing supervisor credentials.
Treat worker-reported outputs as candidates until the host verifies actual
execution identity, bytes, source and environment. The worker has no GitHub
credentials and no certification signing key.

## 3. Independent control and compiler loops

The lightweight supervisor must remain responsive while Lean is running.
Separate control and compiler execution (e.g. event loop plus supervised
child). The control loop receives immutable authorized work, handles exit,
reports heartbeat and request state, and returns diagnostics/terminal
results through the private channel. The compiler loop runs the reviewed
exact request and persists output/logs. The host independently captures
and validates execution and output identity. One outstanding compiler
request per reservation remains the default. Eight logical containers
share the resource budget (initial two heavy executions); do not equate
eight reserved slots with eight simultaneous heavy compilations.

A submission returns durable queue acceptance and request identity without
waiting for compilation. On terminal result, persist the exact response
and output hashes immediately, then notify the manager. Relay a bounded
matching diagnostic/result when accessible. No container restart is
required for each micro edit. Check and preserve the Last-Good workspace;
do not overwrite submitted source or duplicate unresolved requests.

## 4. Bidirectional heartbeat and soft five-minute cadence

The reporting cadence is 300 seconds (five minutes) by default and SOFT,
not a mandatory waiting period, deadline, lockstep barrier or guarantee.
Apply this default to:
  - container heartbeat/status reporting to the independent manager;
  - manager's collection of worker status and central relay polling;
  - central GitHub status reporting;
  - GPT polling of the exact request/session during authorized active work.

Allow earlier or later polls according to request complexity, available
diagnostics, micro-target progress, resource pressure and transport limits.
Internal control/dispatch must remain promptly responsive independently of
the reporting cadence: event-driven delivery where available, or short
bounded checks. A FINALIZE/ABORT or terminal completion does not wait for the
next five-minute boundary. Persist terminal results immediately and relay
them as soon as an authorized transport is available. No artificial sleep
or delay merely to meet the default. No guarantee of instant delivery to an
inactive GPT, nor continuous GPT polling between conversations.

Each status includes exact worker/session/reservation/generation, request
identity if applicable, manager-confirmed container identity, observer
epoch and monotonic status sequence, source/environment bindings as
applicable, time of observation, phase, request state, elapsed runtime and
exit mode. Heartbeat sequences are monotonic within an authorized container
epoch; restart/reattach must reconcile epochs before accepting newer state.
Retain durable results across duplicate or reordered observations. Reject
stale generation updates. Missing/late heartbeat is STALE or an explicit
transport obstruction; never infer a GitHub CI timeout, proof failure,
proof success, or authorization to free the slot from heartbeat age.
The independently verified CI timeout policy remains unchanged.

## 5. GitHub response surface

The central Actions observer/short relay retrieves matching status and
bounded results from Netcup and reports them in workflows-paradise. Prefer
one authorized updatable Check Run per session/observer epoch, anchored to
the central control commit and uniquely correlated to the exact lease,
run/attempt and session. The reviewed status publisher requires separately
scoped Checks write authorization (e.g. a dedicated approved GitHub App);
the existing read-only workflow token is not sufficient by itself. The
publisher must fence stale observers and keep secrets outside proof
containers, Git source and status payloads. Use bounded nonsecret summaries;
do not log credentials or unreviewed source content. A Check Run can report
in-progress/operational completion, but never certify proof closure.

If Check Run publication is unavailable, use the verified central status
relay: short explicit status requests with immutable bounded result artifacts
and recorded run IDs; observer logs may supplement them, but do not assume
the connector can fetch running logs live. Report missing status-publishing
capability as an obstruction rather than claiming regular delivery.
Status/heartbeat updates should not require new commits when the authorized
direct status channel is available. The existing immutable request mailbox
remains an explicit fallback if direct dispatch is unavailable.

Terminal result receipts and artifact references remain distinct from
mutable status. Persist matching source/request/output hashes and diagnostic
artifact identity; a status PASS cannot exceed the authenticated work-pass
evidence ceiling. Only the independent finalizer, fresh replay and complete
publication/indexing can certify a bridge. No check color or CI success
alone promotes evidence.

## 6. Packaging and exit

The durable authenticated exit control record uses NONE, FINALIZE or ABORT
with the existing sequence/lease checks. FINALIZE drains the worker and
requests a separate trusted exact-source Netcup finalizer. Package the
dependency-complete source and module closure using the existing
bundle.tar.gz/manifest/receipt contract. Include lib/lean/*.olean and
*.ilean and required import/runtime objects. If the target uses native
compilation, retain needed .c, .o, .a, .so and ABI/link dependency metadata
under native/ or the exact required module layout. Do not include arbitrary
unneeded files or physically truncate .olean files. Hash all declared
members and preserve the immutable authenticated inner bundle. The host
performs safe archive validation and independent signing; no worker
self-certifies.

Central CI uploads the quarantined candidate; the independent fresh Netcup
replay container retrieves that actual artifact under the exact environment.
Authenticate matching replay, publish unchanged inner bundle, index durable
evidence and safely release. ABORT or verified current-session CI timeout
fences the old generation, stops/reconciles work, preserves candidate and
Last-Good, records the assigned project branch and safely releases globally.
Unknown cleanup stays RELEASE_PENDING. See the existing session, timeout
and publication protocols. No local or GitHub-job Lean/Lake/kernel execution.

## 7. Deployment status

The container profile, polling policy and status fixture specify the target
contract; they are not live state or a built image. The Unix-socket adapter,
designated-container supervisor/manager, status publisher, session exit and
finalizer/replay paths need implementation, exact image/package pins and
Netcup runtime verification. No admission or proof evidence is promoted by
this specification. The user-selected polling setting is soft, and all
other safety, evidence and scope invariants remain in force.

## Autonomous execution supervision

See LEANER_WATCHDOG_PROTOCOL.md. Ordinary dependency builds are cache-only:
verify closure and compatible traces before launch. The independent Netcup
watchdog stops unauthorized rebuilds, provisioning or resource violations
without waiting for GPT polling. Persist and reconcile exact cancellation;
retain the lease and Last-Good. Unknown cleanup is INTERRUPTED. No CI
job cancellation substitutes for host termination or verified timeout.
No runtime deployment is implied by the policy.

## Compact API status

See LEANER_API_PROTOCOL.md. Default last 15 captured worker output lines
plus matching validation and execution identity. Filtered commit Check Run list and exact known check-ID match after
authorized publisher deployment, not routine full CI logs or
new runs. Larger diagnostics on demand; short result JSON fallback.
Existing gateway routes and evidence ceilings unchanged; runtime pending.

## Shared theorem registry (v1.7.2)

See THEOREM_REGISTRY_PROTOCOL.md. All Leaners share the proposed persistent
Netcup catalog and immutable verified object store. Reuse exact canonical
interfaces and dependency-complete compatible modules before new work.
Resolve scoped locks, verify actual artifacts and attach only authorized
read-only closure; no hidden premises, byte slicing, redefinition or
source fallback. Future read-only registry queries use the existing
native feed family, not new endpoints. The pure metadata resolver and
empty catalog do not constitute runtime deployment or mathematical supply.
Final certification, global resource limits, lane fencing and prior
provider pins remain unchanged.

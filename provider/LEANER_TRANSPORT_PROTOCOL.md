# Leaner work-request and polling contract

The normal microscopic work loop uses the authenticated work relay, not
the final publication pipeline. GPT prepares source; GitHub Actions
transports a scoped request; the independent persistent Netcup service
validates the lease and compiles; the relay retrieves state and diagnostics.

Preferred transport: explicit workflow_dispatch in workflows-paradise/main with an immutable request
or overlay reference. An authorized base commit plus exact content-hashed
source overlay need not create a Git commit for each micro edit.
If direct dispatch or overlay transport is not available, use the reviewed
explicit request-file mailbox/commit route, not implicit compilation on
ordinary source pushes. Never claim a dispatch occurred if the connector
cannot submit it. Finalization always pins a clean exact Git commit and
requires a separate authenticated final receipt before CI call.

Each request binds unique request ID, worker ID, reservation ID,
fencing generation, controller, repository, branch, obligation key,
base/source commit and tree, source/overlay digest, exact Lean toolchain,
Lake manifest/dependency lock, target modules, and audit surface. Store
request identity and results durably. Duplicate ID with same payload is
idempotent; differing payload is rejected. Validate the actual source
and dependency closure, not only request labels. No arbitrary shell
commands, secrets in Git, or source-executed relay scripts.

Netcup owns the durable queue and dependency scheduling, not a lossy
shared GitHub concurrency group. Isolated worker workspaces attach
shared immutable content-addressed caches. Serialize cache mutations
or use private staging plus atomic verified publication. No routine
lake update, dependency drift, or reinstallation for each request.
The service enforces CPU/RAM/disk limits, cancellation, timeout and
restart reconciliation, with request IDs and Last-Good preserved.
Parallel artifact verification/extraction is dependency-aware and
resource bounded; do not promise eight simultaneous heavy builds.

The GitHub relay collects exact designated-container status, heartbeat and
Netcup job diagnostics, and reports them centrally with a soft default cadence
of 300 seconds. GPT polls the exact GitHub run/request during active
interactions on the same adaptive default, earlier or later as useful,
using the up-to-three micro-target window. Terminal results are persisted
promptly and relayed when available; no artificial waiting.
A receipt or terminal state must match the submitted identity. Preserve
request/run IDs across turns; if a result is unavailable, report
obstruction and reconcile before retry. Do not imply continuous GPT
background polling. Netcup may continue running its own persistent job.

At bridge readiness request exact-source finalization through the
authorized final relay. CI call consumes that authenticated final pass:
checkout, retrieve, verify, unpack, repack outer envelope, quarantine
upload, independent clean Netcup container replay, final publication
and evidence index. Only matching unconditional closure triggers
automatic unregistration. GitHub jobs never invoke Lean/Lake/kernel
audits, directly or through child processes or containers. No local fallback.

This is a target contract. Existing single-worker endpoint code and
GitHub transport are not upgraded by publishing this file. Direct
workflow dispatch, overlay transport, lease enforcement and final/replay
adapters require operational verification.

## Central relay implementation candidate

The central provider now contains a restricted [Netcup control relay](../.github/workflows/netcup-control-relay.yml) and a prepared independent Netcup control-plane implementation in [ops/netcup-control](../ops/netcup-control/README.md). Explicit immutable mailbox events are the fallback for missing direct dispatch. The service uses eight logical slots, fenced leases and a persistent SQLite work queue; its shipped configuration disables admission until a reviewed backend is provisioned. Runner registration, host installation, compiler adapters and final/replay certification are not established by the repository update.

## Persistent session lifecycle

Each registered Leaner has one persistent isolated Netcup Docker work container bound to its exact lease, branch, bridge and environment lock. Registration explicitly starts or reattaches its branch-bound CI observation session through the independently managed Netcup service. Normal unregistration requests a durable authenticated FINALIZE exit, drains work, freezes the exact committed source, obtains the final pass, and hands off to binary publication and fresh-container replay. The slot remains reserved until matching indexed unconditional closure and confirmed safe release. Explicit `Lean unregister abort` preserves candidates and releases only after safe reconciliation. A confirmed current CI timeout automatically requests safe timeout unregistration; an ordinary cancellation or planned window expiry only detaches the observer. See [persistent session protocol](LEANER_SESSION_PROTOCOL.md).
The long observer never owns the compiler queue. Short work, status and exit requests use separate runner capacity. A scoped FINALIZE event authorizes the existing publication continuation after matching NETCUP_FINAL_PASS, not evidence promotion by itself.

A separate completion workflow reconciles confirmed current CI timeouts.
It must retain the slot if host cleanup or the assigned branch record cannot
be verified. See LEANER_TIMEOUT_PROTOCOL.md.

## Sole central control plane

Every governed request and observer run is issued in workflows-paradise/main. Project repositories and submodules are not CI launchers. Distinguish the central run/commit identity from the target repository/branch/source tree and exact adopted provider pin. All source retrieval and cross-repository state writes are independently scoped and authorized; artifacts are uploaded centrally. See CENTRAL_CI_PROTOCOL.md.

## Bidirectional worker transport

See [container transport and polling](LEANER_CONTAINER_TRANSPORT_PROTOCOL.md).
A separate container control loop reports heartbeat/state during active
compilation; the host owns routing, durable queue and authentication. The
preferred restricted Unix socket transport is a target, not a claim about the
existing loopback gateway. Five-minute polling is soft, not a hard clock,
compiler timeout, CI timeout or proof-evidence gate. Preserve responsiveness
for control and exit and do not require a new commit for each status update.

## Large source overlays

Use adaptive batch sizing as defined in LEANER_MICRO_PROTOCOL.md and
../templates/LEANER_SOURCE_BATCH_POLICY.json. No fixed source line-count
ceiling. Larger whole-file/multi-file changes remain within one exact lease,
bridge and immutable request. The existing gateway has a 1 MiB control JSON
limit and 20 explicit target-module limit; transport large code by reference
to an exact committed tree or reviewed immutable overlay, not oversized
inline JSON. ZIP amendment is copy-on-write: bind the previous source
inventory, exact lease/generation, explicit add/replace/delete operations,
member hashes and resulting inventory. Never mutate a submitted archive or
an in-flight workspace. Enforce verified archive/expanded/member/disk quotas,
safe paths and exact source reconciliation before compilation. Artifact
amendments create new immutable identities. ZIP overlay application and its
quotas are NOT deployed by this policy revision. No additional compiler
requests, cache relaxation or evidence promotion are authorized.

## Autonomous execution supervision

See LEANER_WATCHDOG_PROTOCOL.md. Ordinary dependency builds are cache-only:
verify closure and compatible traces before launch. The independent Netcup
watchdog stops unauthorized rebuilds, provisioning or resource violations
without waiting for GPT polling. Persist and reconcile exact cancellation;
retain the lease and Last-Good. Unknown cleanup is INTERRUPTED. No CI
job cancellation substitutes for host termination or verified timeout.
No runtime deployment is implied by the policy.


## Branch-bound Leaner job (v1.6.3)

The authenticated project branch is the scope junction, not a project-local CI runner or required micro-commit path. Preserve source inventory and durable candidate/diagnostic history across amendments. The central CI observer is bound to the designated Netcup session and lease; use its accessible logs or authenticated sequenced status snapshots. No promise of currently available live logs or commit-free overlay deployment. See LEANER_JOB_PROTOCOL.md.

## JSON source packets (v1.6.4)

See LEANER_CODE_PACKET_PROTOCOL.md. The primary source representation is
an immutable typed JSON code packet carrying explicit Lean file operations
and allowlisted CHECK/BUILD/NATIVE. The old gateway work request schema is
unchanged; use a separately verified overlay reference, not new inline
fields. The independent host stages atomically, validates actual source
and command scope, and returns sequenced diagnostics. No deployment
claim or shell RPC. One outstanding request may contain an internal
reviewed dependency DAG; see LEANER_PARALLEL_BUILD_PROTOCOL.md.

## Compact API status

See LEANER_API_PROTOCOL.md. Default last 15 captured worker output lines
plus matching validation and execution identity. Filtered commit Check Run list and exact known check-ID match after
authorized publisher deployment, not routine full CI logs or
new runs. Larger diagnostics on demand; short result JSON fallback.
Existing gateway routes and evidence ceilings unchanged; runtime pending.

## Native transport extension (v1.7.0)

See LEANER_NATIVE_API_PROTOCOL.md. All actual CI remains central, but
microscopic native feed/status may bypass CI only after explicit adoption,
authenticated client and runtime verification. Existing GitHub-bound
sessions remain pinned and unchanged. Native smoke-only candidate does
not reserve or compile. No independent duplicate queue, implicit fallback
or change to final artifact publication/replay requirements.

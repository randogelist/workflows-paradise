# Central CI orchestration

**Profile scope (v1.8.0):** For newly explicitly adopted native sessions, [COMPILE_ONCE_PROTOCOL.md](COMPILE_ONCE_PROTOCOL.md) is authoritative for certification, publication, observation and release. Earlier CI job, repeated rebuild and replay requirements apply only to legacy pinned CI profiles. All shared source, dependency, scope, proof-audit and safety requirements remain in force. No automatic migration.


## Authority and topology

The only governed CI orchestration repository is
randogelist/workflows-paradise, branch main. All Leaner session/exit,
short work requests, finalization/publication, replay coordination and
timeout reconciliation runs execute here. Downstream mathematical
repositories, branches and submodules are source and evidence consumers,
not separate CI control planes. Do not install or invoke their local
Leaner workflows under this version. Static non-governed project automation
is outside this rule; do not silently disable unrelated workflows.

Two identities must never be confused:
- Control: workflows-paradise/main, exact control commit, reviewed workflow,
  run ID and attempt; central artifact repository and artifact ID/digest.
- Source: authorized mathematical repository, assigned branch, exact source
  commit/tree, exact adopted provider pin, bridge/type and environment lock.

A current control revision must explicitly support the project's adopted
provider protocol. Validate the exact pin and source before admitting work;
never silently upgrade the project or reclassify historical evidence.
A legacy project is migrated only by explicit adoption and reconciliation
of old jobs/leases; avoid simultaneous legacy and central execution.
No downstream workflows are removed or disabled by this provider commit.

## Netcup execution

Register restricted self-hosted runner agents only with the central provider,
using distinct spinal-session (long observation) and spinal-relay (short
control, publication, timeout/finish) capacity. Runner agents may themselves
be containerized, but are not the Leaner work containers. No runner receives
root, unrestricted Docker socket, host compiler credentials or compiler
execution capability. An administrator-reviewed transport may reach the
independent Netcup service via restricted authenticated local network/socket.
The existing loopback-only gateway needs an explicitly reviewed relay path
if a runner is containerized; do not expose it publicly. Hostname checks are
defense in depth, not proof of authenticated host identity.

The independent Netcup service alone provisions/stops one persistent isolated
Docker work container per exact registered reservation, pins image/toolchain
and dependencies, controls compiler scheduling and preserves Last-Good.
Only that service runs Lean/Lake/kernel checks. Shared immutable dependency
and binary caches, private outputs and resource limits remain mandatory.
Eight logical slots; two concurrent heavy work requests remain the conservative
default until measured. Do not confuse long-running CI job capacity with
compiler slots; keep spare independent short-control capacity.

## Central request and publication lifecycle

1. Authorize a distinct B-Tier bridge and exact project branch; read global
   occupation and patch notes, reserve under existing fencing/CAS rules.
2. Record the immutable central session event under
   ops/netcup-control/session-events/EVENT_ID.json. Explicit push of one new
   event or manual workflow_dispatch of its ID starts the central observer.
   The independently managed service verifies the event/lease, starts or
   attaches the exact container, and reports readiness. Renewals use a new
   authorized event with matching session/lease, not new proof ownership.
3. Submit explicit central mailbox or dispatch requests to the work relay.
   Retain exact work identity; poll central run/results and use up to three
   preparation targets. No ordinary source push compiles.
4. Send authenticated durable exit event via the central exit workflow.
   FINALIZE drains the session and requests the exact final pass; ABORT
   preserves candidates and reconciles safe release without certification.
   Current verified CI timeout automatically aborts/reconciles; planned
   observer-window expiration and ordinary cancellation remain detach-only.
5. The central session observer hands off to the central reusable
   publication workflow once exact final receipt exists. A standalone
   authorized CI call can use the same central workflow. The reviewed adapter
   retrieves the exact mathematical source as inert data using narrowly
   scoped project access. No source-controlled scripts execute in CI.
6. Upload candidate artifact in workflows-paradise; replay that actual
   artifact in a fresh independent Netcup container under exact environment,
   type, transitive axiom and kernel replay rules. Publish unchanged inner
   bundle with authenticated receipts in workflows-paradise. Index central
   artifact repository/run/id/digests and exact mathematical source in
   project/global binary indices; retain a verified durable mirror.
7. On matching indexed unconditional closure, or safely reconciled abort/
   timeout, update the exact assigned project branch and global registry
   through scoped authorized non-force CAS. Preserve proof source, goal,
   provider pin and evidence. No free slot until prior generation is fenced
   and branch reconciliation is confirmed.

## Installed workflow entry points

- netcup-control-relay.yml: existing health/lease/work/status mailbox relay.
- spinal-leaner-session.yml: long observer, central publication handoff, finish.
- spinal-leaner-exit.yml: explicit immutable exit event relay.
- spinal-publication.yml: central candidate upload, replay, final upload/index.
- spinal-leaner-timeout.yml: separate completion-triggered reconciliation.

All installed under .github/workflows/ in the provider. templates/ci files
mirror the central workflow definitions for reference, not downstream
installation. All operations are explicit and tied to an authorized project
and branch. The central repository GITHUB_TOKEN cannot be assumed to read or
write private downstream repositories. Administrator-provisioned least-
privilege credentials and allowlists belong to the reviewed independent
service/adapter outside Git, not to proof source or workflow inputs. Scope
writes to the assigned control/evidence files, validate parent and preserve
other changes. No cross-project runner access or arbitrary shell RPC.

## Runtime deployment gate

The central YAML files are installed in source, not an operational claim.
Existing v1.3.1 gateway supports only health/lease/work/status; persistent
session/exit manager, scoped dispatcher/writer, finalizer and replay adapters
require implementation, reviewed installation and live tests. Central
session-relay and ci-relay contracts are not supplied by the YAML. Keep
admission disabled; verify runner access/labels, resource limits, event
authorization, timeout recovery and exact artifact replay before any
A-Tier accessibility or certification claim. No local fallback.

## Container transport and periodic responses

The central runner relays over an authenticated restricted gateway to the
independent Netcup manager, which routes to the exact assigned container.
The container has a separate responsive control/heartbeat loop and compiler
loop. Central Actions report status to GitHub with a soft 300-second cadence,
with prompt terminal events. GPT follows the adaptive default only during
active work or separately authorized automation. No artificial waiting.
An authorized Check Run writer is a proposed status surface; do not assume
read-only workflow tokens can write Checks or that running job logs can be
retrieved live. See LEANER_CONTAINER_TRANSPORT_PROTOCOL.md.

## Native transport extension (v1.7.0)

See LEANER_NATIVE_API_PROTOCOL.md. All actual CI remains central, but
microscopic native feed/status may bypass CI only after explicit adoption,
authenticated client and runtime verification. Existing GitHub-bound
sessions remain pinned and unchanged. Native smoke-only candidate does
not reserve or compile. No independent duplicate queue, implicit fallback
or change to final artifact publication/replay requirements.

## Native delivery (v1.7.3)

For explicitly adopted native sessions, ordinary feed/status/library load bypasses CI. Central matching CI observers/checks provide user visibility into each of the eight logical lanes, with no compiler ownership or unnecessary long-running job per unregistered slot. Netcup owns the native COMMIT proof-source export to the assigned project branch, then uses the existing central certification pipeline. Display-only status must not be treated as a session timeout. Existing pinned CI paths are unchanged.
See LEANER_NATIVE_COMMIT_PROTOCOL.md. Runtime implementation remains pending.

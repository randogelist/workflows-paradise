# Central Netcup control deployment — stage 1

This provider includes executable infrastructure candidates, not a Lean
project. The central Actions relay is installed on main, but no host service,
runner or compiler capacity is established by the Git commit.

## Role separation

- GitHub: one explicit immutable mailbox event or manual dispatch, transport
  via a restricted self-hosted runner labelled spinal-relay, record result.
  No direct/child Lean/Lake, service installation, privileged Docker, or
  kernel audit. No routine source push compiles.
- Netcup: independently installed control service on loopback port 19434,
  durable SQLite leases and work queue, exact live GitHub reservation checks,
  and an administrator-reviewed adapter to isolated persistent worker lanes.
- Finalization/replay: separate trusted service not implemented by this
  first control-plane increment. Do not call CI publication or promote
  evidence merely because this relay returns successfully.

## Administrator bootstrap

The owner must register a dedicated repository-scoped self-hosted Linux x64
runner for workflows-paradise through GitHub Settings -> Actions -> Runners,
with label spinal-relay and a dedicated non-root account. Do not repurpose
a runner with root access, docker-group access or untrusted repository jobs.
Restrict workflow modification and runner access to trusted administrators.
The existing RH-Spine runner is evidence of connectivity for that repository,
not evidence that this repository has a runner.

On the authorized Netcup host, using a reviewed checkout of this exact
provider revision, an administrator may run:

    sudo bash ops/netcup-control/install-control.sh SPINAL_RUNNER_USER [READ_TOKEN_FILE]

Replace SPINAL_RUNNER_USER with the actual dedicated runner account.
The optional file contains an administrator-provisioned read-only GitHub
credential scoped to provider contents. Never put this credential or the
relay token in Git, Actions inputs, artifacts, or chat. An omitted credential
keeps registry admission blocked. The installer configures only the
independent control service and its loopback authenticated relay; it does
not start Lean or provision compiler caches. Restart the runner service
after group membership changes. Do not run the installer as an Actions job.

The shipped configuration has admission_enabled=false and no allowed
repositories or backend adapter. It intentionally cannot claim a usable
Leaner. The reviewed backend must independently implement and verify
probe, acquire, release and work operations with exact lease fencing,
source/plan/environment pins, immutable caches and isolated execution.
A new administrator-approved deployment and tests are required before
enabling admission. The default two concurrent work executions are a
conservative initial resource cap, separate from eight logical leases;
increase only with measured RAM/CPU and backend limits. Queued requests
persist; interrupted executions block reassignment until reconciled.

## Event transport

Add exactly one immutable file ops/netcup-control/mailbox/EVENT_ID.json in
a dedicated explicit request commit on main, or dispatch the workflow
manually with the existing event ID. This is the reviewed mailbox fallback
when the GitHub connector cannot dispatch Actions directly. The relay
returns the request ID immediately; separate work-status events retrieve
the exact result. No shared GitHub concurrency group is the compiler queue.
The Netcup service owns that queue. No background GPT polling is implied.

The event format is in templates/NETCUP_CONTROL_EVENT.json. Health is
infrastructure evidence only. A successful health call may report all
eight backend slots unverified. Never equate controller reachability,
transport success, or queue acceptance with A-Tier admission or proof.

Lease objects stored in workers/OCCUPATION.json use the exact keys of
templates/LEANER_LEASE.json; registry state transitions and README/history
updates remain atomic under LEANER_POOL_PROTOCOL.md. The service
independently reads current provider main and compares that exact lease.
A shared transport token is not a GPT identity; only trusted operators
and reviewed workflows may possess it. Backend acquisition/release must
be idempotent and fence generations. Never retry ambiguous operations
as new reservations or free an interrupted worker.

Work requests use templates/LEANER_WORK_REQUEST.json. The adapter must
independently validate their immutable source and plan references. Overlay
retrieval is an optional backend capability, not enabled by this code.
This gateway returns work-level results only; it has no finalization,
replay or binary-certification operation. The existing publication
template remains separate and blocked pending its trusted ci-relay adapter.

## Review status

Prepared implementation, source review only; the readiness CI includes Python AST and configuration checks. No service, worker
backend, runner, lease, compiler execution or publication is verified by
these files. See the explicit readiness probe artifact and host checks.

Work-status events carry both the exact request_id and the full matching
lease object. The controller denies status retrieval under a different
reservation. Historical post-release evidence must be obtained from the
recorded run/artifact, not a newly claimed lease. The SQLite local lease
phase fences submissions during acquisition and release.

## Persistent session target contract (v1.4.0)

The next runtime layer is defined in ../../provider/LEANER_SESSION_PROTOCOL.md.
This existing controller does not yet implement persistent container session
start/reattach, durable exit flags, finalization or session-relay operations.
Do not enable admission from YAML alone. The renewable observer uses separate
runner capacity from short control/publication jobs. All compiler execution
and container management remain in the independent Netcup service, not in
GitHub job processes or their children.

## Timeout release extension (v1.4.1)

A confirmed current session timeout initiates safe abort, candidate retention,
assigned project branch reconciliation and global unregister. The existing
controller does not implement this reconciler or the required scoped GitHub
writer; do not mark workers available on timeout without verified fencing.
See ../../provider/LEANER_TIMEOUT_PROTOCOL.md.

## Central orchestration (v1.5.0)

All governed runner agents belong exclusively to workflows-paradise. The
session, exit, publication and timeout workflows are installed centrally;
project branches and submodules supply source and evidence, not local CI.
If runner agents are Dockerized, their restricted authenticated connection
must reach the independent host service; a container's loopback is not the
host loopback. Do not publish the host gateway port or grant Docker/root
access. Separate runner-agent containers from Leaner compiler containers.
The existing loopback gateway and relay require reviewed connectivity and
runtime validation for containerized runner agents. The session-relay and
ci-relay adapters must enforce the new distinct control/project identities,
exact central event authorization and compatible provider pin. No host
installation or compiler capacity is asserted here.

## Lightweight container transport and polling (v1.6.0)

Target design: permanent independent manager, one lightweight isolated persistent
compiler container per reservation, read-only shared toolchain/dependency
cache, private candidate output and minimal C/Lean packaging tools. The
preferred runner gateway is a restricted authenticated Unix socket at
/run/spinal/gateway.sock; existing gateway.py and relay-client.py still use
host loopback 19434. Do not assume socket migration has occurred.
The worker control/heartbeat loop must remain responsive during compilation.
Report container/Netcup/GitHub status and adapt GPT polling to a soft default
of 300 seconds. Terminal results and exit control are prompt, not delayed
until a reporting boundary. A separately authorized Check Run publisher or
verified status relay is required; current read-only Actions tokens do not
supply Checks write authority. Session adapter flags --poll-default-seconds
300 --poll-policy soft are a target interface, not implemented by the current
gateway. The uninstantiated profile and status templates are not live state.
See ../../provider/LEANER_CONTAINER_TRANSPORT_PROTOCOL.md. Keep admission
disabled until reviewed runtime implementation and Netcup verification.

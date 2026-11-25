# Global Leaner pool protocol

**v1.13.0 extension:** [LEANER_BRANCH_UNCONDITIONAL_FLAG.md](LEANER_BRANCH_UNCONDITIONAL_FLAG.md) adds the mandatory authenticated branch flag readback before terminal closure/release and the GPT worker signal for newly explicitly adopted v1.13 native jobs. Prior exact pins unchanged.

**Profile scope (v1.8.0):** For newly explicitly adopted native sessions, [COMPILE_ONCE_PROTOCOL.md](COMPILE_ONCE_PROTOCOL.md) is authoritative for certification, publication, observation and release. Earlier CI job, repeated rebuild and replay requirements apply only to legacy pinned CI profiles. All shared source, dependency, scope, proof-audit and safety requirements remain in force. No automatic migration.


## Scope and capacity

Eight exclusive logical slots, Leaner_01 through Leaner_08, serve all
governed repositories. The independent Netcup service alone owns compiler
execution. A Leaner is one GPT-controlled reservation on an isolated
Netcup workspace, not a GitHub runner label and not an automatically
spawned GPT. Up to eight simultaneous reservations are intended. The
service must enforce a global CPU, RAM, disk and Lake process budget;
eight reservations do not guarantee eight concurrent heavy compilations.

The live register is workers/OCCUPATION.json at workflows-paradise/main.
README.md's delimited occupation table is a generated view of that same
revision. The initial register has eight UNREGISTERED slots and backend
availability UNVERIFIED. It establishes neither free accessible compilers
nor deployed workers.

## Commands and exact ownership

Lean register reads live patch notes, the exact occupation revision,
the active project's pin, and an authorized B-Tier chain and MESO bridge.
Look up compatible certified artifacts first. If one is available, reuse
it rather than reserve duplicate proof work. Check all active obligation
keys globally before claiming a slot. The session must have a stable,
recoverable nonsecret controller ID. Do not invent an authenticated
session ID. If the required ID, registry, or backend lease is unavailable,
report an obstruction; do not claim successful registration.

The registry mutation and README view must commit together, directly to
main with a non-force compare-and-swap against the exact parent. Retry
only after rereading and reevaluating conflicts. Do not overwrite other
workers' reservations or unrelated provider/patch-note changes. Operational
updates do not increment provider VERSION or change downstream pins.
Retain an append-only event history as part of the same atomic commit.

To prevent cross-system races, use a durable reservation state machine:
UNREGISTERED -> RESERVED_PENDING -> REGISTERED -> RELEASE_PENDING ->
UNREGISTERED. A pending reservation holds the slot and obligation key
but authorizes no compiler work. The independent Netcup service must
issue and verify the matching exclusive lease/fencing generation and
persistent container/session readiness before REGISTERED is recorded. Confirm the service lease and registry state
before each request; credentials remain outside Git. Every request,
result, cancel and release is bound to the reservation ID, generation,
controller ID, project, branch and exact obligation. Reconcile ambiguous
outcomes idempotently. A stale generation may not write or publish.
Expiry or a crash is not automatic permission to reuse a worker: first
fence the old lease, terminate or account for its jobs, preserve Last-Good
and reconcile the registry. Failure to confirm release leaves
RELEASE_PENDING and prevents reassignment.

Lean status is read-only. Report actual observed reservations and
backend accessibility separately, plus the observed registry commit.
All occupied by others gives A-Tier unaccessible / ALL_LEANERS_OCCUPIED.
Unknown capacity, unavailable service, or no authenticated lease is a
distinct obstruction. An existing valid own reservation is usable even
when all other slots are occupied.

Lean unregister affects only the caller's reservation or an explicitly
authorized administrative release. Normally it requests authenticated FINALIZE,
retains the slot during draining and certification, and releases only after
matching indexed unconditional closure. An already-certified exact bridge
can proceed directly to safe release. Lean unregister abort is an explicit
alternative preserving candidates and requiring confirmed safe abort without
proof promotion. Reconcile jobs and container state, fence and release the
matching service lease, record history, then atomically clear ownership.
A failed release remains pending, not free. Identical retries are idempotent.
A verified current session CI timeout initiates automatic timeout-abort and
safe unregistration, including a record on the assigned bridge branch.
Cancellation without verified timeout and planned observer-window expiry do not.
See LEANER_SESSION_PROTOCOL.md and LEANER_TIMEOUT_PROTOCOL.md.

## Bridge completion

A worker owns exactly one authorized MESO bridge and chooses up to three
micro preparation targets from the B-Tier derivation. Default one
outstanding compiler request per reservation. Check notes before work.

Only when the exact final receipt, published artifact, authenticated
clean-container replay, exact type, allowed transitive axioms, canonical
interfaces and no unresolved premise satisfy FROZEN_UNCONDITIONAL,
record the matching binary in the project/global index. The binary must
have a verified retained location under the publication policy.
Emit the existing green BRIDGE-CLOSED signal and automatically initiate
unregistration for the matching reservation only. The evidence record
is durable and does not depend on releasing the worker. Report any
release failure as RELEASE_PENDING; never claim it free. A failed or
pending proof verification retains the candidate and reservation.
All bridges frozen does not seal a Spine.

The registry files establish the data contract and an initial state.
The Netcup lease API, enforcement, parallel workers, dispatch and release
adapter must be implemented and tested before claiming live operation.

## Prepared control-plane implementation

The lease and request templates and independent Netcup control-plane candidate are in ../ops/netcup-control/. The initial disabled configuration preserves the existing UNVERIFIED occupation state. Actual backend lease issuance remains a prerequisite.

## Central CI ownership

All session/control/exit/publication/timeout runs occur in workflows-paradise/main. Leases still identify the actual mathematical repository and assigned branch. No project-local governed CI or runner registration. Require central runtime compatibility with the exact adopted pin and scoped source/branch access. The independent Netcup manager controls containers; central runner agents are transport-only. See CENTRAL_CI_PROTOCOL.md.


## Branch-bound Leaner job (v1.6.3)

The Leaner job is defined in LEANER_JOB_PROTOCOL.md: exact source/destination interfaces, mapped B-Tier manuscript, one directional bridge and authenticated branch junction. New job completion under v1.6.3 additionally requires a matching authenticated separate clean source rebuild on Netcup, as well as original artifact replay, exact unconditional audit and durable indexing. A closure candidate exit request does not release the reservation.


## JSON and clean parallel bridge extension (v1.6.4)

Under the new job protocol use typed JSON source packets and reviewed
internal dependency-DAG scheduling within the same assigned bridge and
lease. Require original A replay, separate clean source rebuild, own final
receipt and independent replay of clean B, and unchanged final B publication
with complete lineage before job closure. Prior v1.6.3 gate is refined,
not retroactively changed. Timing metadata and 30-second source views
are scheduling hints only. No runtime deployment or evidence promotion.
See LEANER_CODE_PACKET_PROTOCOL.md and LEANER_PARALLEL_BUILD_PROTOCOL.md.

## Native lane multiplexing (v1.7.1)

See LEANER_NATIVE_LANES_PROTOCOL.md. One frontend maps lane NN to the
existing Leaner_NN slot, for 01..08. The v2 transport smoke has distinct
lane keys and isolated namespaces. The real manager/lease/container
adapter, HTTPS and authenticated external client are not verified.
Global resource limits, registry ownership, legacy pins and final
publication rules unchanged. No automatic v1 smoke credential migration.

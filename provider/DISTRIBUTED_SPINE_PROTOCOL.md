# Distributed Spine, repository ingestion and binary reuse

**Profile scope (v1.8.0):** For newly explicitly adopted native sessions, [COMPILE_ONCE_PROTOCOL.md](COMPILE_ONCE_PROTOCOL.md) is authoritative for certification, publication, observation and release. Earlier CI job, repeated rebuild and replay requirements apply only to legacy pinned CI profiles. All shared source, dependency, scope, proof-audit and safety requirements remain in force. No automatic migration.


## Ingest upstream repositories

A top-level governed proof repository may use N Git submodules. Choose
upstream main (or the explicitly selected default/ref), resolve the exact
commit before checkout, and record URL, commit, Git tree, license and
provenance, Lean toolchain, Lake manifest, platform and dependency pins.
Use exact gitlinks; no floating dependency updates. Original upstream
repositories remain unmodified. Missing access, licensing uncertainty,
or incompatible toolchain is an explicit obstruction to redistribution
or composition as applicable. Ingestion does not confer certification.

Suggested downstream layout:
  submodules/            exact upstream gitlinks
  Interfaces/            top-level canonical root and edge interfaces
  Bridges/               local exact implication wrappers/proofs
  Spines/                conditional and final composition modules
  Registry/              root, edge, bridge, binary and assignment indices
  WORKFLOW_PROVIDER.json exact provider pin; all governed CI stays central

Observers perform static evidence indexing and B-Tier route discovery.
Identify independently useful roots, intermediate interfaces and
directed implication/equivalence theorems. A dependency edge between
declarations is not by itself a logical implication. Record source,
declaration and exact type, endpoint versions, premises, dependency
closure, axiom and evidence references. Separate proposed identities,
unconditional endpoint proofs, conditional theorems, and unconditional
implications. Do not promote external claims without matching evidence.

## Binary fragments and locks

A truncated binary means a dependency-complete subset of compiled
modules, never byte slicing or editing a .olean. Use the native Lake
artifact/cache facilities when compatible; keep all necessary module
artifacts and source/provenance required for audit. For declaration-level
extraction, prepare a smaller module only as a new candidate and verify
it independently on Netcup. Module dependencies and theorem dependencies
are separately indexed. Use explicit adapters for nonidentical endpoint
families or incompatible interfaces; do not replace names or axioms
silently. Exact Lean patch version, dependency revisions, interface
hashes, module names/layout and platform must match.

Resolve a content-addressed Spine lock from exact binary digests,
receipts and environment. Retrieve and verify artifacts, safely unpack
independent modules in parallel into isolated staging, check module
path/hash conflicts, atomically install verified immutable objects and
attach compatible shared caches. Netcup builds only missing modules or
the new composition wrapper; no source fallback on a failed binary
replay. A mismatch blocks composition. Artifacts may be held in Netcup's
persistent object store, GitHub Actions or a verified durable mirror.
Do not assume an expiring GitHub artifact is permanently available.
A sealed root-to-root implication may itself be indexed as a reusable
macro-bridge with its exact dependencies and evidence.

## Decomposition and assignments

MACRO is the user-defined project goal. Only CHANGE changes it.
Design a top-level conditional Spine on the canonical interfaces:
  E_0 -> E_1 -> ... -> E_n
Record the B-Tier derivation, explicit premises, first obstruction,
exact signatures, and dependency DAG. A conditional compilation under
explicit hypotheses does not discharge those hypotheses. No advancing
past unresolved derivation edges as if proved.

MESO is one user-authorized unresolved bridge per Leaner. Recover the
compatible certified supply before assigning work. Use a global
directional obligation key based on canonical source/destination
versions, exact signature and explicit premise contract, not merely
project-local branch or theorem names. Same key cannot have two active
reservations. Equivalent-looking but nonidentical interfaces require
a checked adapter; separate environment migration is an explicit
distinct technical task, not redundant mathematical proof work.
Independently provable implications may proceed concurrently even if
their source propositions have not been established. Real module and
lemma dependencies impose DAG scheduling. If more than eight bridges
are open, allocate up to eight distinct eligible obligations and leave
the others unassigned. Reassign only by explicit authority after
safe release. No automatic agent creation.

MICRO is chosen autonomously by the assigned GPT within MESO. Retain
the B-Tier chain and up to three preparation targets while one explicit
immutable compilation request is pending. Poll and reconcile exact
results between preparations as defined in LEANER_MICRO_PROTOCOL.md.

Once all required bridges have matching frozen packages, assemble the
top-level Spine against their exact locked revisions and audit the
root on Netcup. Only integrated exact-type and axiom audits with
matching published seal evidence establish SPINE_SEALED. If the root
is an implication A -> Z, do not claim Z without an established A.

The project ingestion manifest and index/lock templates are empty
starting points; no upstream has been ingested or proof supplied by
the provider itself.

## Central execution plane

All upstream submodules and parent project branches are source/evidence surfaces only for governed Leaner work. Registration, compiler requests, session exit, artifact replay/publication and timeout release use workflows-paradise/main. Do not copy central workflows to submodules or parent projects. The central artifact location is distinct from each project's exact source provenance. See CENTRAL_CI_PROTOCOL.md.


## Branch-bound Leaner job (v1.6.3)

A Leaner job formalizes one mapped directional bridge between exact canonical interfaces. Its successful output is a dependency-complete frozen binary bridge, not proof of either endpoint in isolation or an integrated Spine seal. See LEANER_JOB_PROTOCOL.md. Under v1.6.3 closure requires separate fresh source rebuild and actual binary/kernel replay evidence.


## JSON and clean parallel bridge extension (v1.6.4)

Under the new job protocol use typed JSON source packets and reviewed
internal dependency-DAG scheduling within the same assigned bridge and
lease. Require original A replay, separate clean source rebuild, own final
receipt and independent replay of clean B, and unchanged final B publication
with complete lineage before job closure. Prior v1.6.3 gate is refined,
not retroactively changed. Timing metadata and 30-second source views
are scheduling hints only. No runtime deployment or evidence promotion.
See LEANER_CODE_PACKET_PROTOCOL.md and LEANER_PARALLEL_BUILD_PROTOCOL.md.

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

## Native delivery (v1.7.3)

The user authorizes Spine and bridge architecture at project instantiation, including exact canonical interfaces and proof destinations. The Leaner supplies only the assigned minimal complete Lean proof payload and does not create extra structure or redefine canonical spaces. Native LOAD_THEOREM and COMMIT use the shared supply and trusted Netcup exporter. Reuse exact dependencies, preserve user-owned structure and all existing finalization and seal requirements.
See LEANER_NATIVE_COMMIT_PROTOCOL.md. Runtime implementation remains pending.

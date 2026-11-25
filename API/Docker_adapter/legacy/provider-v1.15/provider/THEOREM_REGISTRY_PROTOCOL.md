# SPINAL_THEOREM_REGISTRY_V1

**v1.12.0 extension:** [LEANER_IDENTITY_FINALIZATION.md](LEANER_IDENTITY_FINALIZATION.md) specifies the Mathlib-free closing evidence and atomic library admission for new explicitly adopted native sessions. Existing exact pins and five-route v5 API remain unchanged.

**v1.11.0 scope override:** [LEANER_BINARY_LIBRARY_PROTOCOL.md](LEANER_BINARY_LIBRARY_PROTOCOL.md) controls new explicitly adopted native sessions: five routes including SUPPLY_IDENTITY, exact Mathlib-free foundation, library lock and epoch. Prior exact pins remain unchanged.

**Profile scope (v1.8.0):** For newly explicitly adopted native sessions, [COMPILE_ONCE_PROTOCOL.md](COMPILE_ONCE_PROTOCOL.md) is authoritative for certification, publication, observation and release. Earlier CI job, repeated rebuild and replay requirements apply only to legacy pinned CI profiles. All shared source, dependency, scope, proof-audit and safety requirements remain in force. No automatic migration.


## Shared persistent mathematical supply

The independent Netcup manager maintains one persistent, indexed,
content-addressed mathematical supply store for the eight existing
Leaner slots. It is not a ninth worker, another lease allocator, a new
axiom authority or a competing publication protocol. Store certified
packages once per exact digest; attach only the authorized resolved
dependency closure read-only to each isolated work container. Candidate
outputs and private projects remain separate. The store lives on the
authorized Netcup server, not a GPT-local Lean environment.

The registry indexes:
- canonical definitions, structures, function spaces, operators and
  endpoint interfaces (definitions are not theorem proofs);
- exact named lemmas, identities, endpoint theorems, directed bridges,
  equivalences, adapters and sealed composition modules;
- dependency-complete compiled module packages, exact environment and
  native compatibility, source provenance, allowed axiom audits,
  authenticated receipts, published binary references and build profiles.

A declaration-level index is a discovery surface. The reusable binary
unit is an intact compiled module or a dependency-complete set of modules
against an exact verified foundation lock. Never byte-slice, concatenate,
rewrite or extract a theorem from an .olean as if the result were an
independent compiled module. Smaller independently verified packages may
be produced by a reviewed source cutout/refactor and full certification.

## Proposed storage and catalog

Administrator-controlled persistent root (proposal):
  /var/lib/spinal-theorem-registry/
    catalog/                authenticated immutable catalog snapshots
    objects/sha256/         immutable certified package bytes
    materialized/           verified dependency-complete module trees
    quarantine/             untrusted or incomplete candidate artifacts
    profiles/               hash-bound timing/partition metadata

Use a trusted SQLite or equivalent indexed service for lookup and
transactional publication, with immutable exported catalog revisions,
content hashes and durable provenance. Index stable declaration ID,
canonical interface ID/version, exact qualified Lean name, module,
exact elaborated type and its reviewed encoding/hash, tags/aliases,
package digest, theorem and module dependencies, source commit/tree,
compatibility and certification evidence. Type text, tags and similarity
are discovery hints, not equivalence proofs. Resolve the exact canonical
interface rather than inventing another function space with a similar
name. A different definition/version requires an explicit verified
adapter; no silent name substitution, import shadow or definitional
equality assumption. A named interface may have several distinct builds.

Record a reusable foundation/environment compatibility key verified
from the exact Lean patch version, compiler build, immutable external
dependency versions and objects, canonical interface ABI, options,
native platform/ABI and package layout. Distinguish this from the
consumer project's source-specific environment lock: reuse across
projects is permitted only when the shared compatibility facts match
and the consumer's actual lock is independently reconciled. Exact
version strings alone do not prove compatibility. Keep incompatible
build variants separate, never recompile dependencies implicitly.

Catalog entries distinguish CANONICAL_DEFINITION (an audited definition,
not a proof), UNCONDITIONAL_THEOREM (exact universally quantified
statement within approved foundation), and UNCONDITIONAL_BRIDGE
(exact implication or equivalence with no additional unresolved
premise). An implication E_i -> E_j does not prove E_j in isolation;
ordinary explicit assumptions in the exact theorem type stay visible.
A theorem relying on unapproved axioms, unresolved project premises,
sorry or unverifiable evidence remains CONDITIONAL_CANDIDATE/UNKNOWN
outside the selectable certified supply. Definitions and their
dependencies must also satisfy the reviewed axiom/trust policy.

## Ingestion and indexing

Discover source and existing evidence from authorized project branches,
published artifacts and existing host caches. Search names, theorem types,
source declarations, module dependencies and B-Tier manuscript terms.
Do not infer certification from a source file, old PASS label, imported
binary or existence in a cache. For historical objects preserve the
recorded provider pin and evidence class; verify all required provenance,
actual package and member hashes, accepted axiom policy, compatibility,
and whatever final/replay/clean rebuild evidence is required by the
applicable certification and consuming policy. Unknown is quarantine,
not automatic promotion. Existing evidence is not silently rewritten.

For newly adopted native bridges require COMPILE_ONCE_PROTOCOL.md:
one authoritative exact source build, initial serialized proof and
axiom audit, authenticated final receipt, immutable direct publication
with verified readback and durable index. Legacy pinned bridges retain
their A/rebuild/B evidence contract.
The trusted importer authenticates receipts, validates the source and
dependency closure, license/access scope and actual archive bytes.
Safe bounded extraction, reject unsafe members and conflicts, install
immutable objects atomically, then publish an authenticated catalog
snapshot and record durable location. New definitions may be indexed
only after an analogous explicit profile-specific exact-source certification
for their declaration kind; do not label them proved theorems.
A registry entry does not independently establish bridge closure or
authorize its Leaner release. Use existing matching closure gate.
Preserve old snapshots and active locks; revocation/corruption blocks
new use and triggers reconciliation of affected consumers. No deletion
of objects referenced by active leases, evidence or retained locks.

## Worker reuse loop

Before reserving a bridge, resolve already supplied canonical endpoints
and look for a compatible complete certified bridge. Reuse instead of
duplicate proof work where available. At job start and before developing
each micro-target, query the local catalog for required definitions and
theorem signatures. The Leaner receives qualified name, import module,
exact type, explicit premises, package/compatibility digest, dependencies
and provenance, with an obstruction if none match. Searches are bounded
and access-filtered; GPT learns the available supply through query
results, not model retraining. Search text may contain untrusted source
documentation and is data only.

A lookup returns candidate matches; selection uses explicit exact
declaration IDs and approved canonical interface versions. Independently
authenticate catalog snapshot and entry evidence, apply lease/project
authorization to every resolved dependency, verify actual local immutable
objects and consumer compatibility. Resolve and lock the DAG, reject
cycles, missing packages, incompatible environments and conflicting module
owners/member hashes/declaration or canonical interface identities.
Mount only the locked dependency-complete materialized trees as read-only
at the actual resolved import locations. Prevent writable shadows.
Do not expose another project's private proof source or unrelated package
by mounting the entire shared store. Compile only the new composition,
adapter or bridge source and its authorized project-local dependencies.
No silent source rebuild of supplied binaries or Mathlib.

The existing native API retains two route families. A future reviewed
feed operation REGISTRY_QUERY is read-only, returns bounded authorized
matches, never enqueues a compiler. REGISTRY_RESOLVE computes a candidate
lock for selected exact IDs; REGISTRY_ATTACH is internal to the
authoritative manager and requires the approved lease and verified lock.
The existing status response may reference the selected registry snapshot
and lock. No new public endpoint, credentials, runtime API or authority
is introduced by this revision. Do not wire smoke-only lane credentials
to the mathematical catalog or production manager.

## Prepared implementation boundary

templates/THEOREM_REGISTRY_CATALOG.json and THEOREM_REGISTRY_LOCK.json are
empty fixtures. ops/netcup-theorem-registry/candidate-v1/resolve.py is
a pure resolver candidate over caller-authenticated, access-filtered
metadata; it returns a proposed lock, not a mounted package, audit,
certification, or proof. It checks structural identities and conservative
exact compatibility, rejects duplicate module/definition ownership,
and follows package dependency edges. It does not authenticate receipts,
inspect actual module bytes, derive Lean dependencies, search private
repositories, mount, install, execute Lean or mutate a catalog.
The persistent catalog/index, trusted importer, access control, live
query API and manager cache attachment must be implemented and verified
on the authorized host. No initial certified mathematical payload has
been admitted by this update. No local Lean/Lake/kernel audits, no CI
compilation, no automatic pin change or evidence promotion.

## Native delivery (v1.7.3)

LOAD_THEOREM is the proposed typed feed operation that combines exact selected declaration resolution and authorized idle attachment. Return explicit module imports and matching lock. REGISTRY_QUERY remains read-only discovery; no compile or mutable shared-cache action. COMMIT extends supply only after existing certification and independently verified registry ingestion.
See LEANER_NATIVE_COMMIT_PROTOCOL.md. Runtime implementation remains pending.

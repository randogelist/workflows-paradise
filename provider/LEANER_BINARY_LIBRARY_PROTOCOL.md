# LEANER_BINARY_LIBRARY_V1 — native mathematical supply

**v1.15.0 registration extension:** [LEANER_BRANCH_BOUND_IDENTITY_LOCK.md](LEANER_BRANCH_BOUND_IDENTITY_LOCK.md) requires the immutable, independently authorized GitHub destination in the registration assignment before proof work. The existing v5 wire API and earlier exact pins remain unchanged.

**v1.12.0 extension:** [LEANER_IDENTITY_FINALIZATION.md](LEANER_IDENTITY_FINALIZATION.md) specifies the Mathlib-free closing evidence and atomic library admission for new explicitly adopted native sessions. Existing exact pins and five-route v5 API remain unchanged.

Normative for newly explicitly adopted provider v1.11.0 native sessions.
Retain the locked implication and autonomous closing from v1.9 and the
reset rules from v1.10 except for the explicit new supply route and
library lock binding. Earlier exact pins and evidence remain unchanged.

## Foundation and library

The default Leaner is Lean 4.33.0 (exact leanprover/lean4:v4.33.0),
its trusted compiler/core libraries and explicitly approved compatible
bundled standard-library modules, plus the project's own persistent
certified binary library. Mathlib is not installed, mounted, fetched,
imported or built, directly or transitively in this profile. No
/cache/mathlib mount. Foundation identity includes compiler build, actual
core module hashes, approved standard-library policy, OS/ABI, image and
options. No automatic dependency hydration or source fallback.

Our library is the primary mathematical supply object. The registry
indexes canonical definitions/interfaces, identities, unconditional
theorems, endpoints, directed bridges and certified integrated Spines.
Store intact dependency-complete compiled modules and their source,
canonical signatures, audit, provenance and certification receipts in
the shared content-addressed Netcup store. A declaration is not an
independent slice of an .olean. All actual imports, native/link closure
and transitive dependencies must be checked against the verified
Mathlib-free foundation, not only direct source import text. Old
Mathlib-based artifacts remain available to their original authorized
profiles but are incompatible with this profile; no relabeling or
evidence promotion. New mathematical definitions may have to be supplied
by our library before an identity can be attached. No assertion that PNT
or any other named theorem is currently present or Mathlib-free.

## Fifth public operation

POST /api/v1/supply_identity (SUPPLY_IDENTITY).
The other four routes stay status, feed, reset_target, reset_local.
No generic public registry search, arbitrary load, commit or deployment
operation. Registry resolution and actual verification are manager-owned.

Authenticated lane and exact contract/lease/generation/epoch/current
library lock, request ID and digest, expected current source inventory,
identity ID, optional exact version and package digest. A short name
such as PNT is a lookup key only if a uniquely resolved, user-approved
alias mapping is pinned in the authorized assignment/library policy.
Otherwise require exact canonical declaration ID/version and approved
package; never choose a latest revision, infer the theorem statement
from its name, or substitute a similarly named proposition. If no
compatible certified authorized object, return a precise obstruction.
No source upload, compiler launch or GitHub call is necessary for an
already present verified object; the request is not a new proof.

The manager independently authorizes the principal and exact active
idle workspace; atomically serializes with feed, resets and closing.
Resolve the complete transitive module/package graph against the locked
foundation, current accepted axiom policy, endpoint ABI and assignment's
authorized dependency/supply policy. Authenticate actual receipts,
catalog snapshot, object/member bytes, imports and compatibility;
reject unavailable, corrupt, conditional (beyond the canonical type),
unapproved axioms, Mathlib-dependent, cyclic/conflicting or shadowing
objects. An implication theorem retains its explicit source premise.
A certified definition is not a proof. Do not silently change the
locked A -> B, foundation, permitted premise or endpoint identities.
If supply is outside the assignment policy, block and require an
explicit authorized new target rather than silently rebinding it.

Attach exact closure to the workspace read-only using isolated verified
module paths. Do not mount all private library contents, copy writable
shadows, edit existing proof source, compile old proof bodies, or invoke
Lake dependency updates. Actual object availability and compatibility
are manager-verified; frontend response shape is not proof authority.
The manager maintains a separate immutable attachment-lock snapshot
within the already authorized foundation/dependency policy. Every FEED
and reset includes the current library_lock_sha256 in the envelope;
the packet's environment_lock_sha256 remains the authorized foundation
and assignment environment identity. Bind actual attachment lock in
all work and closure receipts and package manifests. Stale lock or
workspace epoch blocks execution. A changed attachment lock advances
workspace_epoch; same verified lock is idempotent, no epoch change.
Target contract/lease/generation and source bytes remain unchanged.
No supply may race a running request, reset or claimed closing transaction.

IDENTITY_SUPPLIED is an operational receipt, not NETCUP_WORK_PASS,
NETCUP_FINAL_PASS or BRIDGE-CLOSED. Return exact canonical ID/version,
declaration kind/name, bounded Lean type display and exact type digest,
import modules, package/catalog/
foundation/certification/supply receipt digests, verified Mathlib-free
classification, compiler_launched=false, unchanged source inventory,
previous/new library lock and current workspace epoch. Only the trusted
manager produces this after actual verification and attachment.
GPT uses the returned import/declaration in subsequent new source.

Example semantics (not an actual registry entry): request PNT; manager
returns the canonical identity, actual import module, actual theorem
and artifact reference only if the assigned alias resolves to certified
compatible supply. No invented PNT signature, package or proof.

RESET_LOCAL restores original target baseline and baseline attachment
lock; detach later attachments and discard unfinished private layers,
keep exact target and shared certified objects. RESET_TARGET restores
default unassigned library baseline or newly authorized target baseline.
Both preserve library objects, publication records and durable historical
receipts; reset/closure fencing rules unchanged. Successful reset
returns the restored library lock. Closing has priority over supply and
resets. Autonomous closing compiles and packages new bridge source,
not certified reused bodies, under the actual locked library closure.

## Runtime boundary

Separate v5 frontend candidate with five public routes and restricted
mutual-peer IPC v3: /run/spinal/native-manager-v5.sock; private port
19438. Existing smoke/v3/v4 and old exact pins preserved. Frontend
validates shape and scope only, no second queue, registry or compiler.
The manager dispatcher, actual Mathlib-free image, certified registry
objects, loader, autonomous closing and HTTPS/client access remain
unimplemented or unverified. Admission disabled. No local Lean/Lake
or kernel execution, CI compiler, deployment or evidence promotion.

The optional isolated performance profile in [LEANER_MATHLIB_433_FAST_START.md](LEANER_MATHLIB_433_FAST_START.md) does not alter this Mathlib-free profile or admit incompatible cached supply.

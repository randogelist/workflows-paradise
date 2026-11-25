# LEANER_LOCKED_IMPLICATION_CONTRACT

**v1.15.0 registration extension:** [LEANER_BRANCH_BOUND_IDENTITY_LOCK.md](LEANER_BRANCH_BOUND_IDENTITY_LOCK.md) requires the immutable, independently authorized GitHub destination in the registration assignment before proof work. The existing v5 wire API and earlier exact pins remain unchanged.

**v1.13.0 extension:** [LEANER_BRANCH_UNCONDITIONAL_FLAG.md](LEANER_BRANCH_UNCONDITIONAL_FLAG.md) adds the mandatory authenticated branch flag readback before terminal closure/release and the GPT worker signal for newly explicitly adopted v1.13 native jobs. Prior exact pins unchanged.

**v1.12.0 extension:** [LEANER_IDENTITY_FINALIZATION.md](LEANER_IDENTITY_FINALIZATION.md) specifies the Mathlib-free closing evidence and atomic library admission for new explicitly adopted native sessions. Existing exact pins and five-route v5 API remain unchanged.

**v1.10.0 minimal frontend override:** [LEANER_MINIMAL_API_PROTOCOL.md](LEANER_MINIMAL_API_PROTOCOL.md) specifies the four public operations, reset fencing, and Lean 4.33.0 default for new explicitly adopted v1.10 native sessions. Existing exact pins unchanged. Locked autonomous closing remains binding.

Frozen user-authorized protocol name. Normative profile: NATIVE_LOCKED_AUTO_CLOSE
for newly explicitly adopted v1.9.0 native sessions. This supersedes the GPT
COMMIT trigger, optional profiling, and no mandatory closing rebuild of
v1.8.0 for this profile only. Existing exact pins and evidence are unchanged.
No actual deployment, accessible compiler, proof, or publication is implied.

## Immutable registration contract

One registered Leaner, one exact directional bridge A -> B, not two separate
proof obligations and not a whole Spine. The independent Netcup manager
authenticates the user-authorized project repository, assigned bridge branch,
baseline head/tree, provider pin, lease/generation, mapped B-Tier derivation,
canonical endpoint A and B declarations/definition and dependency identities,
designated bridge declaration name, exact elaborated type and parameter/premise
contract, allowed transitive axioms, trusted environment/options/lock, permitted
source paths, approved binary destination/visibility and layout. Freeze a
canonical contract digest. The worker cannot change the contract, endpoints,
audit policy, environment or branch. Attach certified endpoint/import closures
read-only. Scope-specific Git authorization is established at registration.
No arbitrary shell or compiler-controlled publishing credentials.

GPT constructs forward from A toward B by API source amendments, reusing
compatible certified supply and Last-Good. Classical reasoning is allowed
unless the explicit axiom policy excludes it. Each successful work build
causes the trusted detector to inspect the actual designated declaration
in the matching environment. Check actual elaborated expression/type against
the locked canonical A -> B (including exact binders/parameters and endpoint
constant identities, not textual matching or definitional equality alone),
kernel validity, transitive allowed axioms, no sorry, skipped checks, extra
unresolved assumptions or metavariables, exact source/lease/environment and
trusted compiler configuration. Merely compiling A or B, green logs or an
agent claim is not a trigger. A verified work candidate is not a final pass.

## Autonomous closing transaction

The independent manager detects arrival, atomically claims one durable
closing transaction per contract/lease generation/candidate, drains and
freezes the source and excludes new amendments. No GPT COMMIT, poll,
GitHub Action or chat interaction is required. Use an allowlisted reviewed
compiler/audit service, not a user-controlled container process with Git
credentials. Persist stages and reconcile retries idempotently.

1. Recompile the frozen bridge source on Netcup with pinned read-only
   dependencies and reviewed instrumentation. Record actual monotonic elapsed
   time, declaration/module completion events, source positions, module and
   build identities and resource conditions in a machine-readable sidecar.
   This is a closing profiling build; never rebuild pinned dependencies.
2. Insert ordinary Lean line comments at safe declaration boundaries for
   elapsed 30-second checkpoints, identifying the last observed completed
   declaration/module and any measured in-progress interval. Multiple elapsed
   checkpoints in one long declaration may share the preceding safe boundary;
   never invent progress or insert within syntax. Preserve imports, source
   semantics and required code. Bind annotations to the measured profiling
   build, not a forecast or a guarantee of identical final timings. No
   artificial waits. If telemetry is missing or unsafe to map, block closure
   with diagnostics rather than fabricate annotations. For runs shorter than
   30 seconds record the measured terminal event without inventing a marker.
3. Freeze the annotated exact source inventory. If annotations changed bytes,
   compile the exact annotated source under the same lock; otherwise the
   matching closing build may serve as the final build. Preserve separately
   the final build's actual timing sidecar. Never edit the certified source
   or binary afterward. Perform the full v1.8.0 initial exact type, transitive
   axiom, trusted kernel and serialized proof/import compatibility audit on
   the final actual objects. New source bytes require a matching build, even
   for comments. No required third identical-source build or post-upload
   kernel replay. Retain both build identities and last-good outputs.
4. Autopack intact dependency-complete modules with the exact annotated Lean
   source, supporting .olean/.ilean and required native artifacts, toolchain,
   dependency lock, timing sidecars, manifest and audit evidence. Use the
   established SPINAL_COMPOSABLE_BINARY_V1 format. Pair source and binary
   by hashes and size in a canonical manifest; never pad, splice or modify
   serialized module bytes. Build the package and prepare the exact minimal
   assigned branch tree. The trusted exporter performs a non-force branch
   CAS against the authorized expected head, writes only authorized proof
   payload and records the predefined commit message:
   [SPINAL][BRIDGE-FINALIZE] <bridge_id> <contract_sha256>
   This message is a delivery intent, not evidence of closure. Verify remote
   commit/tree and exact source bytes; then issue authenticated final receipt
   binding actual commit/tree and the certified package. A source commit
   alone remains a candidate checkpoint.
5. The independent publisher publishes the identical frozen package and
   authenticated receipt to the approved durable GitHub binary artifact
   destination (native default: content-addressed Release asset, NOT an
   Actions artifact ID). Retrieve actual bytes, verify SHA-256, size,
   manifest and receipt. Keep the durable Netcup copy. Update the shared
   theorem registry with the exact canonical declaration, dependency closure,
   source commit/tree, artifact location/ID and digest, audit and receipt.
   Enforce repository visibility, license and access scope. No overwrite,
   force push, silent rebase, scope change, automatic rebuild on publication
   error or CI compilation. Source commit and artifact publication are
   separately reconciled in one durable transaction, not assumed atomic
   across GitHub services.
6. Only matching NETCUP_FINAL_PASS + NETCUP_PUBLISHED_BINARY + accepted
   canonical implication/axiom audit + durable verified registry index
   permit FROZEN_UNCONDITIONAL and BRIDGE-CLOSED. Persist the authenticated
   terminal response before safe release; reconcile and record release
   independently. If release fails, report RELEASE_PENDING without claiming
   the slot is free. Failure at any earlier step preserves candidate and
   Last-Good, retains/fences the lease, records exact obstruction and never
   emits a closed sign. Explicit abort remains available with safe cleanup.

## API terminal result

Use the existing GET /api/v1/status/{request_id} family; associate the triggering
work request with its durable closing transaction. Return closure stage,
sequence, matching contract/lease/generation, source revision, receipt,
artifact and registry references, last 15 output lines and separate release
state. During closing return CLOSING, not CLOSED. Once all evidence is
durably indexed, return BRIDGE-CLOSED on every authorized subsequent poll,
including after container teardown, lease release and slot reassignment.
Historical authorization binds the original principal/project/contract and
request/generation; no cross-lane or stale-generation control authority.
Never let a new assignment overwrite an old receipt. GPT observes only;
GitHub observers have no closure authority. Soft adaptive polling unchanged.

## Implementation boundary

Runtime detector, trusted instrumentation, fenced closing manager, exporter,
publisher, registry integration and durable historical status need independent
Netcup implementation and verification. Existing smoke frontend remains
smoke-only with admission disabled. No local Lean/Lake/kernel audit, GitHub
Actions Lean execution or automatic downstream adoption. No new mathematical
evidence. See the uninstantiated contract and receipt fixtures.

# LEANER_CONSTRUCTION_MODES — proposed v6 extension

NOTE-0001: resolve two construction modes, Bridge construction and Root construction. Prepared candidate only, not a released profile, authority or automatic adoption. Existing exact pins and v5 implementation remain unchanged. Live notes cannot override pinned specifications.

| Mode | Immutable assignment | Detector | Registry classification | Terminal status |
| --- | --- | --- | --- | --- |
| BRIDGE | A, B, exact p : A → B | exact locked implication | UNCONDITIONAL_BRIDGE | BRIDGE-CLOSED |
| ROOT | R, exact p : R | exact locked root theorem | UNCONDITIONAL_THEOREM | ROOT-CLOSED |

A root is a standalone assigned proposition (which may itself contain authorized binders or be an implication), not an assumed endpoint. Construct it directly or using compatible certified roots and bridges. No added unresolved premises or unapproved axioms. A conditional bridge does not prove its consequent. ROOT-CLOSED covers only the assigned root; a Spine seal or stronger project-goal signal still needs separate integrated evidence.

## Assembly workflows (NOTE-0002)

Endpoint extraction is **root assembly**: select an existing exact theorem endpoint, extract its dependency-complete proof material from a pinned source, preserve its statement, binders, premises, imports, source provenance and licenses, and assemble the corresponding ROOT candidate. An interface alone is not a root proof. Extraction, static inspection and candidate assembly do not create new proof evidence. Reuse existing certified compatible objects when available; any new certification remains subject to the authorized exact Netcup audit and publication gates.

Theorem construction is **bridge assembly culminating in root assembly**: fix the intended root proposition, design the canonical directional proof graph, construct the unresolved BRIDGE obligations, and assemble the final ROOT from the exact certified roots and bridges. A directly provable root may have zero intermediate bridge obligations. An implication A → B cannot establish B without the appropriate proof of A or its authorized binding. Each bridge has its own immutable assignment. Final root assembly has a separate approved ROOT assignment, with its own exact type, dependency lock and certification. The transition is not an automatic mode switch, and an incomplete chain does not yield the root. A root assembly that is part of a Spine does not bypass its integrated seal.

These are workflow roles for the same two modes, not extra API operations or evidence states. Observation and indexing remain read-only with respect to proof sources and evidence; neither an extracted endpoint nor a root candidate is ROOT-CLOSED without the applicable matching evidence.

## Assignment and API

Use schemas/LEANER_CONSTRUCTION_ASSIGNMENT.schema.json (v2). Proposed profile NATIVE_MODE_BOUND_AUTO_CLOSE. BRIDGE requires bridge_id, source_endpoint, designated_bridge_declaration; ROOT requires root_id and designated_root_declaration and forbids bridge-only fields. Both bind target_endpoint, exact elaborated type, premise/axiom policy, derivation, exact repository/branch/head/tree, authorized proof/flag paths, provider/environment/foundation/dependency locks, and independent approval. Manager derives contract_sha256 from canonical immutable assignment, mode and fenced lease; caller cannot grant authority.

Keep five routes. Use spinal-native-feed-v6 and spinal-native-status-v6. Every request includes current construction_mode; null only for unassigned RESET_TARGET. RESET_TARGET adds target_assignment_sha256 and target_construction_mode: both null to clear, or non-null to bind a separately provisioned and approved assignment of the matching mode. Manager rejects mismatches before mutation, verifies assignment digest and authorization, reserves branch/lane atomically and binds new contract. RESET_COMPLETE gives new mode in data.active_workspace; top-level identifies old request. RESET_LOCAL preserves mode and assignment; FEED and SUPPLY_IDENTITY cannot switch mode. STATUS returns historical mode and durable request fences/digest. Polling clients compare with original request and approved assignment. No automatic switch or fallback.

## Finalization

On exact trusted recognition claim one CLOSING transaction and retain candidate/last-good. Preserve Netcup-only profiling, exact-source build and audits, immutable package, source CAS/readback, publication byte readback, atomic registry and branch-flag verification. Mode-bound schemas: NETCUP_CONSTRUCTION_FINAL_PASS_RECEIPT, SPINAL_CONSTRUCTION_PACKAGE_MANIFEST, LEANER_CONSTRUCTION_UNCONDITIONAL_FLAG. Bridge records require source endpoint; root records forbid it. Both bind target, canonical type, premise/axiom policy and evidence hashes. Manager verifies actual matching mode throughout. Use [SPINAL][BRIDGE-FINALIZE] or [SPINAL][ROOT-FINALIZE] with exact assignment ID and contract hash for source commit; flag metadata-only on assigned branch. Terminal requires actual NETCUP_FINAL_PASS, NETCUP_PUBLISHED_BINARY, registry index and authenticated branch flag readback; closure.declaration_kind and identity_status identify exact admitted object. GPT independently verifies current flag and matching authenticated receipts before sign. ROOT-CLOSED is not SPINE_SEALED. Unknown evidence => obstruction and candidate retained; no sign.

## Implementation boundary

ops/netcup-native-api/candidate-v6/ contains mode-aware OpenAPI and ingress source; isolated IPC v4 and loopback 19439, not deployed. No manager implementation, provisioning, admission, evidence promotion, local Lean/Lake/kernel audit, CI Lean or server activation. New sessions require explicit reviewed release, pin adoption and verified independent Netcup manager/transport. Existing v5 and earlier receipts and assignments unchanged.

## Autonomous identity snap and Docker push (NOTE-0003)

BRIDGE_SNAP and ROOT_SNAP are the two cases of IDENTITY_SNAP. Both occur automatically only on the trusted Netcup detector's exact audited work match (actual clean successful compilation, designated elaborated theorem, accepted transitive axioms/imports, matching assignment, branch, source and fences). No raw compiler exit, log text or assumed endpoint is sufficient. Snap is CLOSING, not closure. The independent manager freezes once, excludes mutations and automatically drives FINALIZE → ARCHIVE → PUBLISH → INDEX → FLAG → COMPLETE → RELEASE; no GPT commit/poll or CI compile. Finalize retains the existing profiling, exact-source build, audit, authorized source CAS/readback and authenticated final receipt. Archive wraps the exact certified bytes in a data-only Docker image; verify inner readback and docker save hash/size. Publish the unchanged inner bundle, receipt/auth and Docker save to the preauthorized destination and verify actual uploaded bytes before registry admission and flag. Archive transport alone is not proof. Failure retains fenced candidate; reconcile identical objects, never force-push or overwrite. Separate source and archive publication authorities live outside the compiler container. Both modes use the same pipeline and distinct terminal scope; a root closure does not automatically seal a Spine.

The v6 STATUS response for CLOSING and terminal closure carries data.snap, bound to the original request and candidate work audit; terminal closure additionally requires docker_archive (archive ID, image ID, save hash/size and publication readback receipt/reference). Existing five routes unchanged. See [candidate manager orchestration and Docker publisher](../ops/netcup-construction-snap/README.md). The authoritative manager adapters, actual audits, credentials, host deployment and live verification remain required. No automatic provider-pin adoption.

## Delivery implementation

The Netcup-only manager extension now contains a concrete durable journal, signed exact work gate, full manifest/member verification, non-force expected-head source/flag exporter, recoverable Docker wrapper, release-asset publisher and manager-owned v6 status/socket scheduler. The exact audited work, final preparation/seal, registry admission and safe release must originate in independently approved production manager adapters; the idle-only legacy manager does not provide them. The mode-bound flag carries snap/work and Docker publication references. Exact operator staging is available without activation. See ../ops/netcup-construction-snap/README.md. Existing provider pins and evidence unchanged.


## DUMMY conditional test classification

NOTE-0004: see [conditional dummy profile](LEANER_DUMMY_CONDITIONAL_CLOSURE.md). ROOT remains the mode; explicit premise may equal target. Separate test envelope, branch, flag and ledger; no production closure or proof promotion. Simulation and live conditional closure are distinct.

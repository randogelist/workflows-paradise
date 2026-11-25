# LEANER_CONSTRUCTION_MODES — proposed v6 extension

NOTE-0001: resolve two construction modes, Bridge construction and Root construction. Prepared candidate only, not a released profile, authority or automatic adoption. Existing exact pins and v5 implementation remain unchanged. Live notes cannot override pinned specifications.

| Mode | Immutable assignment | Detector | Registry classification | Terminal status |
| --- | --- | --- | --- | --- |
| BRIDGE | A, B, exact p : A → B | exact locked implication | UNCONDITIONAL_BRIDGE | BRIDGE-CLOSED |
| ROOT | R, exact p : R | exact locked root theorem | UNCONDITIONAL_THEOREM | ROOT-CLOSED |

A root is a standalone assigned proposition (which may itself contain authorized binders or be an implication), not an assumed endpoint. Construct it directly or using compatible certified roots and bridges. No added unresolved premises or unapproved axioms. A conditional bridge does not prove its consequent. ROOT-CLOSED covers only the assigned root; a Spine seal or stronger project-goal signal still needs separate integrated evidence.

## Assignment and API

Use schemas/LEANER_CONSTRUCTION_ASSIGNMENT.schema.json (v2). Proposed profile NATIVE_MODE_BOUND_AUTO_CLOSE. BRIDGE requires bridge_id, source_endpoint, designated_bridge_declaration; ROOT requires root_id and designated_root_declaration and forbids bridge-only fields. Both bind target_endpoint, exact elaborated type, premise/axiom policy, derivation, exact repository/branch/head/tree, authorized proof/flag paths, provider/environment/foundation/dependency locks, and independent approval. Manager derives contract_sha256 from canonical immutable assignment, mode and fenced lease; caller cannot grant authority.

Keep five routes. Use spinal-native-feed-v6 and spinal-native-status-v6. Every request includes current construction_mode; null only for unassigned RESET_TARGET. RESET_TARGET adds target_assignment_sha256 and target_construction_mode: both null to clear, or non-null to bind a separately provisioned and approved assignment of the matching mode. Manager rejects mismatches before mutation, verifies assignment digest and authorization, reserves branch/lane atomically and binds new contract. RESET_COMPLETE gives new mode in data.active_workspace; top-level identifies old request. RESET_LOCAL preserves mode and assignment; FEED and SUPPLY_IDENTITY cannot switch mode. STATUS returns historical mode and durable request fences/digest. Polling clients compare with original request and approved assignment. No automatic switch or fallback.

## Finalization

On exact trusted recognition claim one CLOSING transaction and retain candidate/last-good. Preserve Netcup-only profiling, exact-source build and audits, immutable package, source CAS/readback, publication byte readback, atomic registry and branch-flag verification. Mode-bound schemas: NETCUP_CONSTRUCTION_FINAL_PASS_RECEIPT, SPINAL_CONSTRUCTION_PACKAGE_MANIFEST, LEANER_CONSTRUCTION_UNCONDITIONAL_FLAG. Bridge records require source endpoint; root records forbid it. Both bind target, canonical type, premise/axiom policy and evidence hashes. Manager verifies actual matching mode throughout. Use [SPINAL][BRIDGE-FINALIZE] or [SPINAL][ROOT-FINALIZE] with exact assignment ID and contract hash for source commit; flag metadata-only on assigned branch. Terminal requires actual NETCUP_FINAL_PASS, NETCUP_PUBLISHED_BINARY, registry index and authenticated branch flag readback; closure.declaration_kind and identity_status identify exact admitted object. GPT independently verifies current flag and matching authenticated receipts before sign. ROOT-CLOSED is not SPINE_SEALED. Unknown evidence => obstruction and candidate retained; no sign.

## Implementation boundary

ops/netcup-native-api/candidate-v6/ contains mode-aware OpenAPI and ingress source; isolated IPC v4 and loopback 19439, not deployed. No manager implementation, provisioning, admission, evidence promotion, local Lean/Lake/kernel audit, CI Lean or server activation. New sessions require explicit reviewed release, pin adoption and verified independent Netcup manager/transport. Existing v5 and earlier receipts and assignments unchanged.

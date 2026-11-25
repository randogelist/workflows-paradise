# Live DUMMY root-snap end-to-end test harness

This is a real observer client, not a compiler, a mock finalizer, or a deployable manager. It exercises the autonomous Docker Leaner -> Netcup snap -> GitHub commit/release -> durable test ledger/flag -> release lifecycle. It cannot certify QFB.

## Fixed order and acceptance

1. PROBE read-only loopback: dedicated DUMMY service on proposed port 19440 and production v6 on 19439. A 401 only proves the auth gate responds. Connection refused blocks.
2. RUN only after the operator-approved immutable full assignment has been provisioned in the actual DUMMY manager, the dedicated initially idle Leaner_08 is reserved for this test, and the source and artifact destinations are explicitly approved. Read credentials are separate from server-side write credentials. Require a private dummy branch and dedicated private release whose tag starts dummy-. GitHub runner uses only two dedicated credentials: SPINAL_DUMMY_E2E_TOKEN and SPINAL_DUMMY_E2E_GIT_READ_TOKEN. No root password or signing key.
3. Read actual baseline branch/head/tree and exact pinned input source, verify Git blob and SHA-256. RESET_TARGET with exact full assignment digest. Compare returned assignment, contract, destination, lease, generation, workspace epoch, foundation and library lock.
4. FEED exactly once with hashed source packet, cache-only build, original request ID. The conditional type is immutable. The observer issues no more POST, API STATUS, finalize command, Git commit or push until the assigned branch contains its dummy flag. During that interval only independently read GitHub ref/tree. No poll can be the trigger.
5. After remote flag exists, read original request STATUS and actual historical terminal DUMMY-ROOT-CLOSED with RELEASED. Require authenticated host observations of actual Docker execution, pinned image/compiler, exact conditional type and axiom audit, work/snap and durable stage receipts. The harness verifies source commit has the registered parent and only the authorized proof path changed; flag commit is a metadata-only child. Verify actual file bytes and current branch.
6. Download actual four release assets (bundle, receipt, receipt authentication, Docker save) with read-only token, verify release membership, byte counts and SHA-256, match conditional final receipt and flag; no token forwarded to redirect host. No production registry/flag. Recheck current branch. Only then emit DUMMY_E2E_PASS, an operational observation, not independent kernel/receipt-signature certification.

Unknown/missing evidence, failed compile, stale head, wrong assignment, missing readback, release pending, timeout, unavailable transport or any ambiguous POST blocks. No new request ID or retry to force closure; use authorized historical reconciliation. The service must preserve candidate and lease. No local Lean/Lake, CI Lean/Docker or CI source writer.

## Wire contract

The separate proposed live DUMMY API uses the existing five paths, a live assignment that nests the v1 dummy root assignment plus exact source blob/revision, dedicated lane/principal, pinned foundation/conditional type/axiom digests, baseline inventory/old fence and private artifact release/prefix. The full assignment is independently approved and addressed by SHA-256 of canonical JSON. RESET_TARGET supplies that digest and ROOT mode; requests wrap v6 packets in spinal-dummy-live-feed-v1. STATUS schema spinal-dummy-live-status-v1 binds full wrapper digest, principal, worker, original fence, sequence and tag. Simulation=true or any production promotion is rejected. Closure carries original snap, conditional compiler audit, ordered stage receipt digests, branch and test ledger, private artifact destination and four actual asset readbacks. See live_protocol.py for exact checked shape. Actual server must implement matching independently authenticated runtime and audit/lease gates; no fake service is supplied.

PROBE event is harmless and needs no secret. RUN example deliberately uninstantiated. An explicit new immutable event under events/ is the only relay trigger. GitHub workflow invokes API/readback observer, not Docker/Lean. Existing production API/profile/pins unchanged. A small Mathlib-free dummy may be selected first; QFB case requires the approved Mathlib-enabled cache. No live service or assignment is implied by a repository commit.

The assigned contract hash is derived only after lease allocation from the canonical `spinal-dummy-live-contract-v1` record (tag, assignment digest, mode, principal, lane, lease and generation). The client recomputes it; no self-referential hash is placed in the assignment.

Observation JSON is retained in the job log and job summary. Actions artifact upload is optional because its storage quota can block; the actual published dummy release assets remain mandatory for E2E acceptance.

A fixed QFB live host implementation is now available at ../netcup-dummy-live/; activate only through its reviewed operator approval. It is not deployed by this observer.

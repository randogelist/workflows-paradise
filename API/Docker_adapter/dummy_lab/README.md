# Archived dummy API, compiler and binary store

This profile documents the retired Netcup runner. Historical deployment receipts appear below. The [current provider policy](../../../README.md) governs new jobs.

Three persistent containers exercise the single-endpoint workflow without installing
or executing Lean. The API owns SQLite state and a background queue. A separate
compiler service compares submitted bytes with the pinned Test01 fixture and
checks its deliberate fault markers. Neither service evaluates submitted source.

| Container | Exposure | Responsibility |
| --- | --- | --- |
| `api` | `127.0.0.1:19436` on Netcup | Authenticated worker routes, source CAS, durable queue/history and simulated completion |
| `compiler` | Internal Docker network only | Two required logical hash/marker checks, bound outcomes and retained tails |
| `binary-store` | `127.0.0.1:19437` on Netcup | Persistent SHA-256 objects and immutable artifact catalog |

The API and binary store join a normal frontend bridge for localhost port publication and the
internal backend for compiler traffic. The compiler joins only the internal
backend. Both therefore have normal outbound routing; egress isolation is not claimed
for these two services. Published bindings remain strictly on localhost.

All containers use a digest-pinned Python image, UID/GID10001, a read-only root
filesystem, dropped capabilities and bounded resources. The compiler has no host
port, shared state volume or API credential. No container receives the
Docker socket. SQLite lives in a dedicated named volume; source and histories
survive API restart. Tokens are created on the host, outside Git/build contexts,
and mounted as separate secret files.

## Explicit simulation boundary

The wire version is **`system-joint-dummy-api-v1`**, a runnable lab profile distinct
from the proposed production `system-joint-api-v1`. The production contract's
provisioning, signed receipts, worker leases, axiom audits, binary catalog and
certified theorem publication are not implemented by this lab. The separate artifact store
implements storage and retrieval only, with certified admission disabled. Every result says
`simulation=true`, `proof_verified=false` and `lean_executed=false`.

Registration reports `DUMMY_ARMED`. The compiler service returns two distinct
simulated outcomes: compiler1 checks exact expected fixture bytes; compiler2 checks
that deliberate fault markers are absent. Both checks run in the same Netcup
compiler container. Only matched PASS/PASS for the same current attempt/source
can atomically snap `success_lock`, persist one `DUMMY_SUCCESS_LOCK_SNAPPED` and
one `DUMMY_SUCCESS_SNAP_SIMULATED` event, and enqueue archival without waiting for STATUS. This is neither
`SUCCESS_SNAP` nor a conditional Lean certificate. No theorem binary is produced
or admitted. The durable outbox archives a labeled JSON source/diagnostic
snapshot and reports `DUMMY_ARTIFACT_STORED` only after exact readbacks. The Docker
image archive contains the API, simulator and store applications and is also
stored as DUMMY. See [BINARY-STORE.md](BINARY-STORE.md) for retrieval and durability.

The five paths remain `/api/v1/reset_target`, `/api/v1/feed`,
`/api/v1/status/{request_id}`, `/api/v1/reset_local` and `/api/v1/supply_identity`.
The last operation deliberately returns `DUMMY_SUPPLY_DISABLED` because there are
no certified binaries. See [contract.json](contract.json) and [test_e2e.py](test_e2e.py)
for exact lab requests. `GET /healthz` is a minimal transport health endpoint,
not a sixth worker operation or proof-readiness signal.

## Test01

The API loads the unchanged [CASE016 fixture](../../spec/testbase/test01-mixed-feed/fixture.json).
One registered target receives twelve exact25-line replacements: six faulty
payloads and six repairs. Eleven whole-file simulations fail, then the restored
original bytes pass the simulator. Three microgoals accompany every submission.
Failed source stays current; retries reuse the same durable request and attempt.
The test checks invalid input, authentication, stale fences, retry conflicts,
the exact source hash chain, bounded tails, background completion recorded before the first post-final STATUS is processed,
and retained history after API restart. This lab journal orders manager operations;
it does not establish HTTP ingress arrival ordering or the production autonomy
acceptance subcheck.

STATUS retains both results and the exact OPEN/SNAPPED lock. Missing, stale,
inconsistent or unknown compiler evidence blocks the attempt; a valid single FAIL
keeps the lock OPEN. A claimed lock and its artifact queue survive restart and replay.
Historical completed runs without dual-compiler evidence expose UNKNOWN and are
never given a synthetic lock. The archived snapshot retains the same pair and lock.

An interrupted in-flight compiler request becomes BLOCKED/UNKNOWN on API restart;
it is not silently replayed. An explicit safe reset can restore that lab baseline.

## Recorded execution

The [Netcup process integration report](last-process-integration.json) records
224 passing checks at source `d914e06817228bc3b1dec727f803d2ce170ecbe9`, including
twelve submissions and history recovery after API restart. These temporary test
processes were stopped after the run.

The [successful two-service Docker deployment](last-successful-deployment.json),
reported by the root operator at source
`2e3fdccd5f7a222e8822f607371ab224a9bb33af`, passed all224 workflow/restart checks
and both host transport checks. The [preceding failed attempt](last-deployment-attempt.json)
is retained separately. The subsequent three-service deployment is recorded below;
the current verification state is recorded in [CURRENT_STATE.json](../../../CURRENT_STATE.json).

## Historical deployment

The [pinned deployment guide](https://github.com/randogelist/workflows-paradise/blob/b98c3977bab14e9e0eaaa5de3a8a1bb664fcf555/API/Docker_adapter/dummy_lab/README.md) records the original container packaging and deployment procedure. Its dependencies and scripts remain available for inspection.

## Recorded persistent deployment

The [Testboke deployment](last-testboke-e2e.json) completed through
the authenticated root API at exact source `ccbb635ad27c331479e8075b837a6300ee32e2f3`.
All three containers are healthy. The 11-case gate matrix passed 299 checks;
Docker workflow/replay/history passed 346 checks, storage passed 28 and transport
passed 16. Both matching compiler results passed and one `success_lock` snapped.
Its exact binding survived replay and API restart, and the automatically stored
snapshot contains both results and the lock. The runtime archive was also stored
and hash-verified after retrieval.

The [earlier storage deployment](last-three-service-deployment.json) remains as
historical evidence. No real Lean compilation, certified admission or production
SUCCESS_SNAP occurred. [CURRENT_STATE.json](../../../CURRENT_STATE.json) records
the exact deployment and evidence boundaries.

## Testboke end-to-end publication

An explicitly installed Testboke policy enables opt-in Leaner registration with
a prompt identity and frozen repository/base commit. After both matching checks
snap the lock and the snapshot reaches verified storage, the API atomically
queues publication. A separate [persistent publisher](../testboke_publisher/README.md)
creates `test/case016-<registration-id>` and verifies the remote bytes before
reporting PUBLISHED through historical STATUS. The client never commits or pushes.

The [Testboke repository](https://github.com/randogelist/Testboke) owns the test
client and fixture. Lean source submissions and compiler tails remain simulated;
GitHub test-branch publication is real and does not certify a theorem. The latest
run state is recorded in [CURRENT_STATE.json](../../../CURRENT_STATE.json).

The first Testboke run passed 119 client checks and published
[`test/case016-7ffc8c77-02dd-4e4e-bdf2-4978c7bae52d`](https://github.com/randogelist/Testboke/tree/test/case016-7ffc8c77-02dd-4e4e-bdf2-4978c7bae52d).
Both compiler checks passed on submission 12, the lock snapped once, the snapshot
was stored, and the persistent publisher created commit `2eea6c63725c6a2409986a15a41615bff5effcda`.
Independent GitHub readback verified the frozen parent, exact source and manifest.
Publication regression passed 152 checks; publisher recovery/collision passed 13.

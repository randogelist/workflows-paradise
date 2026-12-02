# API specification

[workflow.json](workflow.json) is the canonical architecture blueprint for
`SYSTEM_JOINT_NATIVE_V1`. It is a proposed contract, not an implemented API,
an adopted consumer pin, or evidence of a running compiler.

The [GPT contract](../../GPT/spec/README.md) describes the worker role;
the [adapter index](../Docker_adapter/README.md) records implementation history. For all consumers, only the E-backed `Leaner` WSL runner is eligible for new jobs. If it is offline, leave jobs queued. Production Lean/Lake/kernel execution remains blocked pending an independently verified, authorized native E worker service.

## Concrete wire blueprint

[openapi.json](openapi.json) defines the proposed OpenAPI 3.1 request/response
shapes. [PROTOCOL.md](PROTOCOL.md) defines their semantic checks. The provisioning
[Assignment component](openapi.json#/components/schemas/Assignment) is part of
OpenAPI; it is not an extra public endpoint or a standalone schema file.
The [Test01 message recipe](examples/test01-blueprint.json) contains placeholders
for authorized runtime values, not requests ready to send or real receipts.
[check_api.py](check_api.py) performs static contract checks without Lean.

## Five worker operations

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/v1/reset_target` | Bind a provisioned, authorized assignment digest; null clears after safe cancellation. |
| POST | `/api/v1/feed` | Submit hashed source amendments under the exact active fence. |
| GET | `/api/v1/status/{request_id}` | Read registration, compiler 1/2 tails, blockers and durable evidence. |
| POST | `/api/v1/reset_local` | Restore the same target baseline and advance the workspace epoch; no microgoal plan or revision required. |
| POST | `/api/v1/supply_identity` | Attach exact compatible certified supply read-only, without recompilation. |

A trusted coordinator provisions and authorizes the immutable assignment before
`RESET_TARGET`. Assignment provisioning is not a sixth worker route. There is
no public commit, snap, Docker, deployment or arbitrary shell operation.

Three microgoals remain in GPT reasoning. API submission is not required, and
neither FEED nor RESET_LOCAL depends on a microgoal plan or revision. ARMED and
STATUS receipts likewise require no microgoal revision. Retained legacy fields
are deprecated optional metadata, never admission, source-CAS, compiler or
success-lock conditions; complete-request hashing and replay rules still cover
them when present. This design update does not change frozen Test02/Test03
runtimes, requests or historical receipts.

## Registration and work

The proposed persistent native E manager owns the authoritative queue, lease, journal and
publication transaction. The frontend authenticates and validates requests;
it does not create a second queue or decide that a theorem is proved.

`ARMED` requires the exact target, mode, branch/base, authorized publication
plan, live exclusive worker, pinned environment/cache and installed snap
handler. The signed registration binds the prompt to that worker. A hash alone
is neither authentication nor proof. Template nulls cannot register a run.

Initial registration uses the separately authorized bootstrap scope for an
unassigned workspace; it does not invent a live registration, lease or zero
generation. Existing-workspace mutations require the matching active fence.
The exact alternatives and fields are defined in OpenAPI and the protocol.

Fenced mutations bind the request digest, registration, lease generation,
workspace epoch, source revision and current dependency lock as required by
the operation. One build may run per lease. Repeating an identical request is
idempotent; changing its payload under the same request ID is rejected. Feed,
supply, resets and closure claim serialize through the same manager.

A wire-valid, authorized FEED containing erroneous Lean is accepted for
compilation. Its failed attempt is distinct from request rejection. Retain the
accepted candidate and advance from its exact source revision/hash; do not
silently restore last-good source. Unknown transport outcomes require
reconciliation of the same request ID.

`STATUS` returns at most 15 actual lines per compiler plus separately identified
manager metadata. Preserve request history and signed receipts after process
exit, reset and release. Historical reads authorize the original request owner
and report that request's immutable context; they do not require its old lease
to remain live. Missing evidence is an obstruction, never a pass.

## Finalization and publication authorization

Under the proposed contract an exact trusted work match claims the snap and freezes mutations. The E coordinator would certify the exact final source, package its binaries and dependencies, and admit the object to the appropriate catalog. The package and signed receipts require readback from immutable native E storage. The existing frozen assignment may separately authorize publication and readback of Git source and one metadata-only flag. Keep caches, build outputs, archives and receipts on E. GitHub may display normal job logs, step summaries and status. GitHub Actions artifact uploads, Releases assets and remote cache uploads are prohibited. The native E build, cache and package require no Docker runtime. Strict publication uses
the frozen `<working_branch>_unconditional` destination; the working branch is
unchanged. Soft and DUMMY results remain separately classified and isolated.

Only the completed evidence chain permits the terminal receipt. Release status
is separate. Failed publication retains the same candidate, objects and
transaction for reconciliation; retries cannot overwrite or retarget them.

## Source boundary

The preserved [v6 OpenAPI](../Docker_adapter/legacy/provider-v1.15/ops/netcup-native-api/candidate-v6/openapi.json)
documents the historical wire shape, not this new profile's implemented schema.
The snapshot records provider commit
`311d5609f3b3bc31024cc275308d38d3f58a1209`, tree
`733722200b3b8ed815f9e6a82b98f688398216de`.
It is reference-only; historical tooling must run from its original exact
checkout. The [last pre-retirement specification](https://github.com/randogelist/workflows-paradise/tree/b98c3977bab14e9e0eaaa5de3a8a1bb664fcf555/API/spec) preserves the historical Netcup contract and signed-wire interpretation. Its setup and connectivity procedures do not authorize a new job. The proposed wire schemas and static checks are supplied here. Runtime
client/manager integration, signature verification, deployment and live
verification remain implementation work. No service origin is asserted.

## Executable dummy profile

The [two-container lab](../Docker_adapter/dummy_lab/README.md) documents the historical implementation of
`system-joint-dummy-api-v1` for transport, source retention, queue and replay
testing. Its simulated terminal event is not a production receipt and does not
implement the full OpenAPI contract above. Production admission remains disabled.

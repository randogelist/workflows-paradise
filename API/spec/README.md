# API specification

[workflow.json](workflow.json) is the canonical architecture blueprint for
`SYSTEM_JOINT_NATIVE_V1`. It is a proposed contract, not an implemented API,
an adopted consumer pin, or evidence of a running compiler.

The [GPT contract](../../GPT/spec/README.md) describes the worker role;
the [Docker adapter](../Docker_adapter/README.md) describes Netcup execution.

## Five worker operations

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/v1/reset_target` | Bind a provisioned, authorized assignment digest; null clears after safe cancellation. |
| POST | `/api/v1/feed` | Submit hashed source amendments and the three microgoal slots. |
| GET | `/api/v1/status/{request_id}` | Read registration, compiler 1/2 tails, blockers and durable evidence. |
| POST | `/api/v1/reset_local` | Restore the same target baseline and advance the workspace epoch. |
| POST | `/api/v1/supply_identity` | Attach exact compatible certified supply read-only, without recompilation. |

A trusted coordinator provisions and authorizes the immutable assignment before
`RESET_TARGET`. Assignment provisioning is not a sixth worker route. There is
no public commit, snap, Docker, deployment or arbitrary shell operation.

## Registration and work

One persistent Netcup manager owns the authoritative queue, lease, journal and
publication transaction. The frontend authenticates and validates requests;
it does not create a second queue or decide that a theorem is proved.

`ARMED` requires the exact target, mode, branch/base, authorized publication
plan, live exclusive worker, pinned environment/cache and installed snap
handler. The signed registration binds the prompt to that worker. A hash alone
is neither authentication nor proof. Template nulls cannot register a run.

Each mutation binds its request digest, registration, lease generation,
workspace epoch, source revision and current dependency lock. One build may
run per lease. Repeating an identical request is idempotent; changing its
payload under the same request ID is rejected. Feed, supply, resets and closure
claim serialize through the same manager.

`STATUS` returns at most 15 actual lines per compiler plus separately identified
manager metadata. Preserve request history and signed receipts after process
exit, reset and release. Missing evidence is an obstruction, never a pass.

## Automatic completion

An exact trusted work match claims the snap and freezes mutations. Netcup then
prepares and certifies final source, packages intact binaries and dependencies,
admits the appropriate database object, and publishes source, binary/Docker
assets and one evidence flag with verified readbacks. Strict publication uses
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
checkout, not from relocated snapshot paths. Root CI performs static checks
only. Manager integration, wire schemas, deployment and live verification
remain implementation work.

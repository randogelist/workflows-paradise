# LEANER_MINIMAL_API_V1 — four public operations

**v1.15.0 registration extension:** [LEANER_BRANCH_BOUND_IDENTITY_LOCK.md](LEANER_BRANCH_BOUND_IDENTITY_LOCK.md) requires the immutable, independently authorized GitHub destination in the registration assignment before proof work. The existing v5 wire API and earlier exact pins remain unchanged.

**v1.11.0 scope override:** [LEANER_BINARY_LIBRARY_PROTOCOL.md](LEANER_BINARY_LIBRARY_PROTOCOL.md) controls new explicitly adopted native sessions: five routes including SUPPLY_IDENTITY, exact Mathlib-free foundation, library lock and epoch. Prior exact pins remain unchanged.

Normative for newly explicitly adopted provider v1.10.0 native minimal
sessions. Retain LEANER_LOCKED_IMPLICATION_CONTRACT and autonomous closing
from v1.9; replace its public operation and reset lifecycle only. Earlier
exact pins, v3 candidate and smoke/legacy paths are unchanged. No automatic
migration, deployment, proof promotion or scope authorization.

## Public surface (exactly four)
- GET /api/v1/status/{request_id}: exact authorized durable request status,
  last at most 15 output lines, sequence, observation time, truncation
  metadata, fence, evidence references and separate release state.
- POST /api/v1/feed: supply exact UTF-8 hashed Lean code amendments using
  typed cache-only packet; no arbitrary shell, compiler flags or Git.
- POST /api/v1/reset_target: discard unfinished private layers and restore
  the default container; clear the assignment or bind a separately
  authorized immutable target assignment digest.
- POST /api/v1/reset_local: discard unfinished private layers, restore
  the existing locked target baseline, restart compiler/process/container
  if needed, retain the same target, lease, generation and canonical lock.

No public registry query, theorem load, commit, admin deploy, or compiler
control route. The trusted manager resolves certified dependency supply
internally against the authorized exact environment. No new theorem
imports can silently change the locked ABI or axiom/dependency contract.
The closing detector remains independent of GPT polls.

## Default image
Use precisely leanprover/lean4:v4.33.0, not a floating 4.33 or latest.
The root-owned immutable default image includes the pinned compiler,
verified dependency closure and minimal trusted tools. Bind compiler
digest, actual image digest, platform, foundation and environment lock
before admission. Eight logical slots, initial global cap two heavy
requests, persistent read-only shared cache and private writable layers.
No new image has been built or verified. A mismatching dependency/cache
or unknown environment blocks admission; no implicit hydration or rebuild.

## Reset transaction and fencing
Both resets are explicit destructive requests scoped to authenticated
principal, exact lane, prior contract/lease, generation and workspace
epoch, plus immutable request ID and digest. The manager independently
reauthorizes the operation; frontend lane or caller-supplied target text
is not authority. RESET_TARGET with null assignment restores unassigned
default; non-null refers to a separately approved complete A -> B contract,
branch, endpoint identities, axiom policy, dependencies and destinations.
It requires authorized release/reassignment and registry CAS; cannot
change another project's goal or claim a different worker. RESET_LOCAL
retains the exact authorized A -> B and restores its original verified
baseline, including canonical endpoints and pinned certified imports.

Atomically claim reset under the same per-lane manager lock as feed and
closure detection. Reconcile idempotent request IDs. Stop/fence exact
in-flight execution, verify termination, exclude late callbacks/results,
and detach/remove all mutable unfinished source, build, intermediate
Last-Good and overlay layers from the active workspace. Preserve
immutable registration baseline, global certified objects, receipts and
published source/artifact provenance; retain required diagnostic/history
records outside the active workspace without restoring abandoned layers.
Never delete shared cache or source commits. Unknown cleanup => INTERRUPTED,
retain fence and block reuse. An in-progress reset is not RESET_COMPLETE.

Increment monotonically increasing workspace_epoch on each completed reset
and never reuse it. RESET_LOCAL retains lease/generation/contract, so
the new epoch fences stale source submissions and results. RESET_TARGET
advances both generation and epoch, reconciles prior reservation and
binds new approved contract or null unassigned scope. Initial unassigned
scope may use generation 0, epoch 0. Same request ID never reused across
resets/generations; stale operations reject. All compilation and closure
receipts bind the workspace epoch as well as contract/lease/generation.

If the exact implication is already independently recognized, the
autonomous closing transaction has priority: reject reset with a closing
obstruction until durable publication/index/terminal receipt and safe
release are reconciled. Do not erase certified output or let reset race
the closure claim. If proof status or process cleanup is unknown, fail
closed and retain evidence. RESET_TARGET is not an alternate path to
aborting or reassigning someone else's reservation.

The successful reset receipt has RESET_COMPLETE, original request
identity, plus new active_workspace (contract/lease/generation/epoch,
assignment digest, pinned toolchain, restored inventory digest).
Subsequent feed binds that new fence. Reset itself proves nothing.
Historical authorized closure status survives reset, teardown and
reassignment. No local Lean/Lake/kernel audit and no CI compiler.

## Candidate integration
ops/netcup-native-api/candidate-v4/ contains typed four-route HTTP/IPC
source and OpenAPI. Its new restricted manager socket is
/run/spinal/native-manager-v4.sock (IPC v2), loopback 19437, separate from
v3 and smoke. Manager dispatcher, authoritative queue, reset/recreate,
actual compiler image, registry and closing runtime remain unimplemented
or unverified. No second queue or fake pass; unavailable manager => 503.
No public deployment or enabled admission.

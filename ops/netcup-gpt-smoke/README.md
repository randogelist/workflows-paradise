# CI_GPT_WORKER_SIMULATION — actual API client

Central provider main runs only the test client on spinal-relay. No
Lean/Lake/kernel audit, Docker commands, source/flag commits, proof
publication or manager installation in CI. The API is loopback
127.0.0.1:19438, on the already authorized Netcup host. This tests
the real transport, not public TLS or GPT external-client access.

Explicit immutable event only: ops/netcup-gpt-smoke/events/ID.json
as sole added path in a main commit. PROBE mode checks real status
without authentication (401), then with dedicated credential if
configured (404 for unknown request or 503 blocked if manager
unavailable). No synthetic server, fake successful result or proof
promotion. No token => authentication gate only. Unreachable => fail.

RUN mode requires a separately authorized, initially unassigned
Leaner_08 and a dedicated external smoke project/branch smoke/NAME
(not provider main, which never holds Lean proof payload). The
administrator supplies an approved assignment digest, expected
contract, exact baseline source inventory, old scope/fences and
environment lock. Do not infer these from fixture values. The
manager must authorize that precise assignment and reserve that
lane for the smoke principal; no real project reset. Supply a
dedicated test-principal Bearer secret SPINAL_SMOKE_TOKEN (not
root or a general GPT worker token) and scoped read-only GitHub
token SPINAL_SMOKE_GIT_READ_TOKEN for that external repository.
Store secrets outside Git/chat. Do not share production tokens.
No extra public API endpoint. The test uses RESET_TARGET, FEED
and STATUS only.

Canonical locked endpoint fixture, for the external smoke project:
SpinalSmoke/Endpoints.lean must define namespace SpinalSmoke,
A : Prop := ∀ p q : Prop, p ∧ q → p and
B : Prop := ∀ p q : Prop, p ∧ q → q.
The designated declaration is SpinalSmoke.bridge : A → B.
The baseline and assignment must be authorized and audited by
the manager before the CI event. The worker derives a proof from
the event's reproducible seed; the seed changes local helper
names and 1–4 constructive steps, never the locked proposition.
Source is generated in memory, not committed to provider Git.
The manager verifies actual source inventory and executes Lean
independently; CI sends only canonical hashed packets.

On BRIDGE-CLOSED, verify exact authenticated API status binding,
source and flag commit/tree, branch current head, metadata-only
flag diff, actual remote flag bytes/hash, and evidence references.
Persist a compact observation receipt as Actions artifact. This
is observer evidence only, not an independent kernel/receipt
signature audit. A timeout, unavailable manager or missing
authorization blocks; no local compilation, automatic resets,
retry with new IDs, fake closure or branch mutation.

The current frontend and manager are not yet verified/installed.
The first PROBE generates a fresh recorded 48-bit seed and exact source
hash without submitting proof code. It is deliberately nonmutating. RUN is prepared but
not authorized by the empty assignment fixture; supply an actual
external project branch and manager-issued assignment separately.

For newly adopted v1.15 the smoke RUN assignment must resolve to the
branch-bound registration object defined in provider/LEANER_BRANCH_BOUND_IDENTITY_LOCK.md. The
existing event's repository/branch must match the approved manifest;
a reset receipt must echo its exact assignment digest. No new wire fields.

# SPINAL native v3 API candidate — locked implication profile

Actual HTTP ingress and typed Unix-socket transport source, NOT deployed.
The legacy v2 smoke API, its credentials, and its port 19435 are unchanged.
Candidate v3 binds unprivileged loopback port 19436; only an administrator
may route the two approved public paths through the existing TLS proxy
after verification. No additional public endpoints or arbitrary shell.

Public API: POST /api/v1/feed (COMPILE, LOAD_THEOREM, REGISTRY_QUERY)
and GET /api/v1/status/{request_id}. COMMIT is intentionally absent for
NATIVE_LOCKED_AUTO_CLOSE: the authoritative detector triggers closure.

Production credential records map independent high-entropy Bearer token
SHA-256 digests to a principal and one lane. Generate tokens outside Git
and chat, store digests in an administrator-provisioned file; never reuse
smoke or legacy relay credentials. The frontend has no Git/Docker/Lean
authority, no work queue, no candidate files, no persistent proof status.
It checks typed input, canonical packet and exact UTF-8 source hashes,
limits request size and connections, and forwards authenticated identity
over a fixed restricted Unix socket. Invalid/missing manager => 503.
A lost response is ambiguous; poll the same request ID, never invent PASS.

## IPC manager integration (required, not installed)

The manager owns /run/spinal/native-manager.sock, with directory/socket
permissions allowing only the designated unprivileged frontend and manager
accounts. Both peers verify Linux SO_PEERCRED UIDs. Frame: 4-byte unsigned
big-endian length, followed by bounded canonical ASCII-escaped sorted-key
JSON bytes (UTF-8); max 1 MiB. Manager validates the envelope again using
manager_ingress(conn, frontend_uid, authoritative_dispatch). The manager
must additionally independently authorize principal, lane, current lease
and contract, immutable plan/source inventory/lock and actual container;
atomically deduplicate and enqueue using the ONE authoritative queue.
Never bridge v3 via a fabricated legacy artifact ID. Existing legacy
gateway accepts artifact references only, and is not the native adapter.
No new queue or status store in the frontend.

Dispatcher must implement the following before public exposure:

* COMPILE: bind canonical feed digest and packet digest to durable request,
  verify current generation/contract, reviewed plan, path authorization,
  actual previous bytes and resulting inventory, dependencies/cache and
  resource budget, then stage atomically and enqueue without waiting.
  Inline packet canonical encoding <= 512 KiB; larger transfers are blocked
  until an immutable native object transport is reviewed.
* REGISTRY_QUERY: authorize discovery scope even before a lease, no compiler;
  return bounded scoped data. LOAD_THEOREM: exact authorized idle lease,
  verify catalog/dependency closure, actual objects and lock, attach
  read-only; no hidden rebuild. No implicit registration or branch change.
* STATUS: lookup by original authorized principal/lane/request ID, no reuse
  of that ID across generations, reauthorize historical scope after release.
  Return monotonic sequence and redacted tail-15. A current lane allocation
  alone never grants historical access. Same feed digest is idempotent;
  different digest under same ID rejects. Query/load data must be bounded
  and access-filtered. Manager is responsible for log/credential redaction.
* BRIDGE-CLOSED: manager returns only after independently authenticated
  final receipt, actual published bytes and durable index satisfy v1.9
  locked implication protocol. Socket and response shape alone do not
  verify proof evidence. Include separate release state; persist result
  before teardown. No GPT poll or COMMIT is needed to trigger finalization.

The interface requires an injected authoritative_dispatch implementation;
no fake manager, success fixture, compiler adapter, lease allocator,
or deployment service is installed. No fallback to smoke or legacy
transport. Admission remains disabled. A public reverse proxy must
enforce TLS, request/body/connection limits and no access logs of bodies
or credentials, and pin the reviewed source revision. Review and verify
on the authorized Netcup host: missing manager rejection, bad auth,
cross-lane isolation, hash mismatch, idempotency, stale leases, authorized
status after release, valid queued request, closure evidence and fail-closed
cases. No local Lean/Lake/kernel or Actions compiler execution.

OpenAPI: openapi.json (candidate, separate from deployed smoke spec).
Credential file template: principals.example.json (empty, cannot start).

The manager status includes observed_at_utc, total_output_lines and
 earlier_lines_omitted alongside the tail and sequence. The frontend
 checks response consistency, not the actual receipt authenticity.
 The service-unit example is not an installer. Choose dedicated accounts,
 set MANAGER_UID explicitly and supply production credentials as systemd
 credentials; never expose a raw token or the manager socket to the public.

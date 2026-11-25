# SPINAL native v4 — four-operation frontend candidate

Read ../../../provider/LEANER_MINIMAL_API_PROTOCOL.md. Public surface:
GET /api/v1/status/{request_id}; POST /api/v1/feed;
POST /api/v1/reset_target; POST /api/v1/reset_local. Nothing else.
Lean toolchain exactly leanprover/lean4:v4.33.0.

The frontend validates typed JSON, UTF-8 code hashes, exact lane and
scope, expected workspace epoch, and authenticated Unix IPC peer UIDs.
It does not own a compiler, lease allocator, queue, registry, Docker,
proof checker, Git credentials or reset implementation. It forwards to
the authoritative manager only. A missing or incompatible manager
returns 503; never fake a reset or closed result.

Separate production credential template (empty, cannot start) and
systemd example; no installation or TLS routing performed. Loopback
19437, fixed /run/spinal/native-manager-v4.sock, IPC v2. Preserve v3
candidate and v2 smoke for old exact pins; no automatic fallback.
Manager must implement the reset and closure arbitration, independent
assignment authorization, epoch/generation fences, cache-only staging,
actual image verification, durable historical status and idempotence.
Reset removes unfinished mutable layers from active workspace, not
certified supply or required durable diagnostics. A recognized proof
must finish autonomous delivery before reset. The successful reset
response supplies a new active_workspace for the next code packet.
No local Lean/Lake or CI compiler execution. Runtime NOT_VERIFIED.

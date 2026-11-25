# Native v5 — SPINAL library frontend candidate

Five routes: GET /api/v1/status/{request_id}; POST /api/v1/feed,
 /api/v1/reset_target, /api/v1/reset_local, /api/v1/supply_identity.
See ../../../provider/LEANER_BINARY_LIBRARY_PROTOCOL.md.

Default profile uses exact Lean 4.33.0/core and approved bundled
libraries plus our own certified Mathlib-free binary supply. No Mathlib
mount or direct/transitive dependency in this profile. SUPPLY_IDENTITY
requests one exact canonical identity or a uniquely pinned authorized
alias (e.g. PNT, illustrative only). The manager must verify certified
objects, full closure, policy, actual read-only attachment and receipts;
returns import modules/name, displayed Lean type and new lock/epoch. No old proof rebuild.
Feed and resets bind current library lock. No source mutation or target
change from identity supply. Resets restore their original baseline
attachment locks without deleting shared library objects.

Unprivileged frontend (loopback 19438), separate production principals,
mutual peer UID checks over /run/spinal/native-manager-v5.sock, IPC v3.
Manager dispatcher and actual library loader not supplied. No fake
success, no second queue, no automatic legacy fallback, no deployment.
No actual PNT entry is asserted. Admission remains disabled.

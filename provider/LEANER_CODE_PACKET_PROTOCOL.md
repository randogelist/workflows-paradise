# SPINAL_CODE_PACKET_V1

## Branch-bound JSON submission

The authenticated assigned project branch in X defines the Leaner's
mathematical job. All governed Actions remain in workflows-paradise/main.
The independent Netcup manager owns the compiler and routes exact requests
to the designated persistent Docker container. No routine source commit
in X is required after the reviewed amendment transport is deployed.

The primary source representation is a UTF-8 JSON code packet, optionally
carried inside a bounded ZIP/Actions artifact. The packet supplies explicit
add/replace/delete operations for complete Lean files; assemble a cutout
into its complete target file before submission. Hash the exact UTF-8
bytes without normalization or newline insertion. Each operation carries
the expected prior hash (null for add) and new hash and code (both null
for delete). No implicit deletion. No scripts, binary writes, Lake
configuration/toolchain changes, path traversal, symlinks or external
dependency edits through this packet. Only paths independently authorized
by the reviewed plan may be amended.

The packet binds request_id, canonical complete lease_sha256 (including
generation), previous and resulting source inventory hashes, exact
environment lock, toolchain, CACHE_ONLY dependency mode, files, and cmd.
cmd is a fixed structured enum and module list:
  CHECK [one module]
  BUILD [1..20 unique exact modules]
  NATIVE [1..20 unique exact modules]
The manager resolves and verifies exact module identity, then invokes the
reviewed worker wrapper using a fixed argument vector. For BUILD use
explicit Lake module targets (+MODULE:leanArts), not ambiguous library
or executable names. Native uses the verified c and c.o facets. The
current wrapper and backend need integration/review for this requirement.
No arbitrary shell, executable path, flags, environment variables,
Docker commands, lake update or automatic hydration. Control, status,
FINALIZE and ABORT stay separate authenticated operations.

The existing spinal-work-request-v1 schema stays unchanged. Under this
new artifact-overlay profile, overlay_sha256 identifies exact inner JSON
packet bytes and overlay_ref identifies the actual central artifact.
Independently authenticate the outer archive and its provenance before
extracting its sole declared packet member. source_commit/tree identify
the authorized exact project baseline; source_inventory_sha256 identifies
the resulting candidate source inventory. plan_sha256 binds the exact
separately reviewed plan bytes, not self-authorized commands. Resolve
the full current inventory map of project-relative paths to SHA-256 hashes
using the same canonical encoding on both sides: sorted keys, comma/colon
separators, ASCII JSON escaping, UTF-8, no final newline. Record unchanged
source/config files as well. The host must independently verify actual
file bytes, the baseline, authorization and the plan. Reject incompatible
inventory conventions; do not reinterpret historical receipts.

For large packets, use an immutable artifact reference; no oversized
inline control JSON. The existing gateway control limit is 1 MiB. A
future inline packet channel must fit the entire envelope; the proposed
initial inline packet limit is 512 KiB. The artifact-mode candidate has
32 MiB packet, 8 MiB per file and 256 amendment limits. These are proposed
reviewable byte/count bounds, not a line-count ceiling. Apply administrator
approved archive compressed/expanded, member, workspace, disk and CPU/RAM
quotas. No new transport is live from this specification. An operational
mailbox commit may retain code in the provider Git history if code is
included there; do not call that ephemeral. Prefer reviewed artifact or
direct submission when available.

## Listener and transactional staging

The independent manager receives an authenticated request through the
existing gateway and its durable queue. It checks registry/lease/session,
source and plan, watchdog preflight and CACHE_ONLY dependency closure.
The container receives a manager-approved command, not an externally
reachable public listener or host/GitHub credentials. Serialize source
amendments with the exact execution and compare-and-swap the previous
inventory. Stage a private candidate snapshot, validate all content and
resulting inventory, select atomically, then invoke the compiler. An
identical request ID/payload is idempotent; conflicting or stale requests
reject. Never mutate a running snapshot or shared caches. Preserve the
submitted bytes, previous candidates, Last-Good and durable diagnostics.
One outstanding request per reservation; up to three preparation targets.

The designated central CI observer relays bounded matching sequenced
status, current module/diagnostic location when observed, exit reason,
cache and watchdog events, candidate inventory and exact result reference.
Live job logs only if actually accessible; otherwise use authenticated
status snapshots. Prompt terminal results; soft adaptive 300-second GPT
polling and independent watchdog unchanged. No continuous background GPT
or manual shell dispatch requirement once adapters are deployed.

## Implementation boundary

templates/LEANER_CODE_PACKET.json and LEANER_CODE_PLAN.json are fixtures.
ops/netcup-containers/candidate-v1/manager/code_packet.py is a pure
validation/planning candidate. It validates bytes and inventory transitions
against caller-verified lease, work and reviewed plan, and returns fixed
wrapper operation data. It writes no files, extracts no ZIP, starts no
process and authenticates no caller. The manager must establish all trust
and enforce actual paths, snapshot staging, fencing, atomicity, watchdog
control and resource quotas. No live listener/overlay installation,
compilation or admission is implied. No local Lean/Lake/kernel execution.

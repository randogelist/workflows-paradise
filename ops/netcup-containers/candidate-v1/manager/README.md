# Independent Netcup manager — lifecycle candidate

This increment implements a root-owned local Unix-socket service and the
existing gateway's backend_call executable interface, plus the actual Docker
idle-container lifecycle primitive. It is staged under provider v1.6.0 and
does NOT change the protocol or downstream pins.

The control process spinal-control is the only accepted socket peer
(SO_PEERCRED). spinal-runner gets neither this socket nor Docker privileges.
The independent manager is privileged solely to control Docker; its fixed
argument vectors are not a shell RPC. The candidate installer writes
root-owned files, leaves the service stopped and does not change the
existing gateway config or its authentication. Do not run installation in CI.

The example config has no image ID/digest, smoke disabled, admission false.
An administrator must identify the existing Linux amd64 image, verify its
origin and exact Lean v4.33.0 toolchain, and populate the image metadata.
RepoDigest plus config ID is only a metadata check, not Lean verification.
Local-only exported images require a separately reviewed locking path.
The candidate refuses inherited Docker VOLUMEs and unpinned image IDs.

After separate review and explicit administrative authorization, the
administrator can use manager.py admin-smoke on Netcup with smoke_enabled
true. This creates a uniquely named isolated IDLE ONLY container, verifies
its actual image, labels, user, mounts and key sandbox limits, starts it,
observes running state, stops/removes that exact ID and retains its private
workspace and durable state.json. No compiler is run; no live registry
reservation is made; no automatic smoke run or deletion occurs. Ambiguous
results retain metadata and require manual reconciliation. The smoke
container has a bounded tmpfs, 512 MiB memory, 0.5 CPU and 64 PIDs.
The actual compiler-container workspace, quota, exact toolchain and
dependency attachments are NOT implemented by this idle-only smoke.

The service speaks one bounded newline-delimited JSON request per socket:
operation (probe/acquire/release/work), worker_id, payload. This matches
gateway.py backend_call's client invocation and JSON input. Stage-1 probe
returns NOT_READY, even if Docker metadata matches. The existing gateway
requires READY plus verified capabilities, so it correctly refuses admission.
All live acquire/work/release calls reject. Do not set admission_enabled
in control.json or set a backend adapter to claim accessibility. There is
no supported configuration switch to enable live admission.

Next increment: independently authenticated source and plan staging, exact
lease and monotonic generation records, project-specific immutable dependency
mounts, bounded persistent workspace storage, fixed compilation and native
packaging execution, work/result reconciliation, session and exit control.
Actual acquisition must bind the entire lease and environment and reuse a
single persistent container; actual release must reconcile the compiler and
preserve candidates. Finalizer, signed receipts and independent replay remain
separate gates. No proof result is implied by successful idle start/stop.

Static validation only: review tests and run AST/shell syntax checks;
runtime installation, idle smoke and Lean/native checks require the
authorized Netcup host. No local Lean or Lake. No CI compilation.

## Watchdog policy candidate (provider v1.6.2)

watchdog_policy.py defines pure decisions for cache-only preflight, matched
host observations, suspected output hints and cancellation reconciliation.
It is not called by manager.py; no collector, watchdog thread, process-tree
termination, durable cancellation ledger or response publisher is deployed.
See ../../../../provider/LEANER_WATCHDOG_PROTOCOL.md and test_watchdog_policy.py.
Admission stays disabled. Integrate only after reviewed host-side evidence
and actual termination controls are available.

## Compact status API candidate (v1.6.5)

status_api.py provides bounded tail-15, code packet validation projection,
Check Run update payload and checked readback helpers. The host collector,
authentication, redaction, publisher and gateway integration are pending.
See ../../../../provider/LEANER_API_PROTOCOL.md and test_status_api.py.

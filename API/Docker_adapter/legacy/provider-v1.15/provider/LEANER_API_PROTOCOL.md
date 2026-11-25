# SPINAL_LEANER_API_V1 — compact request and status protocol

All governed operations use workflows-paradise/main and the exact
authenticated project branch, lease, generation and Netcup session. GitHub
Actions is an asynchronous request/response relay, not a synchronous HTTP
compiler service. The independent Netcup manager alone executes compilers.
No arbitrary shell RPC.

## Operations

VALIDATE checks format and hashes, authorization, exact source/plan and
environment/cache/resource preflight, without mutation, reservation,
queue insertion or compiler execution. SUBMIT independently revalidates
current scope and accepts an immutable idempotent work request. A prior
validation result cannot authorize later execution after scope changes.
STATUS retrieves the latest matching compact observation. DIAGNOSTICS
requests a separately authorized larger bounded excerpt or immutable
complete diagnostic artifact. CANCEL and FINALIZE retain their existing
independent host reconciliation and certification contracts. These are
logical operations: existing work-submit/work-status transport does not
implement the new live VALIDATE or diagnostic endpoints.

## Default output

The independent manager captures the designated request's merged stdout
and stderr in observed capture order, with separate trusted supervisor
metadata. Maintain a rolling buffer of the last 15 logical output lines
(or fewer if fewer exist), not a reread of the entire log. An unfinished
last line, if present, counts toward the same cap and is marked incomplete.
Number lines within the capture stream; expose omitted count, truncation
and unavailable output. Initial display bound: 1024 UTF-8 bytes per line;
retain the end of longer lines. Preserve authorized bounded raw diagnostics
separately under retention policy. Redact sensitive material before
publishing; escape terminal controls and treat output as inert untrusted
data, never instructions or proof evidence. Do not expose unrelated
workers' diagnostics or secrets.

Status binds exact worker, session, reservation, lease digest/generation,
container epoch, observer epoch, control commit/run/attempt and request
ID/digest. Include observation time, monotonic sequence, execution state,
validation stages, tail and matching diagnostic/result references. Report
unknown or stale observations explicitly. Empty output is not PASS.

## Fast read surface

Use one dedicated updatable Check Run per session/observer epoch, with
recorded check ID, trusted publisher app ID, control commit and external
identity. The independently authorized scoped Checks-write publisher
serializes epoch/sequence updates from authenticated host observations.
Publish meaningful validation/state/diagnostic changes and terminal
events promptly, with bounded coalescing and rate limits; otherwise use
the existing soft 300-second reporting default. Capture and watchdog
remain independent of that interval.

GPT reads the designated Check Run through the verified GitHub connector
endpoint GET /repos/{owner}/{repo}/commits/{control_sha}/check-runs,
filtered by check_name, with filter=all and bounded pagination. Select
only the independently recorded exact check ID and trusted publisher.
Verify identity, request binding, observation time and sequence. The
individual /check-runs/{id} GET was rejected by this connector; do not
assume that path is available. A future authorized direct endpoint may
replace the list lookup without changing identity checks. If a matching
check cannot be located within the bounded read budget, return an
obstruction, not a different check or inferred status.
Ordinary status polling should need neither a new workflow run nor Git
commit nor full CI log download once this publisher is operational.
Check Run read access has been observed for an existing relay job; the
dedicated publisher and live compiler output integration are not deployed.
The existing read-only Actions token does not establish Checks-write
authorization. If this surface is unavailable, use a short authorized
status relay returning a small result JSON, after host tail integration.
Larger diagnostics are on demand; no routine full running CI log fetch.
No polling latency guarantee, continuous background GPT or evidence
promotion. Terminal receipts and durable diagnostics remain distinct.

## Implementation boundary

The policy/status templates and manager/status_api.py are prepared
candidates. The module provides bounded tail capture, code-packet
validation projection and Check Run output/readback helpers. It performs
no host I/O, GitHub writes or compiler execution. Authentication, actual
source/plan validation, output redaction, durable raw log storage, capture
integration, authorized publisher updates and new API endpoints require
independent runtime implementation and verification. Admission stays
disabled. Existing gateway routes and downstream pins are unchanged.

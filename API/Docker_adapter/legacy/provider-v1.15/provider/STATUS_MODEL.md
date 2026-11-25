# Status model

## Candidate and work states

### `SOURCE_CANDIDATE`

Source exists. No matching external compiler evidence.

### `NETCUP_WORK_PASS`

A mutable warm Netcup workspace accepted the candidate. This is diagnostic and iterative evidence only.

### `TRIGGER_READY`

The candidate mathematics, exact source revision, target, and audit surface are fixed.

## Finalization and publication states

### `NETCUP_FINAL_PASS`

A clean exact-source Netcup finalization compiled and audited the exact commit and produced an immutable authenticated package.

### `CI_PUBLISHED_BINARY`

For legacy CI publications under their recorded provider revision: GitHub verified final receipt, source and binary hashes; a quarantined artifact passed matching authenticated independent Netcup clean-container replay; the unchanged inner package and replay evidence were published as the final artifact, whose identity and digest were recorded. A quarantined upload alone is not this status.

### `FROZEN_UNCONDITIONAL`

An exact bridge has a matching certified published package, exact type, canonical endpoints, accepted axiom surface and no unresolved mathematical premise. The applicable profile determines publication and audit evidence: legacy pinned CI requires its recorded replay/rebuild evidence; NATIVE_COMPILE_ONCE requires authenticated initial Netcup certification and actual published byte readback, not a CI job. Historical evidence retains the exact provider version under which it was certified; do not silently reclassify it as having new replay evidence.

### `SPINE_FRAGMENT_VERIFIED`

One or more frozen modules have been imported and composed in a separately audited external build.

### `SPINE_SEALED`

All required bridges are frozen and the exact integrated root has passed final publication and audit.

## Invalid promotions

These implications are forbidden:

```text
prepared -> work pass
work pass -> final pass
final pass -> published binary
published binary -> frozen bridge without exact contract
all bridges frozen -> sealed Spine without integrated audit
```

## Session state is not proof evidence

STARTING, ACTIVE, DRAINING, FINALIZING, FINAL_PASS_READY, PUBLISHING,
REPLAYING, FAILED_RETAINED, ABORT_READY and release states are operational
phases only. Detached, timed-out or cancelled CI observers do not unregister.
Normal exit retains the slot until indexed unconditional closure; explicit
safe abort can release without evidence promotion. See
[session protocol](LEANER_SESSION_PROTOCOL.md).

## Container heartbeat and polling

Container status, heartbeat age, Check Run state/color and periodic relay
responses are operational only. STALE indicates missing or delayed observation,
not proof failure/success or a confirmed GitHub CI timeout. Only verified
current timeout evidence authorizes the existing timeout-release procedure.
Five minutes is a soft polling default, not a mandatory wait or proof gate.

## `NETCUP_PUBLISHED_BINARY` (native v1.8.0)

The trusted Netcup publisher has verified the initial final-pass receipt,
actual unchanged published bytes and durable location/index under
COMPILE_ONCE_PROTOCOL.md. This is distinct from CI_PUBLISHED_BINARY.
A native observer's failure/timeout cannot release a lease. Historical
legacy sessions retain their prior verified timeout and evidence rules.

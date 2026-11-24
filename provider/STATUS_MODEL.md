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

GitHub verified the receipt, source hashes, and binary hashes, then published the unchanged Netcup package.

### `FROZEN_UNCONDITIONAL`

An exact bridge has a matching published package, exact type, canonical endpoints, accepted axiom surface, and no unresolved mathematical premise.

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

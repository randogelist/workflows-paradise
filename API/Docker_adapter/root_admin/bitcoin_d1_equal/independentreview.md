# Independent static review

Status: STATIC REVIEW COMPLETE; NO UNRESOLVED STATIC BLOCKER IDENTIFIED.
Runtime status: AUTHORIZED NETCUP VALIDATION AND BENCHMARK PENDING.
This document records static inspection only. No local
compilation, code execution, benchmark, or test has been performed. Runtime
validation belongs exclusively to the authorized Netcup execution and its
authenticated receipts.

## Scope

Review the fresh difficulty-one Bitcoin comparison for exact distinct-candidate
attempt accounting, sound family exclusions, serialization and target checks,
and execution/receipt boundaries. This review does not establish a Lean theorem,
a measured improvement, or successful remote execution.

## Required accounting invariants

- Each completed arm evaluates exactly 2^32 distinct fresh header candidates.
- Sixteen shards have exact, disjoint template identifiers and equal quotas.
- Every individually evaluated SHA256d candidate contributes one attempt;
  certificate work has separate counts and time.
- Certified family members are not counted as individually attempted hashes.
- UNKNOWN never excludes a candidate or reduces the requested attempt quota.
- Both arms continue after hits; first-hit position is observational only.
- Seeded schedules are bijective over their declared domains. Truncated prefixes
  have no repeats. Overflow templates have fresh, globally distinct identities.
- Quota exhaustion, a failed preflight, output truncation, timeout, or a partial
  shard cannot produce a completed aggregate.

## Header and target invariants

- Version, previous block, time, nBits, and nonce use Bitcoin's exact 80-byte
  header layout. Numeric fields and nonce are serialized little-endian.
- Benchmark Merkle roots are derived from fresh coinbase transactions. Published
  genesis/block-one nonces are correctness fixtures only.
- Common base header templates are fixed before arm evaluation and do not depend
  on observed output. All observed benchmark template prefixes are distinct.
- SHA256d raw digest bytes are interpreted as a little-endian 256-bit integer.
- Acceptance is inclusive and uses the complete target 65535 * 2^208. Merely
  checking 32 leading zero bits is insufficient at the 0xffff boundary.
- Prefix-cached hashing agrees with a one-shot reference; winner headers insert
  the actual nonce explicitly if the hash context does not mutate its header.

## Abstract certificate invariants

- The family is the aligned numeric nonce interval [base, base + 2^free_bits).
  In the primary experiment free_bits is 16 and base's low 16 bits are zero.
- Numeric nonce masks are byte-swapped into the SHA message word, matching the
  little-endian serialized nonce and SHA's big-endian message-word loading.
- Known-zero and known-one masks never overlap. All transfer functions retain
  every concrete outcome; losing correlations can only introduce UNKNOWN.
- Addition enumerates all permitted carry states and drops only the final
  modulo-2^32 carry. Logical shifts insert known-zero bits. Complements and
  rotation use unsigned 32-bit semantics without undefined shifts.
- For the final SHA compression, e after 61 rounds is the pre-feed-forward h
  after 64 rounds. D1 requires e61 = 0xa41f32e7.
- A certificate succeeds only if a known bit contradicts that necessary value.
  Saturation, budget exhaustion, unsupported inputs, or inconclusive masks
  return UNKNOWN.
- Runtime preflight should independently cover singleton exactness, cached SHA
  fixtures, target boundaries, and exhaustive members of small nonce cubes.

## Execution and evidence invariants

- Only the designated authenticated Netcup relay executes compiler or benchmark.
- The Docker image is pinned and already cached; pull is disabled. The workload
  is unprivileged, has no network or host mounts, drops all capabilities, uses
  no-new-privileges, and has bounded memory, processes, CPU, and temporary space.
- Root-job requests use fixed absolute executables and immutable request IDs,
  with canonical body <= 32768 bytes and timeout <= 600 seconds.
- Read-only status never creates or retries a missing/unknown job. An unchanged
  ID cannot be rebound to a changed source, manifest, worker, or command.
- Live activation is checked before submission. Closed prior requests, provider
  profiles, source pins, and historical jobs remain untouched.
- Result acceptance requires authenticated native success, zero exit status,
  no timeout, no truncation, and exact request/source/protocol/worker binding.
- Worker and compiler identity, binary hash, result hash, and source revision
  are preserved in the evidence. Winning headers are independently rehashed.
- Aggregate validation requires all distinct shard IDs and all exact per-arm
  counts; it must not infer successful counts from requested quotas.
- Published conclusions distinguish a static review, remote preflight, completed
  benchmark, and statistical evidence. About one expected D1 hit per arm cannot
  establish a small improvement in hit probability.

## Findings

### SHA and abstract certificates: statically inspected

The current `d1_sha.c` and `d1_sha.h` have no identified static blocker. The
complete inclusive target comparison has correct byte order. The cached
midstate, inner suffix padding, outer padding, feedforward, numeric nonce mask
byte swap, and e61 gate use consistent word conventions. The known-bit Boolean
and carry operations are conservative, and an all-unknown state can safely
return UNKNOWN. The authored remote preflight covers historical fixtures,
cached/one-shot equality, singleton gate exactness, small-cube inclusion, and
target boundaries. None of those preflight checks has been executed locally.

### Worker: initial static inspection

The worker uses fixed manifest filenames, checks unprivileged UID and expected
container hostname, restricts shard IDs, and bounds stages to 35 seconds for
compilation, 25 seconds for preflight, and 500 seconds for the benchmark. Its
240000-byte output-record ceiling fits the root API's retained-output limit.

Two initially reported improvements are present in the current worker:

- Selfcheck acceptance compares the complete expected record.
- Decompression is bounded during expansion, with incomplete and trailing
  compressed streams rejected.

### Driver and protocol: statically inspected

The current `main.c` and `protocol.md` have no identified static blocker. The
100-byte coinbase layout, fresh raw Merkle root, complete header serialization,
and exact target conventions agree. Both seeded mappings are bijective on
their declared domains, candidate regions are disjoint, and at most eight
whole regions can be excluded per template. The 2^26 point quota therefore
cannot exhaust a template under these constants. The retained overflow mapping
is also disjoint from all nominal IDs and across bases, arms, and overflow
indices. Every primary `d1_hash` call is immediately accounted, and neither a
hit nor a winner-record-capacity failure stops the attempt quota. Any such
capacity failure invalidates the completed receipt. Timers include setup and
certificate work. The minimum and winner witnesses use the actual candidate
nonce. Validation hashes are explicitly outside the common primary budget.

### Relay and workflow: statically inspected

The new relay pins all new source files and the reused helper files, checks the
live activation before new submissions, and generates sixteen separate fixed
request IDs. The inspected pinned `Client.observe` and `Client.saved_job`
implementations check authenticated native request ID/body hash, state, output
shape, server revision, and execution flags. Read-only aggregation cannot
submit a missing job. The Docker command disables pulling and networking, has
no host mounts, drops capabilities, uses an unprivileged identity and a
read-only root filesystem, and bounds resources. The workflow is restricted to
the provider repository/main, uses the Netcup runner and immutable action
revisions, and serializes shards. The aggregate requires one identical binary
digest across all sixteen shards.

The reported relay/workflow follow-ups are present in the inspected revision:
the relay compares the complete selfcheck record and rejects a nonfinite or
out-of-range worker duration; worker/receipt environment fields include
libcrypto's OpenSSL version, CPU model/count, affinity IDs, process/thread
counts, the fixed Docker CPU quota, and uncontrolled other host load; artifact
names include the workflow attempt so recovery does not collide with an older
attempt. These metadata additions do not change the common measured budget.

The final inspected payload adjustment carries fixed C/verifier files and the
protocol digest into the worker, while retaining the complete protocol in the
source/evidence bundle. The relay reads the exact pinned protocol, validates
its digest against the request, includes that digest in the authenticated
native request body, and requires the same digest in the worker receipt. The
worker validates its digest field and writes only fixed code filenames. This
preserves protocol binding while reducing the request payload; the relay still
enforces the actual 32768-byte canonical-body limit before submission.

### Independent verifier: statically inspected

The current `verify.py` has no identified static blocker. It requires the exact
eight chronological rows per shard, exact actual quotas and integer types,
successful validation flags, zero hidden probes/repeats, complete winner
records, and fixed certificate limits. Fresh coinbase/header reconstruction
matches the C serialization by inspection. Independently expressed Python
permutations and skipped-region rank mapping match the frozen schedules. All
reported winners and minimum witnesses are rehashed from complete headers and
checked against their nonce ranks. Minimum, exact-target hit, secondary
diagnostic, first-hit, and winner records must be mutually consistent. Aggregate
validation requires all sixteen distinct shards, both rows for every nominal
template, and distinct observed 76-byte prefixes for all 64 templates.

Verification explicitly records its limits: it does not replay every point,
independently establish the global minimum, or independently reprove region
certificates. Those claims depend on the inspected executable, its remote
preflight, and the authenticated source/binary/execution binding. The measured
comparison is a functionality/timing pilot; its expected hit count is too low
to support a small predictive-enrichment claim.

## Static conclusion and remaining evidence

For the inspected SHA, driver, independent verifier, worker, relay, protocol,
and workflow sources, no unresolved static blocker has been identified. The
initial parsing, selfcheck-binding, metadata, and recovery-artifact findings
have been addressed in the inspected sources. No benchmark logic was changed
by this reviewer, and no compilation, program run, hash computation, or test
was performed locally.

This is not a runtime PASS, a formal proof, or a measured mining improvement.
The authorized Netcup run must still supply successful compilation and
preflight, complete equal-budget shard receipts, verified request/source/
binary/result bindings, and the final published evidence bundle. Failure,
timeout, truncation, missing shards, or contradictory evidence must remain a
failure or obstruction rather than being promoted to completion.

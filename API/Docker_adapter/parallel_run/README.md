# Test03 concurrent execution

Current source amendment: FEED no longer requires microgoal metadata. The three
microgoals belong to GPT reasoning. Legacy metadata remains accepted without a
goal-count or plan-state gate. This candidate is separate from the frozen run
below; its deployed containers and historical evidence retain their exact pins.
The [isolated Netcup contract regression](last-feed-contract.json) passed 129 checks
at provider `428afdb925e14f4cf8f4475a87a73d01c41da6c4`. It used compiler transport test doubles and executed no
Lean. This validates API acceptance and retained gates, not a new proof cohort.

Status: **PASS** for `TEST03-RUN-20261126-01`. The
[retained execution evidence](last-e2e.json) records **1337 passing checks**:
11 cohort checks and 221 checks for each of six workers. All **72 FEED submissions**
completed. Each worker obtained its matching dual-compiler lock, stored an
18,698,240-byte archive, imported the binaries on a fresh compatible worker
without recompiling the target, and reached `PUBLISHED` before its first STATUS
request after the final feed.

The executed provider is `5cb295ab4a32e0bab7da32e9020994b3afb31dbd`; the executed
Testboke consumer is `c73ac5a339d0cae49635eadad7cc52ac0bdd6ad4`.

| Verified phase | Elapsed time | Netcup relay run |
| --- | --- | --- |
| Revised resource probe | 45.178 seconds | [45758202457](https://github.com/randogelist/workflows-paradise/actions/runs/45758202457) |
| Execution deployment | 355.714546 seconds | [45758393560](https://github.com/randogelist/workflows-paradise/actions/runs/45758393560) |
| Six-worker end-to-end test | 406.067199 seconds | [45759086598](https://github.com/randogelist/workflows-paradise/actions/runs/45759086598) |

The end-to-end duration includes the deliberate **360-second no-STATUS interval**.
The six actual source-compilation processes for final-batch compiler 1 overlapped
for **1.887 seconds**. Audits were serialized on the common file lock; the 12 final
compiler audits and six fresh-import audits have nonoverlapping recorded lock
intervals. All six locks preceded the first stored artifact, and delivery remained
serial. Publication followed each final feed by 70.910003–336.358546 seconds.

Root-collected parent-cgroup counters showed zero deltas for `oom`, `oom_kill` and
`oom_group_kill` during the end-to-end test under the 12 GiB aggregate limit. This
observes the tested cohort, not arbitrary six-worker proof capacity or a complete
lifetime memory peak. The existing Test02 fault suite was not repeated.

The publisher receipts verify remote source, manifest and complete binary bytes
for all six result commits. Separate independent GitHub readback passed 358 checks of refs, parents, tree
chains, modes, diffs, source/manifest bytes and receipt digests; its verdict is
retained in `last-e2e.json`. Archive SHA256 remains supported by the authenticated
Netcup full-byte readback; the independent verifier did not download archives.
The one-time root dispatch is disabled after the completed run; retained runtime
state and reports remain available. Artifacts remain `UNVERIFIED` and ineligible
for certified supply.

The [initial failed probe and read-only diagnosis](preflight-attempt-01.json) are
retained as history. That earlier source compilation passed, but its audit hit
the 1024 MiB Lean heap limit and exited `-6`, with no observed cgroup OOM. The
verified revision keeps source heap 1024 MiB, uses audit heap 4096 MiB, serializes
audits and raises each compiler-container maximum to 4 GiB. Its replacement
probe passed before the setup services were replaced.

The profile is `TEST03_PARALLEL_EXECUTION_V1`; the first run is
`TEST03-RUN-20261126-01`. The API reuses the frozen Test02 wire and evidence
validators, with separate execution policy, state and registration identities.
The `test03-execution-policy-v1` policy freezes the run ID, slot, worker, exact
provider commit and exact Testboke admission branch/base, with
`execution_enabled:true`. One slot accepts one registration for the entire run.
The same registration request can be replayed; a different request cannot reopen
a completed slot. Later cohorts require a new run ID and state directory.

| Slot | Worker | API | Admission branch |
| --- | --- | --- | --- |
| 01 | `test03-worker-01` | `127.0.0.1:19460` | `Test_branches_01` |
| 02 | `test03-worker-02` | `127.0.0.1:19461` | `Test_branches_02` |
| 03 | `test03-worker-03` | `127.0.0.1:19462` | `Test_branches_03` |
| 04 | `test03-worker-04` | `127.0.0.1:19463` | `Test_branches_04` |
| 05 | `test03-worker-05` | `127.0.0.1:19464` | `Test_branches_05` |
| 06 | `test03-worker-06` | `127.0.0.1:19465` | `Test_branches_06` |

Execution state is new under
`/opt/spinal-test03/executions/<run_id>/workers/<slot>`. Each slot has separate
SQLite state, tokens, environment metadata and delivery history. Deployment
replaced the setup services using these six ports while retaining the setup
state and receipts. The frozen Test02 services, source and evidence remain
unchanged. No setup registration is promoted or reused as an execution result.

Admission requires a successful Netcup resource probe of the genuine
compiler/audit pair with a **4 GiB** compiler-container maximum, **1024 MiB**
source-compilation heap and **4096 MiB** audit heap. The recorded revision passed
that probe. Resource preflight, twelve-container deployment, and the end-to-end
run use separate authenticated root jobs, each bounded to 600 seconds. The
resource preflight may use up to 540 seconds and completes before ready setup
services are replaced.

Each compiler mounts the same root-owned coordination file read-only and takes
an exclusive `flock` before starting an audit. Source-compilation processes do
not take that lock: the test still requires measured overlap of six actual
source-compilation processes, while audits are explicitly serialized. Shared
pinned toolchain and dependency bytes remain read-only, and each slot permits
one in-flight attempt.

The common `spinal-test03.slice` retains the **12 GiB aggregate** container limit.
A 4 GiB per-compiler maximum is not a reservation of that amount for each of six
workers. The root-side test must evaluate memory-event deltas during the actual
cohort before accepting end-to-end capacity; the recorded cohort passed this
check. Per-container probe success alone cannot establish six-worker capacity.
Delivery remains serial after all six locks.

Each Leaner registers through `RESET_TARGET`, waits for genuine `ARMED`, and
submitted twelve 25-line replacement batches carrying three microgoals under
the earlier frozen contract. The current candidate does not require those fields. Six
batches contain wrong Lean and six contain correct repairs, giving 72
submissions across the cohort in the recorded run. Each stream observes request-bound compiler
results through `STATUS` before advancing. Actual compiler process timings are
included in hashed receipts so overlap can be assessed from Netcup execution,
not inferred from concurrent client starts.

For each slot, compiler 1 and compiler 2 must both PASS for the same current
registration, attempt, source, container and environment. The API durably stages
the selected output bytes, atomically records one `success_lock` and queues one
finalization job. Missing, stale, failed or mismatched evidence cannot lock.

Delivery begins only after all six slots have locked and no compiler attempt
remains queued or running. Authenticated internal readiness observations bind
run, provider, registration, operation and payload digest. They do not count as
public `STATUS` requests and do not trigger compilation. Once the barrier is
satisfied, one global lock serializes the entire package, store, fresh binary
reuse and GitHub publication pipeline, including fetching the large job payload.
This prevents six simultaneous package jobs or consumers from competing with
active compilation.

A fresh binary consumer receives only the selected owned binaries and compatible
read-only toolchain, dependency and native-library mounts. It must import the
package without target source, target cache or target recompilation. The stored
archive bytes are then published to
`Test_branches_<slot>_result_<registration_uuid>` with verified remote readbacks.
Admission branches remain unchanged. Publisher and store credentials stay in the
host delivery services; Leaner clients use only the API.

After its final accepted FEED, each client waits **360 seconds without STATUS**.
The fixed observation deadline is 600 seconds, with a 180-second recovery
allowance. The report must show that publication occurred before the first
subsequent public STATUS arrival; the manager continues its work autonomously
during that interval. A timeout, healthy service, or client-side timer is not
publication evidence.

| Component | Responsibility |
| --- | --- |
| `api.py`, `shared.py` | Run/slot admission, real work queue, exact dual-pass lock and durable finalization |
| `compiler.py`, `Audit.lean` | Real Lean checks, target audit, process timing receipts and binary import |
| `delivery.py`, `install_delivery.sh` | Six-ready barrier, serial packaging/storage/reuse and verified Git publication |
| `resource_probe.py` | Netcup compiler/audit admission probe at the revised 4 GiB container limit |
| `deploy.py`, `deploy.sh`, `compose.yaml` | New execution state, pinned images, isolated workers and bounded resources |

All Lean, Lake and kernel work executes on authorized Netcup. Local checks remain
static; GitHub Actions relays authorized jobs and verifies returned receipts.
Produced artifacts remain `UNVERIFIED`. This test does not enable production
SUCCESS_SNAP, certified database admission or unconditional theorem supply.

# Test03 concurrent execution

Status: **PREFLIGHT_BLOCKED**; the revised candidate is **PREPARED_NOT_RUN**.
The initial Netcup resource preflight successfully compiled the target, but the
audit process exhausted its 1024 MiB Lean heap limit and exited with code `-6`.
No container/cgroup OOM was observed. Deployment stopped before replacing the
[verified six-worker setup](../parallel_lab/README.md); its services and state
remain intact. No execution-cohort FEED, lock, binary reuse or publication pass
has been established. [Failure and diagnostic receipts](preflight-attempt-01.json)
bind provider `d3d1d893a44bb7acffd81e6ebacb28a62f4c43d9` and consumer
`e5ffb25948e1fc882ef22c102eba8fa1d2fa9452`, including
[probe run 45756727738](https://github.com/randogelist/workflows-paradise/actions/runs/45756727738)
and the [read-only diagnostic run](https://github.com/randogelist/workflows-paradise/actions/runs/45757298166).

The next candidate retains a 1024 MiB heap for source compilation, raises the
audit heap limit to 4096 MiB, and serializes audit processes with an exclusive
file lock shared across workers. Its proposed 4 GiB compiler-container limit
has not yet passed the replacement Netcup resource probe. Successful target
compilation in the failed preflight does not establish a complete compiler/audit
pass or six-worker capacity.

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
replaces the setup services using these six ports while retaining the setup
state and receipts. The frozen Test02 services, source and evidence remain
unchanged. No setup registration is promoted or reused as an execution result.

Before admitting the six streams, a new Netcup resource probe must successfully
run the genuine compiler/audit pair with a **4 GiB** compiler-container maximum,
**1024 MiB** source-compilation heap and **4096 MiB** audit heap. This capacity
remains unverified. Resource preflight, twelve-container deployment, and the
end-to-end run use separate authenticated root jobs, each bounded to 600 seconds.
The resource preflight may use up to 540 seconds and must complete before the
ready setup services are replaced.

Each compiler mounts the same root-owned coordination file read-only and takes
an exclusive `flock` before starting an audit. Source-compilation processes do
not take that lock: the test still requires measured overlap of six actual
source-compilation processes, while audits are explicitly serialized. Shared
pinned toolchain and dependency bytes remain read-only, and each slot permits
one in-flight attempt.

The common `spinal-test03.slice` retains the **12 GiB aggregate** container limit.
A 4 GiB per-compiler maximum is not a reservation of that amount for each of six
workers. The root-side test must evaluate memory-event deltas during the actual
cohort before accepting end-to-end capacity; per-container probe success alone
cannot establish that the six-worker workload fits the shared envelope. Delivery
remains serial after all six locks.

Each Leaner registers through `RESET_TARGET`, waits for genuine `ARMED`, and
submits twelve 25-line replacement batches with exactly three microgoals. Six
batches contain wrong Lean and six contain correct repairs, giving 72 planned
submissions across the cohort. Each stream observes request-bound compiler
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

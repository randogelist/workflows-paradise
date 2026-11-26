# Test03 concurrent execution

Status: **PREPARED_NOT_RUN**. This candidate extends the verified
[six-worker setup](../parallel_lab/README.md) into a real Netcup test of six
concurrent Lean submission streams and automatic binary publication. Matching
execution receipts are required before reporting any compiler, concurrency,
lock, reuse or publication pass.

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

Before admitting the six streams, a Netcup resource probe must successfully run
the genuine compiler pair under the proposed **1536 MiB** compiler-container
limit. Resource preflight, twelve-container deployment, and the end-to-end run
use separate authenticated root jobs, each bounded to 600 seconds. The resource
preflight may use up to 540 seconds and must complete before the ready setup
services are replaced. The test then uses six independent API/compiler pairs
with shared pinned toolchain and dependency bytes mounted read-only. A single in-flight attempt is
allowed per slot. The common `spinal-test03.slice` provides a **12 GiB** container
envelope; per-container limits and controlled finalization also apply. Probe
success alone does not establish six-way compilation capacity.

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
| `resource_probe.py` | Netcup compiler-pair admission probe at 1536 MiB |
| `deploy.py`, `deploy.sh`, `compose.yaml` | New execution state, pinned images, isolated workers and bounded resources |

All Lean, Lake and kernel work executes on authorized Netcup. Local checks remain
static; GitHub Actions relays authorized jobs and verifies returned receipts.
Produced artifacts remain `UNVERIFIED`. This test does not enable production
SUCCESS_SNAP, certified database admission or unconditional theorem supply.

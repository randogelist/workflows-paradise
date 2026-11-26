# Test03 six-worker registration setup

Status: **SETUP_READY**. The [retained Netcup report](last-setup.json) records six
healthy API/compiler pairs and six simultaneous `ARMED` registrations, with all
**136 registration checks** passing. Deployment took **241.930811 seconds**;
registration verification took **3.32948 seconds**. FEED submissions, compilation
attempts, finalizations, success locks and binary publications all remained zero.

The verified runtime is pinned to provider
`a61094b28387b20e820de5f6aafdf566749f81a1` and executed Testboke consumer
`1edc3b1ce725565dbfbd9fadb22eeb01c8ae454e`.
[Relay run 45754538138](https://github.com/randogelist/workflows-paradise/actions/runs/45754538138)
completed successfully. The one-time root dispatch is disabled after this setup;
the services and registrations remain in place. This evidence establishes ready
registrations; concurrent proof compilation has not been tested.

The new profile is `TEST03_PARALLEL_SETUP_V1`. It copies the API and evidence
validators from frozen Test02 provider
`410c42874f5190621c570fe61872ce01f97b6afa`, then adds worker-specific admission and
an explicit setup-only execution gate. The original [Test02 lab](../lean_lab/README.md),
its running services, source pins and passing evidence remain frozen. Test03 reuses
the `testboke-real-lean-binary-v1` wire and Test02 receipt schemas; it does not
reclassify an existing Test02 result.

| Slot | Worker | Local API | Admission branch |
| --- | --- | --- | --- |
| 01 | `test03-worker-01` | `127.0.0.1:19460` | `Test_branches_01` |
| 02 | `test03-worker-02` | `127.0.0.1:19461` | `Test_branches_02` |
| 03 | `test03-worker-03` | `127.0.0.1:19462` | `Test_branches_03` |
| 04 | `test03-worker-04` | `127.0.0.1:19463` | `Test_branches_04` |
| 05 | `test03-worker-05` | `127.0.0.1:19464` | `Test_branches_05` |
| 06 | `test03-worker-06` | `127.0.0.1:19465` | `Test_branches_06` |

Each admission branch in `randogelist/Testboke` has a distinct exact commit pinned
by the assignment. Registration binds that base, the provider commit, CASE016,
prompt, worker, container, environment, dependency inventory and lease. A possible
future destination is `Test_branches_<slot>_result_<registration_uuid>`; registration
neither creates that branch nor advances the admission branch.

`RESET_TARGET` first returns `REGISTERING`. The separate authenticated delivery
service verifies the exact remote admission head and an absent result branch. The
API then rechecks the live compiler identity before recording `ARMED`. `STATUS`
exposes the registration binding, freshly checked compiler readiness, and actual
accepted-FEED, attempt and finalization counts. The setup client uses only
`RESET_TARGET` and `STATUS`.

`execution_enabled` must be `false` in the `test03-policy-v1` policy. The API rejects
`FEED` with `EXECUTION_DISABLED`, starts no compilation queue thread, and dispatches
no finalization jobs. Changing only the policy boolean cannot enable execution.
Startup also rejects state containing earlier FEED requests, attempts or
finalizations. A later execution stage requires a separately reviewed adapter and
assignment. Before enabling proof delivery, its fresh binary-reuse container must
also mount the shared `deps` and `native` directories read-only: the current
per-worker environment metadata directory does not contain those dependency
bytes. Execution admission and aggregate resource use then require Netcup
validation. `ARMED` here establishes registration readiness only.

| Component | Responsibility |
| --- | --- |
| `api.py`, `shared.py` | Worker binding, persistent registration, setup gate and status evidence |
| `compiler.py`, `Audit.lean` | Pinned compiler service and inherited audit implementation; no compilation requested in setup |
| `delivery.py`, `install_delivery.sh` | Six authenticated host services verifying remote branch reservations |
| `compose.yaml`, `Dockerfile.*` | Dedicated API/compiler pair, credentials and networks for each slot |
| `deploy.py`, `deploy.sh` | Netcup-only installation and inspection of all twelve containers |

State is under `/opt/spinal-test03/workers/<slot>`. Each worker has separate API
SQLite state, secrets, environment identity and delivery state. Each pair has its
own internal backend network; only its API joins the frontend and publishes a
loopback port. Compiler ports remain unpublished. Containers run with a read-only
root filesystem as user `10001:10001` and receive no Docker socket or GitHub token.

The twelve containers share a `spinal-test03.slice` limit of **12 GiB**, with swap
disabled at the slice: 1536 MiB per compiler and 512 MiB per API. This is the
container envelope, not a whole-server memory bound; host delivery services and
existing labs are outside it. A single frozen dependency cache and toolchain are
mounted read-only across workers. The new compiler adapter hashes inventory files
in 1 MiB chunks to avoid loading entire large files during readiness verification.
The recorded startup passed within this configuration; concurrent compilation
capacity remains untested.

A future explicitly requested setup replay must supply exact provider and Testboke
consumer commits plus an enabled setup assignment. The completed deployment
verified that frozen Test02 container identities and startup times remained
unchanged. The
[Test03 test specification](https://github.com/randogelist/Testboke/blob/main/spec/TEST03-six-worker-setup.json)
and [setup client](https://github.com/randogelist/Testboke/blob/main/client/test03_setup.py)
define the matching registration evidence.

Local work is static inspection only. Lean, Lake and kernel audits remain
Netcup-only; GitHub Actions relays authorized jobs and verifies returned evidence.
No setup result establishes `success_lock`, binary publication, production
certification or unconditional theorem supply.

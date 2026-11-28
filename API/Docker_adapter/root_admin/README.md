# Authenticated root administration API

This endpoint implements the user's explicit authorization for full root access
to the Netcup dummy server. It is separate from the theorem worker API, compiler
and artifact store. The worker's five operations remain unchanged.

The root-owned `spinal-lab-admin.service` listens only on `127.0.0.1`, on the first
available port in 19438–19447 during initial installation. The chosen port is
recorded in `/etc/spinal-lab-admin/port` and preserved on subsequent upgrades.
Existing listeners are never killed or replaced. The installer and relay read
the validated root-owned port file instead of assuming a fixed port.
Authenticated callers can submit an absolute executable and argument vector for
host-root execution. There is no implicit shell; `/bin/bash -c` can be supplied
explicitly when an authorized administration task needs a shell script.

The separate bearer credential is `/etc/spinal-lab-admin/token`, owned by
root and the runner's existing primary Unix group with mode0440 inside a
mode0750 directory. This deliberately
authorizes the existing runner account to administer the host through the API.
The port file has the same root/group ownership and mode0440. Readers reject
symlinks, unsafe permissions, malformed values and ports outside the reserved range.
The credential is never put in Git, command-line arguments or service logs.
The compiler and artifact-store credentials do not authorize this endpoint.

## Bootstrap

From an exact approved repository checkout in the Netcup root SSH session:

```sh
bash API/Docker_adapter/root_admin/install.sh
```

The installer reads server bytes from the exact checked-out Git commit, installs
a root-owned immutable release and systemd unit, and checks the localhost health
response against the installed revision and systemd main PID. It preserves an
existing administration token, recorded port and job database. It
refuses unsafe ownership, symlinks and unrelated units. If all reserved ports are
occupied, it stops without replacing any listener. It does not add Docker-group
membership or expose the Docker socket.
The success marker `ROOT_ADMIN_BOOTSTRAP=` contains no credential value.

This initial installation requires the root shell because the administration
endpoint does not exist before bootstrap. Subsequent authorized jobs can use the
API through the existing Netcup runner.

## Jobs and evidence

See [contract.json](contract.json). POST `/admin/v1/jobs` accepts exactly
`request_id`, `argv`, `cwd` and `timeout_seconds`. Its202 receipt binds the
canonical request with `request_sha256`. Exact retries return that original
receipt; a conflicting body under the same ID returns409.

One background worker processes durable queued jobs. Authenticated GET
`/admin/v1/jobs/<request_id>` reports state, the bound request digest, exit code,
timeout flag and bounded stdout/stderr. It never initiates execution. At most
256KiB of combined output is retained; excess bytes are drained and discarded.
On timeout the process group is killed. Root commands can deliberately create
independent system services; this is authorized root access, not a command sandbox.

Jobs are retained in `/var/lib/spinal-lab-admin/jobs.sqlite` using SQLite WAL and
full synchronous commits. A lifetime exclusive file lock prevents a second daemon
from recovering or executing the same queue. Work starts only after a successful
localhost bind. After a service restart, any job recorded RUNNING is
marked UNKNOWN and is not silently replayed. A caller must inspect effects before
using a new ID to retry an ambiguous root action. Queued jobs resume normally.

Administrative success is not Lean verification, certified artifact admission
or theorem publication. No public-domain endpoint is enabled by this bootstrap.

## Runner relay

The explicit `request.json` pins one deployment source. Optional `observe_only: true`
reads the existing job without submitting or repeating any root command. The relay
checks the canonical request digest and reports only fixed diagnostic codes and
output hashes; it never writes raw job output or credentials to GitHub logs.

Deployment uses the root account's existing Git authentication for the fixed
private repository. Interactive credential prompts are disabled. Credential
values are neither supplied in the request nor emitted in relay logs.

The managed service is now installed on localhost19439, with authenticated UID0
execution and deployment verified by [the retained deployment receipt](../dummy_lab/last-success-lock-deployment.json).

### Testboke end-to-end operation

The explicit runner request also supports `operation: RUN_TESTBOKE_E2E`. It
requires both `source_revision` (the provider commit) and `testboke_revision`
(the Testboke main/base commit) as exact Git hashes. The fixed root job fetches
only `randogelist/workflows-paradise` and `randogelist/Testboke`, checks each
`FETCH_HEAD`, and requires Testboke's `testcase.json` provider pin to match the
requested provider revision.

It then supplies the frozen Testboke base/provider revisions to the pinned lab
deployment and runs `client/leaner.py` from the exact Testboke checkout. The client
uses the existing localhost worker API and its own credential file; it does not
publish Git branches. The persistent publisher handles the API's queued job after
both compiler checks pass, the success lock snaps and artifact storage completes.

`TESTBOKE_E2E_REPORT`, `PUBLICATION_TEST_REPORT` and
`TESTBOKE_PUBLISHER_TEST_REPORT` are projected into bounded,
credential-free evidence. The relay requires the ordinary deployment checks plus
the isolated API publication and publisher Git replay/collision regressions,
plus a successful client run. Its final
`testboke_verified` flag additionally requires a matching frozen base/provider,
one exact dual-pass lock, a stored DUMMY artifact, the derived
`test/case016-<registration-id>` branch, authenticated publication receipt and
verified Git readback. Event ordering must show lock, simulated terminal event,
storage, publication queueing and publication completion in that order.

The operation retains the 600-second root-job deadline. A failed or incomplete
publication never becomes a successful end-to-end receipt. Read-only observation
uses the same operation and exact pins to reconstruct the original job digest;
it submits no work. The existing `DEPLOY_DUMMY_LAB` command body is unchanged.

### Test02 environment inventory

`PROBE_TEST02_ENVIRONMENT` fetches the exact provider revision and performs a
bounded read-only root inventory on Netcup. It records candidate Lean toolchain
paths, project toolchain/Git pins and cache counts, local Docker image identifiers,
and available RAM/disk. It does not execute Lean, inspect credentials or claim
that an environment is ready. The relay emits only the allowlisted
`TEST02_ENVIRONMENT` projection and an `environment_probe_verified` result.

The request has the ordinary root request fields, an exact `source_revision`,
and no `testboke_revision`. Existing deployment request bodies remain unchanged.

A second inventory step inspects the fixed existing Mathlib and Lean-base images by immutable
image ID, with a read-only root filesystem, no network and no capabilities. It
reports only toolchain paths, project pins/cache counts and the image working
directory, Python path and OS ID/version. No image environment variables, credentials or Lean processes are read
or executed. This discovers cached toolchains inside Docker without installing
anything or changing existing containers.

### Real Lean Test02 deployment and run

`DEPLOY_TEST02_LAB` and `RUN_TEST02_E2E` each require exact provider and Testboke
commits. Both verify `testcase02.json` has that provider pin and explicitly enabled
execution. They fetch only the two fixed repositories using existing root Git
credentials; no interactive authentication or credential output is permitted.

Deployment invokes the pinned `lean_lab/deploy.sh` and verifies the actual compiler
preflight, healthy API/compiler containers, pinned environment digests and the
separately authenticated delivery service. It does not claim a testcase pass.
The client run invokes only `client/test02.py`, then the pinned fault harness using
the completed run's immutable job and reuse receipt. It restarts the isolated
Test02 API and delivery service, verifies fresh matching health and performs
read-only history validation against the retained happy report. These are separate root jobs
because the installed administration service enforces a 600-second job ceiling.

Only allowlisted `TEST02_PREFLIGHT`, `TEST02_DEPLOYMENT`, `TEST02_E2E_REPORT` and
`TEST02_FAULT_REPORT` fields reach the runner log. Raw source, binary bytes, compiler
logs, commands, headers and credentials are excluded. A successful run requires
matching lock/storage/reuse/GitHub bindings, actual binary publication, no-poll
publication ordering all fourteen explicitly scoped failure cases, and a matching post-restart history
receipt proving no mutation was sent. Independent stage flags preserve passed
evidence even if a later stage fails; full Test02 verification requires every stage
and the root job itself to succeed. A real Lean
test still reports `certified_admission: false` and no production SUCCESS_SNAP.

### Test03 six-worker setup

`DEPLOY_TEST03_SETUP` requires exact provider and Testboke commits. It verifies the
consumer's `testcase03.json` names that provider and disables execution, deploys
the pinned `parallel_lab/deploy.sh`, then runs `client/test03_setup.py` on Netcup.
The registration report is retained at
`/opt/spinal-test03/reports/<provider>.registration.json`.

The relay separately verifies deployment and registration. Complete setup requires
six healthy API/compiler pairs on localhost ports 19460–19465, exact admission
branches `Test_branches_01`–`Test_branches_06`, six distinct registered worker and
lease identities, and ARMED registrations with zero FEED requests, attempts,
success locks or binaries. Execution remains disabled. The bounded public markers
are `TEST03_SETUP_DEPLOYMENT`, `TEST03_REGISTRATION_REPORT`, and
`TEST03_SETUP_FAILURE`; they exclude credentials and raw subprocess logs. This
operation leaves the frozen Test02 command bodies unchanged.

`PROBE_TEST03_EXECUTION`, `DEPLOY_TEST03_EXECUTION`, and `RUN_TEST03_E2E`
separately preflight, deploy, and execute the authorized `TEST03-RUN-20261126-01`
candidate. Each requires exact provider and consumer pins matching
`testcase03-execution.json`. The probe runs real Lean on Netcup and verifies the
worker image and enforced memory limits. Deployment validates the retained probe
before starting the six workers. Protocol submissions occur only in the separate
E2E job; each root job has a 600-second limit.

The E2E gate requires all six workers to complete the twelve submissions, close
their matching locks, store and import their binaries, and publish to distinct
`Test_branches_XX_result_<registration>` refs from the pinned admission commits.
The relay verifies the full final compiler receipt hashes before removing logs
from its public projection. It independently intersects all six actual Lean
process intervals using the common Netcup monotonic clock. A successful
concurrency claim therefore requires positive simultaneous overlap, along with
matching attempt IDs, compiler job IDs and lock receipt hashes. The full report
is retained at `/opt/spinal-test03/executions/TEST03-RUN-20261126-01/reports/e2e.json`.

The resource gate requires 4 GiB compiler containers, a 1024 MiB source compiler
heap, and a 4096 MiB audit heap using the shared serialized audit lane. The parent
slice remains capped at 12 GiB. Both the resource probe and E2E run must retain
matching parent memory-event counters with zero OOM deltas. The E2E observer
resolves the real cgroup path through systemd and emits its final observation
from an EXIT trap without changing the client exit status. Optional stage timing
records and audit-lane wait/ownership metadata remain visible in bounded reports.

### Isolated FEED contract regression

`CHECK_FEED_CONTRACT` fetches one exact provider commit and runs
`parallel_run/test_feed_contract.py --provider <commit>` on the authorized Netcup
host. It uses temporary SQLite state and compiler test doubles to check the HTTP
FEED contract. It does not execute Lean, call deployed APIs, use Docker, or change
the deployed cohort. No Testboke revision is accepted for this operation.

The 120-second root job emits the bounded `FEED_CONTRACT_REGRESSION` marker.
Acceptance requires every reported check to pass, exact source identity, isolated
state, and explicit evidence that Lean was not executed and deployed runtime was
unchanged. Existing deployment and execution commands remain unchanged.


### Native API documentation preflight

`PROBE_API_DOCS` fetches one exact provider revision and performs a bounded,
read-only observation on the authorized Netcup host. It records DNS results for
`randogelion.xyz`, local TCP availability on ports 80/443/19435/19436, the fixed
native HTTPS/API/Caddy/nginx service states, and hashes plus allowlisted syntax
hints from the two known Caddy configuration paths. It never emits raw config,
credentials, environment variables, or commands. It does not send worker API
requests, modify services, or execute Lean.

The root job emits `API_DOCS_PREFLIGHT`; the relay verifies its exact source and
fixed observation shape. `api_docs_preflight_verified` means the observation
completed, not that HTTPS, Swagger UI, the API, or any proof is ready.

The standard browser documentation candidate is in `API/docs`. Its schema source
is `API/spec/openapi.json`; the proposed contract remains distinct from deployed
lab profiles. Domain and HTTPS deployment require matching follow-up evidence.


### Native Swagger deployment

DEPLOY_API_DOCS accepts one exact provider source_revision and executes only
API/docs/deploy.py on the authorized Netcup host. It uses a300-second job ceiling,
serves the proposed OpenAPI contract with submission disabled, and installs the
isolated spinal-api-docs-https.service after fixed preconditions pass.
API_DOCS_DEPLOYMENT carries bounded route, TLS, source/served hash, DNS, service
and rollback evidence. docs_deployment_verified requires every success binding;
this is website availability evidence and creates no Lean/proof evidence.

### PrimeRoot1081 native C experiment

`RUN_BITCOIN_PRIMEROOT_1081` binds one request identity to seven fixed C
source files. An unprivileged process compiles and runs both preregistered
stages on Netcup inside a network-isolated container. The launcher first
checks the cached foundation image for a C toolchain and otherwise uses a
digest-pinned Debian compiler image. Each stage compares the residue rule
against a uniformly sampled fresh nonce and a swapped-residue control using
524,288 eligible pairs. The relay recomputes the paired tests, verifies the
binary hash and publishes the executable, JSON receipt and SHA256SUMS.

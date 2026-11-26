# API + dummy compiler lab

Two persistent containers exercise the single-endpoint workflow without installing
or executing Lean. The API owns SQLite state and a background queue. A separate
compiler service compares submitted bytes with the pinned Test01 fixture and
checks its deliberate fault markers. Neither service evaluates submitted source.

| Container | Exposure | Responsibility |
| --- | --- | --- |
| `api` | `127.0.0.1:19436` on Netcup | Authenticated worker routes, source CAS, durable queue/history and simulated completion |
| `compiler` | Internal Docker network only | Authenticated hash/marker simulation and two diagnostic tails |

Both containers use a digest-pinned Python image, UID/GID10001, a read-only root
filesystem, dropped capabilities and bounded resources. The compiler has no host
port, shared state volume or API credential. Neither container receives the
Docker socket. SQLite lives in a dedicated named volume; source and histories
survive API restart. Tokens are created on the host, outside Git/build contexts,
and mounted as separate secret files.

## Explicit simulation boundary

The wire version is **`system-joint-dummy-api-v1`**, a runnable lab profile distinct
from the proposed production `system-joint-api-v1`. The production contract's
provisioning, signed receipts, worker leases, axiom audits, binary catalog and
GitHub publication are not implemented by this lab. Every result says
`simulation=true`, `proof_verified=false` and `lean_executed=false`.

Registration reports `DUMMY_ARMED`. After the final repaired source produces a
simulated PASS, the background worker persists exactly one
`DUMMY_SUCCESS_SNAP_SIMULATED` event without waiting for STATUS. This is neither
`SUCCESS_SNAP` nor a conditional Lean certificate. No theorem binary is produced
or admitted. The Docker image archive contains the API and simulator application.

The five paths remain `/api/v1/reset_target`, `/api/v1/feed`,
`/api/v1/status/{request_id}`, `/api/v1/reset_local` and `/api/v1/supply_identity`.
The last operation deliberately returns `DUMMY_SUPPLY_DISABLED` because there are
no certified binaries. See [contract.json](contract.json) and [test_e2e.py](test_e2e.py)
for exact lab requests. `GET /healthz` is a minimal transport health endpoint,
not a sixth worker operation or proof-readiness signal.

## Test01

The API loads the unchanged [CASE016 fixture](../../spec/testbase/test01-mixed-feed/fixture.json).
One registered target receives twelve exact25-line replacements: six faulty
payloads and six repairs. Eleven whole-file simulations fail, then the restored
original bytes pass the simulator. Three microgoals accompany every submission.
Failed source stays current; retries reuse the same durable request and attempt.
The test checks invalid input, authentication, stale fences, retry conflicts,
the exact source hash chain, bounded tails, background completion recorded before the first post-final STATUS is processed,
and retained history after API restart. This lab journal orders manager operations;
it does not establish HTTP ingress arrival ordering or the production autonomy
acceptance subcheck.

An interrupted in-flight compiler request becomes BLOCKED/UNKNOWN on API restart;
it is not silently replayed. An explicit safe reset can restore that lab baseline.

## Recorded execution

The [Netcup process integration report](last-process-integration.json) records
224 passing checks at source `d914e06817228bc3b1dec727f803d2ce170ecbe9`, including
twelve submissions and history recovery after API restart. These temporary test
processes were stopped after the run.

The [first Docker attempt](last-deployment-attempt.json), reported by the root
operator, built both images but failed before container startup. An unquoted
comma split a temporary-filesystem mount into two YAML list entries. Both mounts
are now quoted, and deployment checks the parsed Compose model before building.
The corrected configuration has not yet been verified in running containers.
Retry from the new exact commit; retain the existing network, volume and secrets.

## Packaging and deployment

[package.py](package.py) builds a deterministic secret-free source tar and manifest
from the exact checked-out Git blobs, not mutable working-tree contents. It performs static file preparation only.
[deploy.sh](deploy.sh) runs only on the designated Netcup host with existing Docker
authority over the fixed local Unix Docker socket. It does not install Docker, add runner privileges, alter other projects
or enable the public domain. It refuses a conflicting project or occupied API
port, builds the two images, starts the lab, runs Test01, restarts only this lab's
API, verifies history, and exports a compressed Docker image archive plus SHA256.

From an exact approved repository checkout **on Netcup**:

```sh
bash API/Docker_adapter/dummy_lab/deploy.sh
```

For a root operator, state, secrets, reports and image archives are under
`/opt/spinal-dummy-lab`. If the designated runner already has Docker authority,
its isolated state path is `/home/spinal-runner/.local/share/spinal-dummy-lab`.
The deployment records its actual source revision, image IDs and healthy containers
in `deployment.json`. It keeps both services running with `unless-stopped` restart
policy. A failure retains this project's state for inspection; no global cleanup
or volume deletion occurs.

The [Netcup lab workflow](../../../.github/workflows/netcup-dummy-lab.yml) always
checks existing Docker capability and runs the HTTP integration test as isolated
unprivileged loopback processes on Netcup. That process test verifies application
behavior, not Docker deployment. Container deployment follows only if the runner
already has Docker authority; otherwise a root operator runs the prepared command.
Existing restricted Docker-adapter permissions are not bypassed or expanded.

For use from your own computer after deployment, forward the loopback API:

```sh
ssh -L 19436:127.0.0.1:19436 root@159.195.58.17
```

The scoped API credential stays in the deployment's `secrets/api_token` file.
Do not put it in Git, build arguments, reports or workflow logs.

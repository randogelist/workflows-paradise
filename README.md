# workflows-paradise

**WSL-Leaner on E: is the runner target for every consumer of this provider.** GitHub Actions schedules jobs through the private `randogelist/test` runner pool. The workers run in the native Debian WSL2 distribution `Leaner`. A job stays pending if E: is unavailable. The provider has retired Netcup dispatch for routine checks, proof work, Testboke labs and Bitcoin jobs. [Runner policy and migration state](CURRENT_STATE.json) · [Patch notes](PATCH-NOTES.json)

## Where work runs

| Work | Route and status |
| --- | --- |
| Source and contract checks | Run the static validator from an exact provider checkout. The private pool selects `leaner-e` and a numbered label such as `leaner-e-01`. Each consumer needs a route to that private pool. |
| Cached package builds | The target is native E:. Project compilation requires separate execution authorization and a compatible foundation. Use the local E: cache for intermediate binaries and Actions logs for job results. |
| Theorem verification and publication | The five-operation API is a specification. An E: coordinator, registered worker, exact target audit and final certification must be established before reporting a proof pass. |
| Earlier Netcup runs | Read the receipts at their recorded source revisions. Administrative operations, Docker deployments and benchmark requests from those runs are retired. |

The WSL installation is shared by 12 runner accounts. All 12 shell jobs overlapped for 119 seconds in the routing test. A separate two-module fixture built on slot 01 and restored on slot 05 with rebuilding disabled. Slot 05 then checked a downstream proof. These measurements establish routing and cache reuse for the tested configuration. [12-slot routing](https://github.com/randogelist/test/actions/runs/46830966324) · [Cross-slot cache test](https://github.com/randogelist/test/actions/runs/46839246982)

The provider check is a manual workflow in the private runner repository. It selects a reviewed provider commit and uses read-only access to that private source. A push to a consumer repository needs its own integration with the runner repository. [Provider static check](https://github.com/randogelist/test/blob/main/.github/workflows/leaner-provider-static.yml)

## Optimising work on E:

- Pin source, Lean, Mathlib and package dependencies. For `attack-on-stokes`, the shared cache is partitioned by Lean version and Mathlib revision. Other consumers should use a cache scoped to their project or compatible trust group. [Stokes cache configuration](https://github.com/randogelist/attack-on-stokes/tree/ad282934359f8434e494f9ebbdeae4e64e3c9221/ci)
- Build a common prerequisite once per compatible foundation. Start dependent jobs after the producer succeeds. Give each job its own writable build directory and restore compatible imports into that directory.
- Verify reuse with a clean consumer directory and rebuilding disabled. Retain the source revision, foundation, runner and result in the job log. Keep compiled files on E:.
- Schedule independent jobs across the pool. Measure memory pressure and actual compiler overlap on E: before selecting a compile concurrency limit. The 12-slot measurement covered shell jobs.

## Contracts and adoption

| File | Purpose |
| --- | --- |
| [GPT/spec](GPT/spec/README.md) | Preparation, source selection, worker registration and evidence |
| [API/spec/workflow.json](API/spec/workflow.json) | Provider architecture and worker lifecycle |
| [OpenAPI](API/spec/openapi.json) · [Protocol](API/spec/PROTOCOL.md) | The five proposed operations and their validation rules |
| [Static validator](API/spec/validate.py) | Check the current policy and retained fixtures without executing Lean |
| [Historical state](API/archive/provider-2.7.1/CURRENT_STATE.json) | Source revisions and receipts for the earlier deployments, labs and publications |

Run the default static checks from a provider checkout with Python 3. The optional integrity suite uses the [validation dependencies](API/spec/validation-requirements.txt).

```sh
python3 -I -B API/spec/validate.py
```

Provider changes land atomically on `main`. Consumers select exact provider commits explicitly. A consumer pinned to an earlier contract may read its historical receipts. Its old Netcup runner definition must be retired before submitting new work, and an unavailable E: route leaves work pending. `Sync Main` observes the current provider state. A new provider pin, authority to execute Lean and evidence for a theorem are separate decisions. [Previous provider revision](https://github.com/randogelist/workflows-paradise/tree/b98c3977bab14e9e0eaaa5de3a8a1bb664fcf555)

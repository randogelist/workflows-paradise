# Test02 real Lean binary lab

An isolated implementation of [Testboke Test02](https://github.com/randogelist/Testboke/blob/main/spec/TEST02-lock-binary-github.json).
The real API binds one prompt, worker, theorem and exact source/base/environment.
Two separate Lean jobs compile and audit the same candidate in a registered Netcup
Docker instance. The manager durably stages the selected output bytes before
persisting one `success_lock` and delivery job.

| Component | Responsibility |
| --- | --- |
| `api.py`, `shared.py` | Registration, 25-line feeds, historical status, immutable lock and delivery receipts |
| `compiler.py`, `Audit.lean` | Genuine Lean compilation, target/type/axiom audit and binary-only consumer import |
| `prepare_environment.py` | Copy and hash pinned dependencies while excluding the owned target module |
| `delivery.py` | Exact tar packaging, persistent database readback, fresh Docker import and GitHub publication |
| `test_faults.py` | Fourteen isolated fault scenarios using actual compiled evidence with explicitly labeled injections |
| `deploy.sh`, `compose.yaml` | Netcup-only deployment, preflight and transport verification |

The API is loopback-only on port 19450. Its compiler has no published port.
The existing persistent store on port 19437 accepts the package as `UNVERIFIED`.
The separate root-owned delivery service holds store/publisher credentials and
uses an immutable image for a fresh consumer container. Compiler containers have
no Docker socket or GitHub credential.

The fresh worker sees only packaged owned binaries and the pinned dependency cache.
The target's cached `.olean` and source are excluded. Two jobs may produce different
bytes; the lock selects compiler 1's exact inventory for storage and publication.
The same tar is stored in the database and added as `binary.tar` on the new
`test/binary-case016-<registration_id>` branch. The publisher independently reads
back ref, parent, tree, source, manifest and complete binary bytes before the API
records `PUBLISHED`. Retries preserve the lock, package and deterministic commit.

Execution requires an exact provider commit and enabled `Testboke/testcase02.json`
pin. The authenticated root relay separates environment deployment from the
Leaner/fault/restart test run, each with a bounded root job. Local work is static
inspection only. GitHub Actions relays the request; Lean runs only in Netcup Docker.

`CURRENT_STATE.json` records actual deployment/test evidence. Prepared code or a
healthy service is not a passing Test02 run. Even after real compilation succeeds,
this test profile does not enable production certification or unconditional supply.

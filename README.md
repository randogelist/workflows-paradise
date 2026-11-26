# workflows-paradise

One theorem, one registered Leaner, three internal GPT reasoning microgoals, five API operations.

FEED submits Lean source and its request/source/lease bindings. Microgoals are
GPT-side planning and are not required API input. The updated contract and runtime
candidate are separate from the frozen, already-deployed Test02/Test03 revisions.
[Isolated Netcup contract validation](API/Docker_adapter/parallel_run/last-feed-contract.json)
passed 129 checks without Lean execution or deployed-worker changes.

| Location | Responsibility |
| --- | --- |
| [GPT/spec](GPT/spec/README.md) | How GPT indexes, derives, registers, submits and observes |
| [API/spec](API/spec/README.md) | Registration, five operations, evidence and automatic publication |
| [API/Docker_adapter](API/Docker_adapter/README.md) | Netcup execution, isolation, binary packaging and trusted delivery |
| [PATCH-NOTES.json](PATCH-NOTES.json) | Current user-authorized behavioral adjustments |

The shared architecture is [API/spec/workflow.json](API/spec/workflow.json).
The first concrete wire blueprint is [OpenAPI 3.1](API/spec/openapi.json), with
[protocol rules](API/spec/PROTOCOL.md), an uninstantiated [Test01 message recipe](API/spec/examples/test01-blueprint.json),
and [static contract checks](API/spec/check_api.py).
The public operations are `RESET_TARGET`, `FEED`, `STATUS`, `RESET_LOCAL`, and `SUPPLY_IDENTITY`.

B-Tier preparation produces **A-TIERABLE**. Registration becomes **ARMED** only after the exact prompt, worker, theorem, working branch/base and publication policy are bound and verified. Strict success then drives Netcup final certification, binary/database admission, a new `<working_branch>_unconditional` branch, immutable GitHub assets and one evidence flag. Soft results remain conditional.

Lean, Lake and kernel audits execute only on authorized Netcup. The prompt observes compiler/API evidence; the persistent manager owns closure and publication. GitHub CI never compiles Lean.

## Example proof testbase

[100 pinned Mathlib proof modules](API/spec/testbase/README.md), each with 80–120 nonblank, noncomment Lean code lines. Original source bytes, licenses and dependency pins are retained. Static validation is separate from Netcup compilation.

## Status

Provider layout **2.7.1**; production joint runtime **not implemented or verified**.
The [API, dummy compiler and persistent binary store](API/Docker_adapter/dummy_lab/README.md)
are deployed on Netcup. The authenticated root API deployment passed 346 workflow
checks, 28 storage checks and 16 transport checks, including restart history and
hash-verified retrieval of the 44.9 MB Docker image archive.
[Deployment evidence](API/Docker_adapter/dummy_lab/last-testboke-e2e.json)
binds the exact source revision, root job and GitHub run.
`success_lock` snaps once when both matching Docker-local compiler checks PASS,
then queues automatic archival. All 11 gate scenarios passed 299 checks, including
mixed outcomes, stale evidence, replay and restart.
The API listens on localhost19436, storage on localhost19437 and root administration
on localhost19439. Stored artifacts are DUMMY/UNVERIFIED; no Lean was executed and
certified admission remains disabled. [CURRENT_STATE.json](CURRENT_STATE.json)
records the production and simulation boundaries.
Existing consumer pins are retained. Testboke explicitly pins the tested provider commit.

The complete former tree is retained byte-for-byte in [the legacy snapshot](API/Docker_adapter/legacy/README.md). Old operational workflows are archived rather than activated against moved paths. Existing exact provider commits remain available. Root CI performs static specification validation and the explicitly requested
[read-only Netcup connectivity observation](API/Docker_adapter/recovery/README.md).
The observer changes no host configuration and does not enable the API. A separate
explicit [dummy-lab request](API/Docker_adapter/dummy_lab/deployment-request.json)
authorizes Netcup-only simulation tests and the isolated three-container deployment
when Docker authority is available.

## Authority

`main` is the canonical provider branch. Provider updates are atomic non-force commits to `main`; consumers adopt exact commits explicitly. `Sync Main` is read-only. Patch notes are current guidance, never automatic pin adoption, proof evidence or deployment permission.

Root [GPT.txt](GPT.txt) and [INDEX-WORTHY.txt](INDEX-WORTHY.txt) remain discovery entrypoints. They lead to the specifications at the same pinned commit.

Validate locally without Lean:

```sh
python3 API/spec/validate.py
```

The separately authenticated [root administration API](API/Docker_adapter/root_admin/README.md)
implements the user's explicit root-access authorization for this dummy server.
It is available only through localhost and the designated runner, with a separate
credential. The root bootstrap and authenticated administrative relay are verified.

[Testboke](https://github.com/randogelist/Testboke) is the end-to-end test repository:
Leaner registration, twelve Lean fixture submissions, compiler observation,
dual-pass success_lock, persistent storage and automatic test-branch publication.
Its first run passed 119 client checks. The API automatically created the
[result branch](https://github.com/randogelist/Testboke/tree/test/case016-7ffc8c77-02dd-4e4e-bdf2-4978c7bae52d); independent GitHub readback passed 17 checks.
[Retained evidence](API/Docker_adapter/dummy_lab/last-testboke-e2e.json) binds the source pins, locked snapshot, stored artifact
and published commit. Publication recovery passed 152 checks and publisher collision/replay
behavior passed 13 checks.

[Test02 real Lean binary lab](API/Docker_adapter/lean_lab/README.md) passed 150 end-to-end checks,
14 isolated fault scenarios (65 checks), and 53 history checks after restarting the API
and delivery service. Both real Lean compiler/audit jobs passed; the locked 18,698,240-byte
archive was stored, imported on a fresh worker without recompiling the target, and
[published automatically](https://github.com/randogelist/Testboke/commit/64149945ca9bd0d5ec2f0099e89bb2c69daaf427)
before the first STATUS request after the final feed.
[Retained evidence](API/Docker_adapter/lean_lab/last-test02-e2e.json) records exact pins,
receipts, hashes and fault-injection scope. The test artifact remains `UNVERIFIED`;
production certification and unconditional supply remain disabled.

Test02 is now [frozen at exact verified pins](https://github.com/randogelist/Testboke/blob/886ff1012b537b9fb0b3cbd21e449e52ebbd23ac/frozen/test02-v1.json).
[Historical step timings](https://github.com/randogelist/Testboke/blob/886ff1012b537b9fb0b3cbd21e449e52ebbd23ac/reports/test02-timings.md) show 86.019 seconds
from registration to publication; the full test job took 222.486 seconds including
the deliberate no-poll interval, fault scenarios and restart checks. Current test
dispatch is disabled; running services are preserved.

[Test03 six-worker setup](API/Docker_adapter/parallel_lab/README.md) completed as
**SETUP_READY**: six healthy API/compiler pairs and six `ARMED` registrations
passed 136 checks. [Retained setup evidence](API/Docker_adapter/parallel_lab/last-setup.json)
records 241.930811 seconds for deployment and 3.32948 seconds for registration
verification. That stage kept FEED disabled and produced no binaries. Its state
and receipts are preserved separately from the subsequent execution runtime.

[Test03 concurrent execution](API/Docker_adapter/parallel_run/README.md) **passed**:
1337 checks, 72 submissions, six locked binary packages and six automatic
GitHub result publications. [Retained execution evidence](API/Docker_adapter/parallel_run/last-e2e.json)
records 1.887 seconds of actual six-way source-compilation overlap, serialized
audits and delivery, and zero observed parent-cgroup OOM-event deltas.
The end-to-end test took 406.067199 seconds, including the 360-second no-STATUS
interval; every publication preceded its worker's first subsequent STATUS.
The successful provider pin is `5cb295ab4a32e0bab7da32e9020994b3afb31dbd`.
Artifacts remain `UNVERIFIED`; the completed dispatch is disabled and Test02
remains frozen. The [initial preflight failure](API/Docker_adapter/parallel_run/preflight-attempt-01.json)
is retained as history.

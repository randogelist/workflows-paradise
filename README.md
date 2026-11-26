# workflows-paradise

One theorem, one registered Leaner, three microgoals, five API operations.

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

Provider layout **2.4.0**; production joint runtime **not implemented or verified**.
The [API + dummy compiler lab](API/Docker_adapter/dummy_lab/README.md) passed all
224 Docker workflow/restart checks in the operator's Netcup deployment record.
A [persistent binary store](API/Docker_adapter/dummy_lab/BINARY-STORE.md) now adds
immutable object storage, a catalog and automatic dummy archival; its upgrade
passed 265 workflow/archival and28 storage checks in Netcup process integration;
the first Docker build exposed a context allowlist omission, now corrected.
The persistent upgrade awaits the authorized root administration bootstrap. Stored lab artifacts are not certified
Lean binaries. [CURRENT_STATE.json](CURRENT_STATE.json) records these boundaries.
No downstream pin is changed. [CURRENT_STATE.json](CURRENT_STATE.json) records that boundary.

The complete former tree is retained byte-for-byte in [the legacy snapshot](API/Docker_adapter/legacy/README.md). Old operational workflows are archived rather than activated against moved paths. Existing exact provider commits remain available. Root CI performs static specification validation and the explicitly requested
[read-only Netcup connectivity observation](API/Docker_adapter/recovery/README.md).
The observer changes no host configuration and does not enable the API. A separate
explicit [dummy-lab request](API/Docker_adapter/dummy_lab/deployment-request.json)
authorizes Netcup-only simulation tests and the isolated two-container deployment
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
credential. The initial root bootstrap is required before administrative relay.

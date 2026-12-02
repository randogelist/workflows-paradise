# 100 small Lean proof modules

This directory preserves source fixtures and their historical Netcup acceptance plans. The following setup describes the archived contract. New jobs follow the current [native E policy](../workflow.json). No fixture, pin or old setup procedure authorizes a new Netcup run.

The testbase contains **100 complete, unchanged Mathlib
modules**, each with at least one named theorem/lemma and **80–120 nonblank,
noncomment Lean code lines**. A case may contain several theorem proofs;
it is not a single extracted 100-line tactic proof. No padding was added.

See [INDEX.md](INDEX.md) for the cases and [manifest.json](manifest.json) for
exact source hashes, line counts, declaration tokens and direct imports.
Source-level declaration tokens are not elaborated canonical theorem identities.

## One SUCCESS_SNAP contract per case

Every case now references its own `CASEnnn-SUCCESS_SNAP` fixture contract and
the shared [snap blueprint](snap-contract.json). All 100 start **UNARMED**;
there are no live registrations, triggers, certificates or completion receipts.

The historical arming contract required the coordinator to resolve exactly one qualified theorem and
its elaborated type inside the module, authorize the branch/environment, and
bind a live Netcup worker. The source declaration tokens are candidates, not
formal target identities. A complete module build alone is not `SUCCESS_SNAP`.

Each contract proposes distinct `testbase/CASEnnn` and
`testbase/CASEnnn_unconditional` branch names. These are uncreated suggestions:
the actual working branch/base and absent output reservation must be verified.
All cases cannot silently publish to one shared `main_unconditional` branch.

The historical API contract required exact work snap, final
Netcup certificate, database admission, GitHub source/binary/flag readbacks,
and the signed terminal receipt. Only the designated theorem is admitted.
Actual run state remains separate from these immutable fixture templates.

## First end-to-end test piece

[Test 01: mixed 25-line feed](test01-mixed-feed/README.md) registers CASE016, sends six wrong and six correct replacement batches, and requires actual automatic closure after the final repair. It is prepared, not run.

## Frozen foundation

- Source: `leanprover-community/mathlib4` at `db584cd6d46c92f209a44c0f1c829460d327499d`.
- Toolchain: `leanprover/lean4:v4.33.0`.
- [Upstream dependency lock](upstream/lake-manifest.json) and
  [toolchain file](upstream/lean-toolchain) are preserved unchanged.
- The files retain their upstream import paths under `cases/Mathlib/`.
- [Apache-2.0 license](upstream/LICENSE) and original author/copyright headers
  are retained. No upstream root NOTICE file exists at this revision.

These files require the compatible full Mathlib import closure, core libraries
and pinned package dependencies. They are **not self-contained or Mathlib-free**.
The own-certified-library production profile remains unchanged. The preserved
lake manifest pins external package revisions; it is not a transitive binary
hash certificate. The historical Netcup plan required the worker to independently verify the actual cached objects
and full import closure before use.

## Validation boundary

Local and repository CI validation checks only source bytes, hashes, license
headers, size bounds, named proof declarations and lexical exclusion of
`sorry`, `sorryAx`, `admit`, `axiom` and `unsafe` in these source files.
This is not a transitive axiom audit or a kernel certificate. Dependencies may
use standard authorized axioms. Upstream provenance is not a new local pass.

No Lean/Lake execution has been performed for this testbase. Every case starts
as `NOT_RUN`. A historical Netcup result required records of its exact source/environment,
request and attempt IDs, compiler exit status and actual retained output.

The historical execution plan specified an isolated workspace with the
exact pinned, verified Mathlib dependency cache, preserving the original module
identity, and writing outputs outside shared read-only caches. Do not launch
compilation from GitHub CI or from this local validator. Do not rebuild all of
Mathlib merely to exercise a selected module. Missing compatible cache blocks
the run instead of invoking a source fallback.

These are module-compilation fixtures. To exercise theorem-specific registration
and automatic snap, first resolve and authorize one exact declaration/type and
its obligations for a case; the fixture alone does not create an ARMED
registration, final certificate or unconditional supply entry.

Static validation:

```sh
python3 API/spec/testbase/validate.py
```

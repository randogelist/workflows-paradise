# Command contract

This document expands the canonical command semantics. Downstream branches may add local commands, but they must not redefine these commands incompatibly.

## `Init`

`Init` is a state-recovery command, not a compiler command.

It must:

1. resolve the downstream repository, branch, and commit;
2. read `WORKFLOW_PROVIDER.json`;
3. fetch provider `README.md`, `GPT.txt`, and `INDEX-WORTHY.txt` at the exact pin;
4. read the downstream control files;
5. recover the project goal, local target, phase, nodes, bridges, evidence, binaries, seals, admissions, and reach;
6. report contradictions and unknown evidence;
7. leave the project goal unchanged;
8. perform no Lean/Lake execution.

## `local target <T>`

Sets the branch-local mesoscopic target. It does not replace the project goal.

## `parse`

Enters ordered collection mode. Repository, compiler, and publication actions are deferred.

## `Emit`

Removes only the most recent uncompiled request from the collection buffer.

## `compile`

Processes the ordered buffer within the active scope. The term `compile` refers to processing instructions, not running Lean locally. Any Lean execution must be delegated to the authorized external Netcup lane.

## `compile branch`

Reconstructs an accessible branch's state and reports its evidence. It cannot mutate Git, change the goal, or run Lean.

## `Commit`

Synchronizes local control files and indices, commits, and pushes the currently authenticated branch.

## `CHANGE <G>`

The only command that replaces the project goal.

## `go on`

Continues the present task neutrally. It does not imply compilation, branch creation, goal change, or publication.

## `Sync Main` — refresh canonical workflow

`Sync Main` (also `Sync main`) always targets
`https://github.com/randogelist/workflows-paradise`, branch `main`,
regardless of the active downstream project or branch. It is a read-only
checkout in the sense of fetching a coherent exact Git snapshot; no local
clone is required if the GitHub connector can retrieve the files.

1. Resolve provider main to its exact current commit.
2. Read README.md, GPT.txt, INDEX-WORTHY.txt and PATCH-NOTES.json at that
   same commit, plus relevant referenced protocol files.
3. Re-infer current workflow commands, modes, constraints and active notes;
   report the provider version, observed commit, and material changes.
4. Preserve the active downstream branch, goal, local target, proof evidence,
   and exact adopted provider pin. If current main differs from that pin,
   report the difference and any conflicts. Compatible live notes remain
   applicable under the existing notes protocol; changing the adopted
   normative workflow revision requires the separate Sync Workflow command.
5. If the provider or required files cannot be retrieved, report obstruction.
   Do not substitute remembered content as a fresh checkout.

This command never merges project branches, mutates Git, runs Lean/Lake,
reserves a worker, or calls CI. The existing `Reason Sync-Main` command
retains its older non-mutating downstream integration planning meaning;
execution of downstream integration requires a separate explicit instruction.

## `Sync Workflow`

Moves a downstream branch from one exact provider revision to another. It must report semantic changes before updating the pin. It must not alter theorem content merely because the provider changed.

## Explicit Netcup relay requests

Only workflows-paradise/main implements NETCUP_WORK_RELAY and
NETCUP_FINAL_RELAY as governed scoped transport operations. They must not be inferred from `go on`, a source push,
branch creation, or a connectivity test. They require an exact authorized
request and the independently managed Netcup service. No Lean/Lake inside
GitHub jobs; a transport receipt has no proof-evidence promotion. Neither
operation changes the semantics of `CI call`.

## `CI call <trigger-id>`

Invokes final publication of an existing authenticated Netcup final pass through the centrally installed workflows-paradise publication workflow. Verify exact checkout, unpack/hash-check, repack outer envelope, upload quarantined artifact, relay independent Netcup clean-container replay, authenticate replay and publish unchanged inner package with evidence. GitHub never invokes Lean or Lake. See [CI publication protocol](CI_PUBLICATION_PROTOCOL.md).

## Global `Note`, `Notes`, `cnote`

All GPT workers may read the live [global patch-note register](../PATCH-NOTES.json) from provider `main`. Read active notes after `Init`, on `Lean register` (when supported), and before the next substantive work batch. Record the observed commit; follow compatible minor behavioral corrections only. Live notes do not replace the exact pinned workflow, change goals, authorize new actions or promote proof evidence. See [Patch-note protocol](PATCH_NOTE_PROTOCOL.md).

`Note <correction>` appends an explicit user correction; `Notes` lists active notes only; `cnote <note-id>` marks a resolved note cleared, preserving history. See the protocol for argument-free forms and atomic updates.

## Work and presentation modes

`Discussion` and `B-Tier` retain the established derivation contracts. `A-Tier` requires an exclusive accessible Netcup Leaner via the authenticated GitHub relay. Report `A-Tier unaccessible` when all eight slots are held by others or when required infrastructure is inaccessible, with the actual cause. `Paper Mode` selects preprint presentation; `Paper-mode` on a specific passage requests a local rewrite. No change to Parse/Compile, project goal, evidence, or permitted execution hosts. See [Mode protocol](MODE_PROTOCOL.md).

## Default response header

Default response header: `Branch: <actual branch or none>` followed by `Target: <A-Tier | B-Tier | Discussion | explicit custom target>`. Report actual resolved state; do not invent branch names or imply authentication. For an unavailable requested A-Tier, state the obstruction after the header. Pure Parse acknowledgments, Notes listings and manuscript content retain their specific formats; when presenting a paper passage, the header is outside the manuscript.

## Global Leaner commands

`Lean register` requires an authorized recorded B-Tier bridge, checks the
live global occupation, compatible binaries and duplicate obligations, and
reserves a matching accessible backend lease and starts or attaches its
branch-bound persistent Netcup session through explicit CI. `Lean status`
reports occupation, session and accessibility without mutation.
`Lean unregister` requests FINALIZE unless already certified, retains
ownership during exact finalization, publication/replay and indexing, then
safely releases. `Lean unregister abort` is explicit safe abort without
closure, preserving candidates. A verified current session CI timeout
automatically requests safe abort/unregistration and branch reconciliation;
ordinary cancellation without timeout or planned window expiry does not.
See [Leaner pool protocol](LEANER_POOL_PROTOCOL.md) and
[persistent session protocol](LEANER_SESSION_PROTOCOL.md).

## Native COMMIT and observation (v1.8.0)

For explicitly adopted NATIVE_COMPILE_ONCE jobs, COMMIT sends the scoped
native delivery request. Netcup certifies, packages, directly publishes,
verifies actual readback and indexes; CI call is legacy-only and is not
required or inferred. Native status is observation only; no CI timeout
can release a native lease. See COMPILE_ONCE_PROTOCOL.md. No auto migration.

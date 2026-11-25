# Workflow synchronization protocol

Downstream branches pin one exact provider commit.

## Provider release

The canonical provider uses only main. Commit user-authorized, reviewed updates atomically to main, with a non-force update and exact expected parent. Do not create proposal branches. A provider release updates:

- `VERSION`;
- `README.md` current state;
- `GPT.txt` command and invariant contract;
- `INDEX-WORTHY.txt`;
- affected schemas and templates;
- `CHANGELOG.md`.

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

## Downstream synchronization

`Sync Workflow` performs:

1. current pin recovery;
2. selected new provider commit recovery;
3. semantic diff of commands, status transitions, schemas, and evidence rules;
4. conflict report;
5. explicit adoption decision;
6. update of `WORKFLOW_PROVIDER.json`;
7. update of local mirrors where present;
8. preservation of theorem sources, project goal, and prior evidence;
9. targeted re-audit only when an applicable evidence rule changed.

A downstream branch may remain on an older provider revision. Its state must report that exact revision rather than pretending to follow current `main`.

## Live patch notes

Routine user-authorized Note and cnote updates change only the live PATCH-NOTES.json register, not VERSION or downstream pins. These operational notes may not override an exact pinned provider revision. Changes to the protocol itself remain versioned releases.

For adoption of the central CI publication contract, verify compatibility of the exact project pin with the reviewed central runtime, scoped project access and central runner/relay/replay readiness. No project-local governed CI installation. Reconcile legacy leases and prevent dual execution before migration. Preserve older certification records with their original provider versions. New promotions must meet the new active pin; do not backfill replay evidence from a workflow version change.

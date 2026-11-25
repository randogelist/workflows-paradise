# Workflow synchronization protocol

Downstream branches pin one exact provider commit.

## Provider release

A provider release updates:

- `VERSION`;
- `README.md` current state;
- `GPT.txt` command and invariant contract;
- `INDEX-WORTHY.txt`;
- affected schemas and templates;
- `CHANGELOG.md`.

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

For adoption of the downstream CI publication contract, install or update the provider-pinned template, report missing relay/replay infrastructure, and preserve older certification records with their original provider versions. New promotions must meet the new active pin; do not backfill replay evidence from a workflow version change.

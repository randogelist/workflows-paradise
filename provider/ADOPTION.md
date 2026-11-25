# Downstream adoption

1. Copy `templates/WORKFLOW_PROVIDER.json` to the downstream branch root.
2. Replace the provider commit placeholder with an exact commit from this repository.
3. Copy or adapt the project and branch state templates.
4. Add the provider pin to the branch `Init` procedure.
5. Record the pin in the branch README and index.
6. Do not copy provider files and then silently diverge; local extensions must be labeled as downstream extensions.
7. Use `Sync Workflow` for later provider upgrades.

A downstream branch is not governed until it reports a valid exact provider pin.

After adopting a version with the patch-note protocol, read the active live `PATCH-NOTES.json` register at Init and before substantive work as defined in `provider/PATCH_NOTE_PROTOCOL.md`. Live notes never replace the exact provider pin.

Each adopting mathematical project must install the pinned [publication workflow template](../templates/ci/spinal-publication.yml) and verify the required relay adapter, runner and independent Netcup service before using `CI call`. Do not claim deployment from a YAML copy. If infrastructure is missing, record the obstruction and retain the candidate. See [CI publication protocol](CI_PUBLICATION_PROTOCOL.md).

For distributed projects, pin upstream submodule gitlinks, create the top-level
canonical interface and binary indices, record the B-Tier Spine and exclusive
bridge assignments, and use the global occupation registry. See
[DISTRIBUTED_SPINE_PROTOCOL.md](DISTRIBUTED_SPINE_PROTOCOL.md). An initialized
registry does not establish compiler access.

For persistent sessions, install the exact pinned
[session workflow](../templates/ci/spinal-leaner-session.yml) together with the
matching reusable publication workflow on the reviewed default branch.
Verify the independent Netcup manager, reviewed session-relay adapter,
separate observer/control runner capacity and exit/release enforcement before
admitting work. A template is not proof of deployment.

Install the pinned [timeout reconciliation workflow](../templates/ci/spinal-leaner-timeout.yml)
on the reviewed downstream default branch. Verify the independent timeout
reconciler, current-run fencing, scoped GitHub branch writes and global
registry CAS before enabling automatic timeout release.

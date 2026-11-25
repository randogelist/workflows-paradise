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

Each adopting mathematical project uses the shared central publication workflow in workflows-paradise/main. Do not install project-local Leaner CI or register a project-local runner for governed work. Verify the exact provider pin, central runtime compatibility, scoped project/branch authorization and service readiness before `CI call`. Missing infrastructure blocks work; retain candidates. See [central orchestration](CENTRAL_CI_PROTOCOL.md).

For distributed projects, pin upstream submodule gitlinks, create the top-level
canonical interface and binary indices, record the B-Tier Spine and exclusive
bridge assignments, and use the global occupation registry. See
[DISTRIBUTED_SPINE_PROTOCOL.md](DISTRIBUTED_SPINE_PROTOCOL.md). An initialized
registry does not establish compiler access.

For persistent sessions and timeout reconciliation, use the centrally installed
session, exit, publication and timeout workflows. Verify independent Netcup
manager, reviewed relay adapters, restricted central observer/control capacity,
scoped project-branch writes and global CAS. Existing downstream CI and older
pins are not silently changed. Explicit adoption/migration must reconcile old
leases and prevent dual execution before new central admission.

For the lightweight container and adaptive polling protocol, verify exact image
and package/environment pins, restricted gateway, independently responsive
container control and compiler loops, authorized central status publishing,
and prompt exit/terminal-result handling. The default polling interval is a
soft 300 seconds; it must not be treated as a timeout. Templates are not
live state or a deployed image. See LEANER_CONTAINER_TRANSPORT_PROTOCOL.md.

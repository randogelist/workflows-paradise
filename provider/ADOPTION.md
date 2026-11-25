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

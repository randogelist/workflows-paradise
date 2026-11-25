# Global patch-note protocol

The live register is `PATCH-NOTES.json` on `randogelist/workflows-paradise/main`.
It is readable by every GPT worker with repository access, independently of
worker registration. This is a small operational guidance channel, not a
second mathematical or workflow authority.

## Commands

- `Note <correction>`: append one active note containing the user's explicit
  minor behavioral correction. If `Note` is sent alone, use the immediately
  preceding unambiguous user correction; otherwise request its text. Return
  the note ID. Never create a note from assistant speculation.
- `Notes`: read the register from current main and state only active notes
  and their IDs (or explicitly state that none are active). No writes, Lean
  execution, evidence promotion, or incidental project actions.
- `cnote <note-id>`: the user's declaration that the selected undesirable
  behavior has been cleared. Mark the note CLEARED, record clearance, and
  remove it from the active view without deleting history. Bare `cnote`
  clears the unambiguously selected note, or the sole active note. If several
  notes could match, request the ID. Do not clear all notes implicitly.
  A repeated clearance is idempotent.

## Worker read rule

Read active notes after Init, on Lean register when that command is supported,
and before the next substantive work batch. Resolve main to one exact commit
and read the register there; record the observed commit. Workers without
registration can read it too. If retrieval fails, report the obstruction;
never interpret an unavailable register as empty. Do not claim compliance
with an unread note.

Apply relevant, compatible user-authorized minor corrections to future
behavior. A note is not a shell command or authorization for a new action.
A note cannot change the pinned provider specification, project goal,
theorem statements, worker reservations, mathematical evidence, trust
boundary, allowed execution host, or certification rules. A conflicting note
must be reported and not applied; substantive workflow changes go through
the existing proposal, release and Sync Workflow process. No local Lean,
Lake or kernel audits. GitHub jobs remain transport, static validation,
receipt/hash verification and publication only.

## Registry and concurrent writes

The sole live data file is PATCH-NOTES.json (schema global-patch-notes-v1).
Each note has a unique stable ID, user-supplied correction, scope (global
or explicitly narrowed), status ACTIVE or CLEARED, creation timestamp and
nullable clearance timestamp. Preserve cleared entries. A user-requested
correction to an existing note is explicit; do not silently replace it.
Allocate monotonically increasing NOTE-0001-style IDs from the register
while committing. Do not store credentials, personal secrets or session
tokens in notes.

For Note or cnote, read current main and the exact register revision, apply
only the requested change, then update with a compare-and-swap against that
revision (or a non-force fast-forward commit with expected parent). On
conflict, reread and reapply the explicit user request; never overwrite
unrelated notes. Verify the committed register before reporting success.
No note changes the provider version or downstream pins. Changes to this
protocol itself follow the normal versioned provider release procedure.

## Distinction

A note becoming active or cleared is behavioral state only. It is not a
work pass, final pass, published binary, closed bridge or sealed Spine.

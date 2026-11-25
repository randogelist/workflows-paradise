# LEANER_BRANCH_UNCONDITIONAL_FLAG

**v1.15.0 registration extension:** [LEANER_BRANCH_BOUND_IDENTITY_LOCK.md](LEANER_BRANCH_BOUND_IDENTITY_LOCK.md) requires the immutable, independently authorized GitHub destination in the registration assignment before proof work. The existing v5 wire API and earlier exact pins remain unchanged.

Normative extension for newly explicitly adopted v1.13.0 native
Mathlib-free locked implication sessions. Retain v1.12 finalization,
v1.11 five-route API and v1.10 reset lifecycle. Prior exact provider
pins and their evidence/signal rules remain unchanged. No automatic
migration, deployment, proof or evidence promotion.

## Authority and scope

GPT is a proof-development worker and status observer, not a writer
of the unconditional flag and not an independent certification
authority. The trusted Netcup manager alone publishes the branch flag
after exact A -> B final certification, unchanged artifact publication
with actual byte readback, and durable verified identity registry index.
The flag classifies the exact assigned implication only, not B alone,
an entire Spine, or an unrelated theorem. Bare successful compilation,
source commit, GitHub check color, log text or an unauthenticated flag
cannot authorize an unconditionality sign.

At registration explicitly authorize the assigned branch and the
branch-local evidence path .spinal/UNCONDITIONAL.json (default).
Record it in the reviewed delivery/layout authorization independently
of the mathematical proof path allowlist. An absent authorization,
existing conflicting flag, different branch/contract or unauthorized
tree modification blocks the transaction. Existing BRANCH_STATE.json
may mirror the evidence status only if separately authorized; it is
not a substitute for the exact evidence flag.

## Autonomous branch flag gate

1. Complete the v1.12 identity finalization through matching
   NETCUP_FINAL_PASS, NETCUP_PUBLISHED_BINARY and durable registry
   ingestion. Remain CLOSING. No GPT commit, CI job, or polling trigger.
2. Prepare canonical flag bytes conforming to
   schemas/LEANER_BRANCH_UNCONDITIONAL_FLAG.schema.json, binding exact
   project, assigned branch, provider pin, original request and
   digest, closure/contract/lease/generation/workspace epoch, certified
   source commit/tree, canonical identity/type and endpoint identities,
   foundation/environment/library lock, accepted axiom policy, final
   receipt, actual published bundle, publication readback receipt,
   registry index and catalog revision/digest. Set
   unconditional_flag=true, evidence_status=FROZEN_UNCONDITIONAL.
   Persist an authenticated host record of the exact flag-byte digest
   under the trusted Netcup receipt authority. No secrets in Git.
3. Create a metadata-only flag commit on the authorized bridge
   branch using exact expected head equal to the certified source
   commit and a non-force compare-and-swap. Predefined message:
   [SPINAL][FROZEN-UNCONDITIONAL] <bridge_id> <contract_sha256>
   The flag commit is a child of the certified source commit; its
   only new/changed path is the authorized flag path. It does not
   change the certified Lean source, dependency locks, proof payload
   or provider pin. Do not recompile solely for this metadata commit.
   The flag records the certified source commit, not its own commit
   SHA, avoiding self-referential Git hashes. A commit message alone
   never grants closure. Preserve old evidence records.
4. Read the actual remote branch head and flag bytes back. Verify
   exact flag commit/tree and parent, metadata-only diff, identical
   certified source inventory, exact flag-byte hash, authenticated
   manager record and all evidence bindings. Persist the flag commit,
   flag tree, verified flag digest, flag path and authenticated
   verification receipt digest outside the flag itself.
   On ambiguous delivery, reconcile the identical existing flag and
   commit rather than duplicating or overwriting. A conflicting head,
   hash or flag blocks closure; retain the fenced lease, candidate and
   existing registry evidence. Do not force-push, silently rebase or
   erase evidence. No new sign while flag verification is pending.
5. Only after successful readback persist the terminal BRIDGE-CLOSED
   result and safely release the matching lease. If release fails,
   report RELEASE_PENDING separately. A completed proof and its
   verified flag are not invalidated by release failure.

## GPT worker observation gate

Use the existing authenticated STATUS read for the original FEED.
The terminal v5 response retains its existing closure object and
adds the mandatory branch_flag object inside data (no new route or
change to the v5 wire-level closure fields). The object matches
templates/LEANER_BRANCH_FLAG_STATUS.json, including the flag path,
remote flag commit/tree, digest, verification receipt digest,
unconditional flag and readback verification. The manager must
independently verify actual evidence before returning BRIDGE-CLOSED
under this profile; the frontend's response-shape check alone is
insufficient.

Before emitting the sign, GPT observes the authenticated matching
terminal receipt and independently reads the assigned GitHub branch
at its exact flag commit, confirms the flag bytes/fields and the
certified source identity, and verifies the branch head and the
flag's matching evidence references. Compare the flag-byte digest
using the exact canonical bytes or an independently verified
byte-hash result; do not pretend to possess the host signing secret.
Use only verified current branch evidence; unknown or mismatched
transport/readback, flag, scope or receipt => report obstruction
without a sign. If the branch has advanced beyond its verified flag
commit, report the historical certification separately and withhold
a current-branch sign pending independent reconciliation. No sign
from a stale branch flag or unrelated earlier closure. Repeated
polls may observe the same immutable closure idempotently.

The exact existing worker sign is:
  🟢 BRIDGE-CLOSED
It means the assigned directional bridge is frozen unconditional
with matching published evidence, durable index and branch flag.
Do not emit the stronger Spine-sealed signal (🟢 !=!) without its
separate integrated seal. An antecedent A in p : A -> B remains an
explicit premise; no hidden extra hypotheses are allowed.

## Runtime boundary

Manager flag writer, authentication, Git readback, terminal status
integration and worker verification remain to be implemented and
verified. The new schema and fixture are not evidence or an active
flag. No actual downstream flag written by this provider update.
No local Lean/Lake/kernel audit, CI compiler, server deployment or
compiler admission. The five public API routes remain unchanged.

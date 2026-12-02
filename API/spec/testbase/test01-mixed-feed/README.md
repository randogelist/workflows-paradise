# Test 01: mixed 25-line FEED and automatic SUCCESS_SNAP

Status: **PREPARED / NOT_RUN**. The API/runtime adapter is not implemented or
registered by these files. [protocol.json](protocol.json) preserves the historical acceptance gates. The historical sequence below is read-only. For new work, the [current policy](../../workflow.json) and [wire recipe](../../examples/test01-blueprint.json) require native E admission and native artifact retention. No Netcup dispatch is authorized.
[fixture.json](fixture.json) contains the exact damaged baseline and 12 patches.
The [OpenAPI blueprint](../../openapi.json), [protocol rules](../../PROTOCOL.md)
and [wire-message recipe](../../examples/test01-blueprint.json) define the proposed
request mapping. The recipe has unresolved runtime placeholders, not live
registration identifiers or fabricated success receipts. Validate the wire
contract with [check_api.py](../../check_api.py); the runtime adapter remains
unimplemented.

## One endpoint

Use [CASE016: Cayley graphs](../cases/Mathlib/Combinatorics/SimpleGraph/Cayley.lean).
Its 150 physical source lines divide exactly into six 25-line windows. The target
is `SimpleGraph.mulCayley_compl_singleton_one`: a group's Cayley graph generated
by all elements other than 1 is complete. The historical plan required Netcup to resolve/verify the exact
elaborated type in a separate reference context before ARMED. Work compilation
uses fresh owned-module outputs and excludes the preflight-loaded/cached target
from closure evidence; every result must bind the current source and attempt.

## Test sequence

1. The coordinator preprovisions the isolated assignment with the damaged full
   source, pinned Mathlib environment with Lean 4.33.0, one target and branch/worker scope.
2. GPT registers through `RESET_TARGET`, binding the existing SUCCESS_SNAP
   contract. Initial registration uses the actual authorized bootstrap scope;
   an existing workspace uses its current fence. Do not invent a lease or zero
   generation. Require the real signed `ARMED` receipt before any FEED.
3. For each window, send its wrong 25-line patch, observe the matching attempt,
   then replace that same window with its original correct 25 lines. Observe
   attempts 1–11; after FEED 12 withhold STATUS for the configured bounded
   autonomy interval. Exactly 12 FEED submissions: six wrong, six correct; no appended copies.
4. The final repair restores the original file byte-for-byte. Whole-module
   compilation and exact target audit must pass before snap can be claimed.
5. Stop mutations. Under the historical plan Netcup would finalize, store the binary, create
   the authorized `_unconditional` branch, publish and verify the evidence
   flag, and persist `SUCCESS_SNAP`. Report release separately.

The 50/50 ratio is about payload classes, not successful compiler runs. Earlier
correct windows still leave faults in later windows. Expected whole-module
outcomes are 11 failures then 1 pass; those are expectations, never fabricated
observations. Another theorem compiling, an old cached object, a partial build
or a log message cannot trigger the registered target's snap.

The GPT worker keeps exactly three internal reasoning microgoals; they are not
required API input: repair windows 1–2, repair 3–4, and repair 5–6
and close the theorem. Do not mark a proof step verified solely because its
source now matches the fixture.

## Faults, provenance and evidence

The original fixture remains unchanged. This test's derived baseline and wrong
payloads deliberately replace one executable line per window with an unknown
identifier. These are test modifications, not upstream code. Original source
copyright/license headers are retained; see [Apache-2.0](../upstream/LICENSE).
No `sorry`, admitted proof, extra axiom or weakened theorem is used.

Request acceptance and compiler failure are separate observations. A malformed
wire envelope is not one of the intended Lean failures.

Each accepted bad candidate remains current. The next patch requires its exact
source digest/revision and live registration/lease/epoch/library lock. Distinct
logical submissions have distinct request IDs; identical transport retries are
deduplicated. Infrastructure failures block the test instead of counting as
intended Lean failures. First 11 attempts must not snap.

For the autonomy check, record authenticated server event ordering: completion
must precede the first subsequent STATUS arrival after the final FEED, in one
authenticated server ordering domain. If STATUS arrives first, autonomy remains
unestablished; this alone does not show that polling caused completion. A later
successful poll alone does not establish poll independence. No GitHub polling or manual
commit/finalize route is introduced.

For the historical plan, only actual Netcup compiler results and authenticated end-to-end receipts may
produce a test pass. Missing runtime/registration/receipts leave `NOT_RUN` or
`BLOCKED`. Local and CI checks reconstruct source bytes only.

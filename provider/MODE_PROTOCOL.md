# Mode protocol

Modes govern the kind of work and its presentation. Selecting a mode does not
change MICRO/MESO/MACRO authority, authenticate a branch, promote evidence,
authorize arbitrary external actions, or weaken the exact provider pin.

## Derivation modes

- **Discussion** (also `Discussion mode`): exploratory mathematical reasoning,
  conceptual identities, candidate reductions, and comparisons. Distinguish
  established results from conjectural steps. No automatic compiler or
  publication action.
- **B-Tier** (also `B-Tier mode`): structured mathematical derivation within
  the existing B-tier contract: ordered nodes, individually reasoned edges,
  exact premises, and the first unresolved edge with its obstruction.
  No Lean verification claim. Preserve the existing stop rule.
- **A-Tier** (also `A-Tier mode`): formal Lean development and verification
  through an exclusively registered, accessible Netcup Leaner, using GitHub
  Actions solely as the authenticated request/diagnostic relay and receipt
  verification/publication channel. The independently managed Netcup service
  is the only compiler and kernel-audit execution host.

### A-Tier admission

The planned global pool has eight slots, Leaner_01 through Leaner_08, with
exclusive reservations via `Lean register` in workflows-paradise. Read
authoritative live occupation before admission; reuse only the session's
own valid reservation. An already reserved and accessible own slot remains
usable even if all slots are occupied. If all eight are held by others,
report exactly `A-Tier unaccessible` with reason ALL_LEANERS_OCCUPIED.
Do not bypass reservations, preempt another worker, or silently switch
to local execution. If the registry, assigned compiler or transport is
unavailable, also report A-Tier unaccessible with the actual obstruction;
unknown capacity is not full or free. If a slot is free but no reservation
is held, require `Lean register` before executing. Do not infer a reservation
from a GitHub runner label. The global occupation register and command contract are defined in
[Leaner pool protocol](LEANER_POOL_PROTOCOL.md). The registry is initialized;
lease enforcement and the pool service require implementation and live
verification. UNREGISTERED is not proof of accessibility.

A-Tier work uses explicit authorized Netcup requests and matching toolchain,
dependency, source and interface pins. Work passes, final passes, published
binaries, frozen bridges and sealed Spines remain distinct. Mode selection
does not itself register a worker or call CI. No local Lean, Lake, or kernel
audit; no GitHub job or child process runs Lean/Lake. Unavailable verification
retains the candidate and reports obstruction; no evidence promotion.

## A-Tier micro-target scheduling

Every Leaner works from a recorded B-Tier derived chain within its assigned mesoscopic bridge. The agent chooses a rolling set of at most three microscopic preparation targets. While one Netcup request is pending, the agent may prepare independent or explicitly dependency-blocked subsequent source fragments, inspect declarations, and plan composition; it polls the exact request between useful preparation steps. No pending result is assumed verified. Preserve immutable submitted source, Last-Good state, exact scope and the first-obstruction rule. See [Leaner micro-target protocol](LEANER_MICRO_PROTOCOL.md).

## Parse and Compile

Preserve the established commands and ordered buffer. `parse` saves the
resume mode and enters collection, deferring execution. `compile` processes
the buffered requests in order within the saved scope and resumes the prior
mode. Preserve Emit semantics. Compile is not permission to run Lean locally
or to bypass A-Tier admission. A Paper-mode annotation received in Parse is
collected with the relevant material, not independently executed.

## Paper Mode

`Paper Mode` and `Paper-mode` request presentation suitable for a future
mathematical preprint, rather than a change to the proof or evidence tier.
Use precise definitions, explicit hypotheses, theorem/lemma/proposition
statements, coherent proofs, consistent notation, cross-references and
properly attributed literature where relevant. Identify conditional
results, unproved obligations and conjectures; do not present incomplete
derivations as established or invent citations. Avoid conversational filler
and internal operational chatter in the paper text.

A standalone Paper Mode command selects preprint presentation for subsequent
relevant material until changed. When the user comments on or selects a
specific passage with `Paper-mode`, revise that passage in preprint style,
retain the surrounding mathematical context and return to the prior
presentation afterward. Paper Mode can overlay Discussion, B-Tier or A-Tier.
It does not request actual PDF creation, publication, compilation, or
certification unless explicitly requested separately.

## Mode state

Record derivation mode, collection/resume state, and presentation mode
separately. Preserve the exact active scope. Read applicable global patch
notes according to the existing live-note contract. Unknown or conflicting
state is reported rather than guessed. Mode transitions alone are not
mathematical results or closure signals.

## Default response format

Default response header: `Branch: <actual branch or none>` followed by `Target: <A-Tier | B-Tier | Discussion | explicit custom target>`. Report actual resolved state; do not invent branch names or imply authentication. For an unavailable requested A-Tier, state the obstruction after the header. Pure Parse acknowledgments, Notes listings and manuscript content retain their specific formats; when presenting a paper passage, the header is outside the manuscript.

## Persistent container sessions

A-Tier also requires the matching persistent container/session to be ready. An
unavailable session is not an accessible compiler. CI observer renewal or
detachment does not change reservation or evidence. Normal unregister finalizes;
explicit abort preserves candidates. See [session protocol](LEANER_SESSION_PROTOCOL.md).

A confirmed current session CI timeout automatically initiates safe timeout
unregistration and records the assigned bridge branch. Planned window expiry
or cancellation without verified timeout remains detach-only. See
[timeout protocol](LEANER_TIMEOUT_PROTOCOL.md).

A-Tier governed work uses only central workflows-paradise CI after adopting the central orchestration protocol. No mathematical repository or submodule launches its own Leaner CI. Central runtime compatibility and independent host readiness remain admission gates.

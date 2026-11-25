# Leaner micro-target protocol

## Preconditions and scope

A Leaner formalizes a recorded B-Tier derived chain, not an unscoped Lean
experiment. Recover the canonical endpoints, ordered derivation obligations,
explicit premises, first unresolved edge, exact interface revisions, assigned
mesoscopic bridge and project goal. A valid exclusive reservation and
accessible Netcup service remain mandatory for A-Tier execution.

The project goal is MACRO; the authorized bridge assignment is MESO.
The agent chooses MICRO autonomously within that MESO. A Leaner may keep a
rolling preparation window of zero to three distinct micro-targets at a time,
not three new bridge assignments. Do not duplicate another reservation's work.

## Useful work during compilation

The current immutable in-flight Netcup request is tracked separately from the
preparation window. The conservative default is at most one outstanding
compiler request per reservation; preparation does not itself dispatch a job.
A micro-target may be the next lemma, a source cutout, import/type alignment,
an explicit adapter, a composition wrapper, or an audit surface.

1. Submit one explicit authorized request with immutable source and dependency
   pins; retain request ID, run ID when available, exact source/overlay digest
   and target.
2. Select up to three useful preparation targets from the recorded B-Tier
   chain, recording dependencies and intended signatures.
3. While the request is pending, prepare source and inspect declarations.
   Poll the same request via the authorized relay using a soft default of
   300 seconds, earlier or later according to useful preparation work and
   available diagnostics. Do not wait artificially for a scheduled boundary.
   Avoid idle tight polling or duplicate submissions. Do not modify the
   submitted payload or its identity while it is running.
4. On matching result, reconcile diagnostics, Last-Good state and prepared
   targets. Promote only the evidence level actually supported. On failure,
   repair the blocked obligation and invalidate or recheck dependent drafts.
5. Replenish completed or blocked targets within the three-target limit and
   submit the next admissible fragment through an explicitly authorized request.

When a preparation depends on the pending or unresolved result, label it
PREPARED_CONDITIONAL or BLOCKED, with the exact missing obligation. It may
be drafted against an explicit hypothesis, but must not be presented as an
established derivation, compiled by hiding a premise, or promoted as verified.
Preserve the B-tier first-obstruction stop rule for actual derivations.
Static preparation of later material does not close that obstruction.

## State and recovery

For each preparation target retain an ID, exact intended proposition or
declaration, dependencies, status and candidate reference. Retain the in-flight
request identity separately, with the last observed state and evidence.
An unavailable result is not PASS. Reconcile the exact request before
retrying; do not create duplicate jobs merely because the response is delayed.
If the active interaction ends, retain the recoverable state and resume
polling on a later interaction, unless separately authorized automation
exists. A persistent Netcup job may continue without an active GPT; this
does not imply GPT is running in the background.

The template at templates/LEANER_MICRO_STATE.json is illustrative, not an
occupation registry or a live reservation. No mode or target selection
authorizes compilation, publication or evidence promotion independently of
the existing request and certification contracts.

Local Lean, Lake and kernel audits remain forbidden. GitHub Actions remain
transport and publication only. All Lean execution is on the independent
authorized Netcup service. This protocol defines agent behavior; it does
not deploy the eight-Leaner pool, overlay transport or a new poller.

See the global [Leaner pool](LEANER_POOL_PROTOCOL.md) and [work-request transport](LEANER_TRANSPORT_PROTOCOL.md) contracts for ownership, polling and automatic safe release. The preparation state is not an occupation registry.

Within a persistent session, reject new micro work after an authenticated
FINALIZE or ABORT trigger. Drain/reconcile the exact outstanding request and
retain candidates on observer timeout/disconnect. A verified current CI
timeout initiates safe timeout-abort/unregistration; see LEANER_TIMEOUT_PROTOCOL.md. See
[session protocol](LEANER_SESSION_PROTOCOL.md).

The GPT polling cadence is adaptive, not a mandatory interval or an implied
background agent. Retain the request ID and latest observed sequence across
turns. Consume terminal results whenever accessible; do not assume a result
exists solely because five minutes elapsed. See LEANER_CONTAINER_TRANSPORT_PROTOCOL.md.

## Adaptive source batch sizing

The 25–100-line range is a repair heuristic, not an admission ceiling.
A single explicit work request may carry a complete coherent lemma group,
whole changed Lean files, or a larger multi-file source block (hundreds
or thousands of lines) within its authorized mesoscopic bridge and recorded
B-Tier chain. Choose size according to dependency coherence, expected
diagnostics, reusable objects and measured resource cost, not a fixed LOC
threshold. Larger batches do not expand the mathematical goal, admit a new
bridge, conceal an unresolved premise, or authorize extra compiler requests.

Suggested nonbinding sizes: 25–100 lines for focused repairs; 100–500 for
coherent lemma groups; 500–2,000 for larger related blocks; more than 2,000
when coherent and within the verified runtime budget. No universal hard
line-count cap. These ranges are guidance, not a guarantee of capacity.

Keep at most one outstanding compiler request per reservation and up to
three preparation targets. The existing gateway permits at most 20 explicit
target modules per work request and limits control JSON to 1,048,576 bytes.
Source length is independent of either limit. Carry large source in an
exact committed tree or a reviewed immutable hash-bound overlay referenced
by the request; do not embed arbitrary large source archives in control
JSON. Use separate authorized requests if the target-module cap or verified
resource/transport limit is exceeded. The ZIP overlay path is a target
contract, not a deployed capability. Set and verify archive compressed and
expanded byte, member-count, per-file and disk quotas before enabling it.
Do not relax source/path/hash checks, CPU/RAM/timeout limits or immutable
dependency caches to accommodate larger batches.

Track changed lines/files, target modules, source bytes, archive bytes when
applicable, compile duration, first error and exact result classification.
On failure retain the submitted source and Last-Good, isolate the first
blocked obligation, shrink the next repair batch as useful, and reconcile
dependent drafts. No partial result silently certifies the whole batch.
See templates/LEANER_SOURCE_BATCH_POLICY.json (provider policy and
nonbinding sizing examples, not a live runtime configuration).


## Branch-bound Leaner job (v1.6.3)

The Leaner formalization job consumes the mapped B-Tier manuscript for the one assigned directional bridge. Use relevant cutouts and compatible binary supplies. Prefer immutable source amendments in the persistent workspace, without routine mathematical source commits when verified overlay transport is available. Observe the exact central session/run and matching request; use status snapshots if live logs are unavailable. Candidate readiness is distinct from certified completion. See LEANER_JOB_PROTOCOL.md.

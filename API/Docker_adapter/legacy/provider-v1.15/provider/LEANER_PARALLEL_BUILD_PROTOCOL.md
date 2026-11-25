# SPINAL_PARALLEL_BRIDGE_V1 / SPINAL_BUILD_PROFILE_V1

**Profile scope (v1.9.0):** For new explicitly adopted NATIVE_LOCKED_AUTO_CLOSE sessions, [LEANER_LOCKED_IMPLICATION_CONTRACT.md](LEANER_LOCKED_IMPLICATION_CONTRACT.md) controls automatic closure, mandatory closing rebuild and measured annotations, source delivery, publication and terminal response. The v1.8.0 NATIVE_COMPILE_ONCE and older LEGACY_CI exact pins retain their original requirements. No automatic migration or evidence promotion.


**Profile scope (v1.8.0):** For newly explicitly adopted native sessions, [COMPILE_ONCE_PROTOCOL.md](COMPILE_ONCE_PROTOCOL.md) is authoritative for certification, publication, observation and release. Earlier CI job, repeated rebuild and replay requirements apply only to legacy pinned CI profiles. All shared source, dependency, scope, proof-audit and safety requirements remain in force. No automatic migration.


## 1. Fresh artifact reconstruction

For new Leaner closure under v1.6.4, after the exact source checkpoint and
authenticated Netcup final pass, upload candidate package A quarantined
in workflows-paradise. The independent Netcup replay service retrieves
the actual A artifact by immutable ID/digest, restores the exact pinned
environment, imports and independently kernel-replays the original binary
objects, checks exact bridge type and accepted transitive axioms. Only
after A replay passes, cleanly rebuild the exact packaged bridge source
and required project-owned module closure in a separate fresh Netcup
workspace. External dependencies and Mathlib are verified immutable
caches, not rebuilt from zero. No mutable work-container outputs imported
into this clean build. Collect timing and resource metadata.

The clean rebuild produces package B, with its own dependency-complete
inventory, exact source/tree and environment, authenticated final-pass
receipt, rebuild receipt and hash. Record A -> replay(A) -> rebuild -> B
lineage. Preserve A as provenance; never mutate A or transfer its replay
receipt to different bytes. Upload B separately as quarantined and
reinstantiate/replay the actual B artifact in a fresh compatible Netcup
environment. For simplicity this second upload/replay is required even if
inner bytes happen to match A. Only after B's own matching audit and
replay, clean rebuild evidence and complete lineage pass, publish the
unchanged B inner package and its evidence. GitHub verifies and handles
transport envelopes, never compiles. Record final artifact and durable
index; only then FROZEN_UNCONDITIONAL and safe unregister. Failure retains
candidate and lease. A successful import, source rebuild, or CI job is
not unconditional closure. Exact target, interface and transitive axiom
audit plus independent kernel replay remain mandatory.

This refines the v1.6.3 two-fresh-check rule. The immutable-inner-bundle
rule applies separately to A and B; the published artifact is the actually
replayed clean B, not an unverified substitution. Prior certifications
under their original pins are unchanged. The existing publication YAML,
ci-relay and session finish contracts require extension for this lineage;
do not run them as if the new gate were implemented.

## 2. Measured timing metadata and ASCII comments

During the clean build, record actual source commit/tree, source inventory
and module hashes, Lean patch version, image/environment lock, cache
identity, machine CPU/RAM and effective cgroup quotas, run/request ID,
profiling method and overhead, compiler options and observed outcomes.
Collect module/phase elapsed time, CPU time and peak RSS where measured;
retain start/end monotonic times and the source/declaration boundary.
Record null for unobserved values, never invent a duration. Prefer a
reviewed Lean profiler and host/Lake job instrumentation. Lean v4.33.0
source revision d8b18978322de05a8f3dba51ef03cf5461676c17 contains
src/Lean/Util/Profile.lean and src/Lean/Util/Profiler.lean; exact flags,
event mapping and runtime overhead must be tested on Netcup.

A reproducible profiling baseline may use one admitted CPU allocation
and deterministic build order to locate cumulative elapsed checkpoints.
Parallel trace intervals may overlap; do not sum their wall-clock values
as serial elapsed time. The 30-second marks are soft measured thresholds
in the profiling view, not timeouts or artificial waits. Map a threshold
to the next verified complete declaration boundary; a single expensive
declaration may cross many thresholds. Never cut a proof term, syntax,
namespace/section scope or unresolved local context at a clock boundary.
Example ASCII annotation at a safe boundary:

  -- SPINAL_PROFILE checkpoint=30s observed_end=34.2s segment=S01
  -- SPINAL_PROFILE checkpoint=60s observed_end=63.8s segment=S02

The above numbers are examples only, not measured results. Store the
machine-readable profile as a hash-bound sidecar and provide an annotated
ASCII Lean source VIEW derived from the exact source. Keep original
certified source bytes immutable; do not silently insert comments into
a previously certified .lean file. If comments are to become actual
project source, commit them before a new exact-source certification and
rebuild/replay that source. Comments do not change the proof dependency
graph or certify a module. They are navigation and scheduling hints.

## 3. Dependency-aware segmentation

From the B-Tier derivation and actual Lean declaration/module import
graph, identify candidate complete proof fragments with explicit
interfaces, shared definitions and imports. Use measured durations to
balance work; target about 30 seconds per segment when coherent, but
permit arbitrary size and longer expensive declarations. Do not split
solely by lines or elapsed time. Preserve exact canonical signatures,
namespace/section parameters, instances, attributes, syntax, definitions
and all actual dependencies. A segment may be an independent subbridge
E_i -> E_j or a supporting proof module. The dependency graph must include
actual elaboration/import/native requirements, not just the mathematical
implication order. Uncertain dependencies block the proposed parallel
split. Do not turn unresolved lemmas into hidden axioms or admissions.

When a long chain consists of independently provable implications
f_i : E_(i-1) -> E_i on shared canonical interfaces, each leaf proof
can compile without the other leaves. Create explicit composition modules
with two children:
  F_(i,k) = F_(j,k) composed with F_(i,j)
Each internal node imports only compatible verified child/module closure,
checks exact intermediate interface identity, and composes actual theorems.
Build ready disjoint merges concurrently, in dependency order. For 16
independent leaves the merge shape is 16 -> 8 -> 4 -> 2 -> 1.
For non-power-of-two counts, carry an unmatched segment to the next
level. The planner emits topology only; GPT supplies Lean composition
modules and the independent compiler verifies them. No byte-level
concatenation or rewriting of .olean files. No proof result from a plan.

A genuinely sequential declaration chain must run in dependency order
unless a mathematically valid interface refactor creates independent
obligations. Each new cutout/refactor has its own exact source inventory
and verification. A 30-second profile alone cannot prove independence.
One MESO bridge and one in-flight request may contain an internal DAG;
this does not create new Leaners, duplicate obligations or extra requests.

## 4. Resource budget and scheduler

A 16-core build is a target capability, not the current machine capacity.
The previously observed Netcup machine had 8 logical CPUs; rediscover
actual online CPUs, cgroup quotas, memory and concurrent demand before
execution. The scheduler uses min(requested cores, verified available
and admitted host cores), accounting for Lean/Lake internal parallelism,
native tools and all other active leases. Reserve memory and CPU tokens
per active segment, enforce the global initial two-heavy-request cap
across leases, and respect disk/PID/time/watchdog limits. One bridge may
use several independent module tasks inside its one authorized request.
Do not start 16 full Lake processes or assume 16 simultaneous jobs can
fit memory. Unknown resource costs require conservative review.

Use a DAG scheduler with topological readiness, measured task estimates
and critical-path priority. Give each ready task a compatible isolated
build output or a reviewed shared Lake scheduler with collision-free
ownership; attach dependency-complete child objects read-only. Verify
outputs, locks and hashes before making them available to dependents.
Cancel/block descendants after a failed node; retain Last-Good and
reconcile before retry. Never merge unverified or stale-generation output.
Only exact final bridge audit and the full certification pipeline close
the job. No automatic scope change or evidence promotion.

For ideal independent equal-cost leaves (one core each) and four
merge levels, time is the longest leaf duration plus the four merge
durations when capacity suffices. Real speedup is bounded by the actual
critical path and resource budget. In a precedence scheduling model,
T >= max(critical_path, sum(core_reservation * duration) / core_budget).
This is a model, not a performance guarantee.

## 5. Prepared implementation

templates/LEANER_BUILD_PROFILE.json and LEANER_CLEAN_ARTIFACT_LINEAGE.json
are fixtures, not measurements or receipts.
ops/netcup-containers/candidate-v1/manager/parallel_plan.py is a pure
planning candidate. It computes balanced chain composition topology and
a deterministic estimated DAG schedule under explicit CPU and RAM budgets.
It launches no process, cannot establish dependency completeness, and
does not authorize a compiler. A verified actual source/module DAG,
resource admission, ready-task execution, actual result reconciliation,
timing instrumentation and publication lineage adapters must be
implemented and tested independently on Netcup. No local Lean/Lake or
kernel audits; no GitHub Actions compilation.

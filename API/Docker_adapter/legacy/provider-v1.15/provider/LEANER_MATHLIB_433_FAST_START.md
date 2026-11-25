# LEANER_MATHLIB_433_FAST_START

An explicitly separate performance profile, not the default Mathlib-free
library environment. It does not replace existing exact provider pins,
canonical interfaces, certification policy, identity-lock or active
workspace contracts. No production compiler admission from this profile
without independent authorization and foundation/import/axiom audit.
No local Lean/Lake/kernel execution. All Docker image construction,
cache helper work and fixed Lean smoke/benchmark invocations occur only
in the operator-approved independent host service on Netcup. GitHub CI
does only syntax checks and receipt observation.

## Pinned inputs

Lean v4.33.0 and the existing actual Netcup Lean/Git base image ID and
receipt hash are locked in profile-lock.json (observed image-inspect
run 45595808829). Mathlib tag v4.33.0 resolves to
db584cd6d46c92f209a44c0f1c829460d327499d, exact lean-toolchain and
lake-manifest Git blob IDs and all eight dependency commits recorded.
The image uses the upstream cache helper with master,legacy cache
sources only, no unsafe fork scope. One-time initial provisioning may
build the cache helper and install fixed OS tooling. No Mathlib source
rebuild fallback. Cache unavailable or failed offline import blocks.
Retain all source, compiled artifacts including private/server parts,
traces and native files in the cached tree. The final Docker stage copies
only the hydrated source/build tree and saved Lake environment rather
than the temporary compressed download cache. Git remains installed.
Initial apt resolution is not a fully pre-pinned reproducible OS package
set. The actual image ID and cache inventory identify this candidate;
upstream cache hydration is not independent proof certification.

## Startup generations

G1: fresh isolated read-only offline container, Lake env -> Lean.
G2: fresh identical container, direct Lean using the actual precomputed
Lake environment (no Lake initialization at each invocation).
G3: resident isolated container, direct Lean via docker exec, eliminating
container create/start from each work invocation, not reusing the Lean
process or its elaborated environment. Report the one-time resident
setup separately. A future G4 persistent Lean language server would
need a separately measured protocol and isolation policy.

Verify narrow Mathlib.Data.Nat.Basic and full Mathlib imports offline
first. Compare the same fixed trivial declaration within each import
case. Five interleaved samples per generation, after one warmup; record
every sample, median/min/max/nearest-rank p95, and speedup against G1.
Same actual image, CPU/memory cap, no network, no credentials, no host
mounts. Natural warmed OS page cache, not a controlled cold disk cache.
Do not claim startup improvements until measured. A failed generation
is BLOCKED; no synthetic timing or inference from a version command.
This is a throughput/latency experiment, not a Lean proof result.
All test containers are fenced by their exact owned label and cleaned up.

## Operator bootstrap and observation

Use verified stage-provider.ps1 -Revision REV -BuildMathlibProfile.
The operator authorizes one pinned release and independent systemd
spinal-mathlib-perf@REV.service. No automatic repeated deployment,
no change to the working Docker adapter or five mathematical routes.
Do not run with active production manager. The job builds and benchmarks
once, preserving private logs and root-owned non-secret status/results
under /var/lib/spinal/mathlib-perf/observations/REV.
A sole new event under ops/netcup-mathlib-perf/events/ triggers read-only
CI observation of exact matching status/results digests. No CI Docker
or Lean. Failed builds retain diagnostics; no fallback to local or full
Mathlib compilation. Actual profile/image/import/benchmark receipts
remain outstanding until observed. Existing Mathlib-free library cannot
ingest Mathlib-dependent proof artifacts under its original profile.

The operator build requires at least 32 GiB free in Docker storage before
hydration, and at least 3 GiB available to the capped benchmark. Runs
are serialized. Cleanup time is excluded from successful fresh-run
latency samples. A resident exec timeout aborts and cleans up the test
container instead of measuring overlapping work. A STATIC_CHECK event
validates syntax only; STATUS reads actual host receipts.

## Revision 2: permission repair and independent observation directory

The first operator-approved run at 0f32b64bd226b0d86aa99b72c4bf867c606960d5
failed during Docker build before hydration (reported by operator):
`provision.sh: Permission denied`, exit 126. The tools layer succeeded.
Keep that failed release, unit and receipt intact. The new Dockerfile
explicitly precreates root-owned readable/traversable script directories,
reasserts file and directory modes after COPY, and tests access as
UID/GID 10000 before hydration and before runtime readiness. The base
image, compiler, Mathlib/dependency pins and three benchmark generations
are unchanged. Cache hydration must still pass on Netcup.

The new installer installs a separate spinal-mathlib-perf-v2@REV.service
and writes only non-secret root-owned status, progress and result receipts
under /var/lib/spinal-mathlib-observations/REV (0755 directories, 0644 receipts).
Private logs and existing SPINAL permissions remain unchanged. No ACL
package, parent permission relaxation, old unit modification or restart.
The v2 observer checks this dedicated path and validates exact revision
and result digest; the historical v1 revision retains its old location.
The root bootstrap checks runner traversal before starting the new job.
Actual Docker failure hints are fixed sanitized categories, never raw logs.
No compilation in CI, no local Lean, no source-rebuild fallback.

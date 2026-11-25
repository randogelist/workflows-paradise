# Existing Lean image reuse — candidate v1

This is an additive implementation candidate under provider v1.6.0,
not an installed manager, a new admission policy, or a proof result.

Initial deployment target: exactly leanprover/lean4:v4.33.0 on Linux amd64.
Reuse an administrator-reviewed existing image matching that version.
Lean 4.33.1 and other versions are outside this initial deployment; do not
change existing project pins or reuse incompatible compiled objects. No Lean source
compilation, no per-Leaner reinstall. Select an exact base manifest digest
and image config ID, verify its package/native ABI and toolchain inventory,
and instantiate the image lock. The Methboke Dockerfile referenced in the
lock is an existing 4.33.0 image recipe, not evidence that a corresponding
image is already present on Netcup. Do not assume dated or latest tags
contain the required Lean patch. A local-only image without a verified
distribution digest requires a reviewed immutable image export/lock before
use under the provider's existing compatibility gate.

The preferred zero-rebuild variant mounts worker.sh read-only at
/opt/spinal/worker.sh into the exact reviewed base. Alternatively the thin
Dockerfile adds just this wrapper, with no RUN instructions and no package
or compiler installation. The independent Netcup administrator/manager
must choose and verify the exact 4.33.0 base and resulting image identity before
starting any worker. Do not build or run this image from a GitHub CI job.

The actual compiler is the exact verified distribution at /opt/lean/bin,
mounted read-only by the independent host manager (an existing image
toolchain may be staged into that store after verification). Do not use
elan shims or dynamically select/download a compiler in a work request.
All writable HOME and project/build paths are private to one reservation.
The project is at /work/source and has its exact lean-toolchain and
lake-manifest.json. Lake dependency source and compiled-object closure
must be prepared by the manager from verified read-only caches, with
private output directories and correct package paths; the wrapper does
not construct or certify that closure. No shared writable dependency
caches. Native compiler dependencies must already be present and pinned.

Wrapper operations (fixed argument vectors, no shell RPC):
- idle: lightweight sleeping PID, no compiler execution.
- probe: exact Lean version and tool capability check on Netcup.
- check MODULE: diagnostics for an existing standard-layout .lean file.
- build MODULE...: incremental Lake build for explicit module targets
  (1–20). No implicit lake update or cache hydration.

The host manager must provide exact lease/generation fencing, source and
tree verification, plan and dependency inventory verification, runtime
resource limits, network isolation, immutable mounts, a separate host
control/heartbeat loop, bounded log capture, persistent result identity
and reconciliation before invoking any operation. No Docker socket, host
credentials or receipt key in the worker. Run as nonroot with read-only
container root, no capabilities, no-new-privileges, private bounded tmpfs,
and only the approved private writable workspace. The wrapper is not a
security boundary; project code and Lake configuration are untrusted.

The host manager, not this script, is responsible for authenticated
request/result routing. Gateway probe/acquire/release/work are not yet
implemented by this candidate. The wrapper does not implement status
publishing, session exit handling, finalization, kernel auditing, signing,
or clean artifact replay. Its exit code and stdout are diagnostics only.
Never promote evidence from a wrapper invocation or enable admission until
all applicable reviewed host controls and live Netcup verification pass.

The provider's eight logical slots and two-heavy-request initial limit,
soft 300-second reporting, exact reservation lifetime and evidence
ceilings remain unchanged. No downstream pin or workflow rule is changed
by staging these candidate files.

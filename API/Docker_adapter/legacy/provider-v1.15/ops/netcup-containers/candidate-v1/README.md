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
- native MODULE...: request explicit +MODULE:leanArts, :c and :c.o
  facets in a single Lake invocation (1–20 modules).
- native-library static|shared LIBRARY: build the named root-package
  library's static or shared facet. No ad hoc linker invocation.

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

## Native candidate wrapping

The exact Lean v4.33.0 upstream revision is
leanprover/lean4@d8b18978322de05a8f3dba51ef03cf5461676c17.
See src/lake/Lake/CLI/Help.lean and src/lake/Lake/Build/Facets.lean.
Use the explicit c.o facet to select C objects rather than a possibly
different configured backend. Static/shared library targets must be
declared in the project's reviewed Lake configuration. The manager
must separately authorize the precise native targets in its work plan;
the gateway work request schema has NOT been extended here.

After a build the independent manager stages a private frozen snapshot
with canonical source/, lib/lean/, native/ir/ and native/ layout. Preserve
all dependency-complete Lean import artifacts (including split olean/IR
sidecars when required), native libraries, runtime dependencies and link
metadata. Record the actual source, lease, work request, image, environment,
dependency and native ABI lock identities in NATIVE_PLAN.template.json's
schema. Replace every fixture digest with its measured exact value.
Resolve real Lake output paths; never guess that a file exists. The
template is not an authorization or evidence record.

Run pack-native.py using python3 -I in a separate unprivileged isolated
packaging process on Netcup with the snapshot read-only and a private
writable output directory. Use --snapshot PATH --plan FILE --plan-sha256
DIGEST --output PATH.tar.gz. It packages only explicitly listed,
hash-matching regular files, requires Lean import objects and generated C
and C objects for each named module, checks elementary x86-64 ELF
header/normal ar magic, and emits a deterministic candidate archive and
hash inventory. It rejects symlinks, hardlinks, unsafe paths, mismatched
hashes, thin archives and output overwrite. The host must stage real
copies into the frozen snapshot rather than hardlinks into a live cache.
The host must enforce the output quota and verify actual immutable
snapshot, identities, all required sidecars/import closure, static archive
members, symbols, linker/runtime dependencies and exact native ABI
independently. A supplied ABI digest and link-metadata file are NOT
evidence of verification. No untrusted native code is executed by this
packer. No ldd on untrusted objects.

This is an additive candidate supplement, NOT the authenticated final
bundle.tar.gz/manifest/receipt contract. Its maximum classification is
SOURCE_CANDIDATE. The separately trusted finalizer must perform exact
source and theorem/axiom audits and produce the actual dependency-complete
package; fresh independent Netcup replay and central publication are
still mandatory. C/native objects are runtime artifacts, not proof
certificates; Lean erases proof terms during code generation. No automatic
native binary publication or evidence promotion is enabled.

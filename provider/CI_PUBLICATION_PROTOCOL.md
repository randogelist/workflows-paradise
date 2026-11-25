# Downstream CI publication and binary replay

Every adopting proof project installs the exact provider-pinned template
`templates/ci/spinal-publication.yml` at
`.github/workflows/spinal-publication.yml` on its reviewed default workflow
branch. The provider contains no mathematical proof payload; reviewed transport and host infrastructure source is allowed.
This template is a deployment contract, not a claim that the required
transport adapter, runner, finalizer, or replay service is already installed.

## Trust and inputs

CI call requires a scoped TRIGGER_READY event and an existing authenticated
NETCUP_FINAL_PASS for the exact source commit/tree, repository, branch,
canonical theorem/type, accepted transitive axioms, exact Lean toolchain
(including patch version), dependency manifest, and binary digest.
Use explicit workflow_dispatch or the explicitly authorized session workflow_call
handoff, never implicit compilation or publication on a source push. Both entry
points must satisfy the same exact trigger, source and receipt checks. The workflow definition must be reviewed and run on the
default branch; check out the exact requested source separately as inert data.
Do not run source checkout scripts, Lake configuration, or arbitrary commands.
The relay runner must be isolated and limited to reviewed authorized projects,
with no root privileges, Docker socket or compiler invocation capability.
Protect the workflow branch and enforce runner access outside the workflow;
a ref check inside a job is not an access-control boundary. Do not admit
untrusted branch or pull-request jobs to the privileged relay runner. If
repository-level controls cannot enforce this, use a separate restricted
relay repository or service before enabling the workflow.

Prerequisites: provision a runner labelled spinal-relay and a trusted,
administrator-installed relay adapter at /opt/spinal/bin/ci-relay, with
its reviewed version recorded in the deployment configuration. Adapter
and service credentials must be outside source checkout and Git.
A missing executable, authorization, final receipt, replay service,
resource or incompatible cache is an obstruction; fail closed. The
adapter is not provided by this documentation template and must be implemented
and verified before enabling it. It may use only explicit allowlisted
authenticated operations. It must not launch the Netcup compiler service.

## Publication stages

1. Resolve the authorized event and source SHA; check out that exact commit.
2. Retrieve the immutable final-pass receipt, receipt.hmac and bundle.tar.gz
   produced by the independent Netcup finalizer. Authenticate the receipt,
   match trigger, repo, branch, exact Git commit/tree, toolchain, dependencies,
   theorem/type, endpoints and permitted axiom policy; verify source hashes,
   bundle digest and size.
3. Safely inspect and extract the archive in private scratch storage. Reject
   traversal, absolute/duplicate names, symlinks, hardlinks, devices and
   unexpected entries; enforce size/count bounds and member hashes.
   Repack only the outer transport envelope (GitHub archive/metadata). Retain
   original authenticated inner bundle bytes and receipt unchanged.
4. Upload a quarantined candidate artifact. Record its repository, run ID,
   artifact ID and SHA-256 digest. A candidate is not certified or reusable
   as a frozen bridge.
5. Relay an explicit authenticated replay request to the independently
   managed Netcup service. The service retrieves that exact candidate
   artifact from GitHub, checks its artifact and inner bundle digests,
   safely unpacks it into a new isolated container with the exact pinned
   Lean 4.33.x (or project's exact other version) and dependency environment.
   No mutable candidate build state, no network dependency drift, no silent
   proof rebuild. Restore verified dependencies and import canonical modules.
   Compile only the consumer/audit wrapper if necessary. Independently replay
   the relevant theorem proof and dependency kernel checks using a reviewed
   checker; a successful import or #print axioms alone is not a kernel replay.
   Verify exact type, accepted transitive axioms and canonical interfaces.
   All Lean/Lake/kernel execution is on the independent Netcup service, not
   in a GitHub job or any child process/container launched by it.
6. Retrieve and authenticate the replay receipt. Require PASS with source,
   final receipt ID, candidate artifact ID/digest, bundle digest, environment,
   theorem/type/axioms, checker identity and audit hashes all matched. If
   unavailable or failed, retain candidate evidence and stop.
7. Prepare final publication containing the identical inner bundle, original
   final receipt and authenticated replay receipt; upload as final artifact.
   Record final artifact ID/digest and bind it to the tested inner digest and
   replay record. Verify publication identity and content; record a durable
   mirror if required by artifact retention policy. Only then may the
   CI_PUBLISHED_BINARY status be recorded. Bridge freeze additionally requires
   exact unconditional bridge signature, canonical interfaces and no unresolved
   mathematical premise. No automatic closure from CI transport success.

## Reviewed adapter interface (implementation required)

The template invokes these allowlisted commands, never a shell command supplied
by a workflow input. Validate arguments again at the service. All stages must
return nonzero on any discrepancy, with bounded diagnostics and no secrets.

- `stage --repository R --trigger-id T --receipt-id F --source-commit S --source-dir D --output O`:
  perform steps 1–3, emit O/candidate/ with original final receipt and bundle
  plus a verified transport manifest. Do not run Lean.
- `replay --repository R --trigger-id T --receipt-id F --source-commit S --run-id U --artifact-id A --artifact-digest H --staging O`:
  request/retrieve the independent Netcup replay in steps 5–6, authenticate
  receipt, and prepare O/final/ containing unchanged bundle and evidence.
  Fail if any required check or service is missing. Do not invoke Lean.
- `record-publication --repository R --trigger-id T --receipt-id F --source-commit S --run-id U --artifact-id A --artifact-digest H --staging O`:
  verify final artifact content and digest, bind replay receipt and tested
  inner bundle, record durable location and authenticated publication metadata.
  Must not promote conditional results or close a bridge by itself.

The service must enforce exclusive worker reservations if applicable, use
isolated replay resources within the global CPU/RAM budget, and authenticate
requests and receipts. Prior frozen evidence is retained under its original
provider pin; the new replay gate applies to new promotions under this
provider. No version change alone establishes new evidence.

## Matching Leaner completion

After complete FROZEN_UNCONDITIONAL evidence and durable binary indexing,
record the existing BRIDGE-CLOSED signal and automatically initiate safe
release of the exact owning reservation per LEANER_POOL_PROTOCOL.md.
Do not unregister on work pass, final pass alone, quarantined upload, or
transport success. Failed release is RELEASE_PENDING, not a free slot.
The publication template alone does not implement this service operation.

The central work-control relay is separate from this publication workflow. It does not implement the finalizer, replay checker, or ci-relay publication adapter. No central control response may be substituted for those receipts.

## Persistent session handoff

An authorized FINALIZE event may automatically continue to this exact publication
workflow after matching Netcup final-pass evidence. Bind the durable idempotent
publication claim to session, lease generation, trigger, source and receipt;
reconcile existing artifacts before retrying. Concurrent observer retries must
not produce competing certifications. The session finish operation independently
verifies actual publication, replay, unconditional closure, durable location and
index before safe release. Job success alone is insufficient. See
LEANER_SESSION_PROTOCOL.md.

A verified timeout in a current session-owned publication/finish job is also
covered by LEANER_TIMEOUT_PROTOCOL.md. Preserve existing valid evidence and
candidate artifacts; timeout never promotes proof status. Reconcile publication
claims and fence the old lease before automatic branch/global unregistration.

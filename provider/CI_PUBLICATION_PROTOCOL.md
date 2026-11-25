# Central CI publication and binary replay

**Profile scope (v1.8.0):** For newly explicitly adopted native sessions, [COMPILE_ONCE_PROTOCOL.md](COMPILE_ONCE_PROTOCOL.md) is authoritative for certification, publication, observation and release. Earlier CI job, repeated rebuild and replay requirements apply only to legacy pinned CI profiles. All shared source, dependency, scope, proof-audit and safety requirements remain in force. No automatic migration.


All new governed publication runs execute only in
`randogelist/workflows-paradise/main:.github/workflows/spinal-publication.yml`.
Mathematical branches supply authorized exact source and proof records, not
local workflows. The central control commit and project provider pin are
separately recorded and must be compatible. The provider contains no mathematical proof payload; reviewed transport and host infrastructure source is allowed.
This template is a deployment contract, not a claim that the required
transport adapter, runner, finalizer, or replay service is already installed.

## Trust and inputs

CI call requires a scoped TRIGGER_READY event and an existing authenticated
NETCUP_FINAL_PASS for the exact source commit/tree, repository, branch,
canonical theorem/type, accepted transitive axioms, exact Lean toolchain
(including patch version), dependency manifest, and binary digest.
Use explicit workflow_dispatch or the explicitly authorized session workflow_call
handoff, never implicit compilation or publication on a source push. Both entry
points must satisfy the same exact trigger, source and receipt checks. The workflow definition must be reviewed and run on provider main; the trusted
adapter retrieves the exact authorized project source as inert data under
separate read-only project credentials. The central checkout/token is not the
proof source and must never be substituted for it.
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
4. Upload a quarantined candidate artifact. Record its central control repository, run ID,
   artifact ID and SHA-256 digest. A candidate is not certified or reusable
   as a frozen bridge.
5. Relay an explicit authenticated replay request to the independently
   managed Netcup service. The service retrieves that exact candidate
   artifact from workflows-paradise Actions, checks its artifact and inner bundle digests,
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
7. Prepare final publication of the selected replayed inner bundle, its own
   final/replay receipts and all additional required lineage evidence; for
   v1.6.4 Leaner jobs follow the A/rebuild/B selection gate below. Upload as
   final artifact.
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

Each command receives common scope arguments:
  --control-repository randogelist/workflows-paradise
  --control-commit W --project-repository P --project-branch B
  --provider-commit V --trigger-id T --receipt-id F --source-commit S
  --run-id U --run-attempt A

- `stage [scope] --output O`: authenticate the current authorized publication
  claim and retrieve the exact project source separately as inert data.
  Perform steps 1–3 and emit O/candidate/ with the authenticated original
  receipt and unchanged inner bundle. No source scripts or Lean execution.
- `replay [scope] --artifact-id A --artifact-digest H --staging O`: ask the
  independent Netcup service to retrieve the central artifact, verify and
  independently replay it, authenticate the exact replay receipt and prepare
  O/final/ with unchanged bundle bytes and evidence.
- `record-publication [scope] --artifact-id A --artifact-digest H --staging O`:
  verify actual central final artifact and durable location, bind exact source,
  receipts and replay, record the publication and its originating project index.
  Never promote conditional results or close a bridge by itself.

Adapters must enforce explicit source authorization and provider compatibility.
Resolve source commit/tree and branch from the authorized request, not a
checkout of workflows-paradise. All artifact locators name the central
repository; source provenance names the mathematical repository. Use
separate scoped credentials outside Git/CI payloads and non-force CAS for
authorized cross-repository evidence writes. A central run success is not
source-matched evidence.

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

Periodic container status and mutable GitHub Check Runs are operational
observations only. A soft 300-second reporting cadence does not delay
available terminal results or exit. The independent exact-source finalizer
and replay remain required for certification, including any native C/Lean
packaging inventory. See LEANER_CONTAINER_TRANSPORT_PROTOCOL.md.


## Clean artifact selection and lineage gate (v1.6.4)

For new Leaner-job closure the candidate in stages 1–5 is A. Verify its
own final receipt and actual artifact binary/kernel replay. Then the
independent Netcup service performs a separate clean source rebuild of
A's exact packaged project-owned bridge module closure using verified
immutable pinned dependencies, recording actual timing/profile metadata.
Obtain an independently authenticated rebuild receipt and produce clean
package B with its own matching final-pass receipt, manifest, source and
binary hashes. Record the lineage A -> replay A -> rebuild -> B. No
equality of bytes is assumed, no mutation of A or reuse of A's replay
receipt for B. Quarantine and upload B under its own artifact identity,
then retrieve, verify and independently replay actual B in a new
compatible Netcup container. Stages 6–7 select and publish unchanged B
with the complete lineage, A/B receipts and exact unconditional audits;
do not publish A as the clean rebuild or substitute unverified B.
Verify all bindings at record-publication and session finish. Keep
candidate and lease on failure or missing evidence.

This is an additional required gate under v1.6.4, not retroactive to
historical evidence. The original inner-package immutability rule applies
per candidate; the final published package must be the actually replayed
clean package. Existing publication YAML and adapter command shapes do not
yet implement this new multi-artifact lineage. The trusted ci-relay,
finalizer, rebuild receipt and fresh replay adapters require reviewed
implementation before enabling certification. No Lean/Lake/kernel work
in GitHub Actions. See LEANER_PARALLEL_BUILD_PROTOCOL.md.

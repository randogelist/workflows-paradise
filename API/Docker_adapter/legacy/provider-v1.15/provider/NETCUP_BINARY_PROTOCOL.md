# Direct Netcup and composable binary protocol

**Profile scope (v1.8.0):** For newly explicitly adopted native sessions, [COMPILE_ONCE_PROTOCOL.md](COMPILE_ONCE_PROTOCOL.md) is authoritative for certification, publication, observation and release. Earlier CI job, repeated rebuild and replay requirements apply only to legacy pinned CI profiles. All shared source, dependency, scope, proof-audit and safety requirements remain in force. No automatic migration.


## Roles

```text
Netcup mutable workspace
  -> rapid changed-module builds and diagnostics

Netcup exact finalizer
  -> clean exact-source build, exact audit, binary package, authenticated receipt

GitHub publication
  -> receipt authentication, hash verification, unchanged package publication

Downstream compatible Lean
  -> import frozen `.olean` modules and build new structures above them
```

## Transport-only relay

The transport may be direct authenticated access, a restricted SSH tunnel,
an explicit GitHub Actions relay, or a reviewed private request mailbox.
In every case an independently managed persistent Netcup service is the
compiler. A GitHub job may stage an exact authorized request and retrieve
state/diagnostics, but may not invoke Lean or Lake, directly or through its
child processes, or act as the compiler service launcher.

A relay must identify the authorized repository/branch, request ID,
source and overlay digests, exact toolchain and dependency pins, and target.
It sends only allowlisted operations to a reviewed service; no arbitrary
commands, privilege escalation, credentials in Git, or untrusted executable
payloads. The Netcup service enforces these constraints independently.
Use isolated candidate output, reviewed cache attachment and bounded
diagnostics. Missing or mismatching dependencies fail closed unless a
separately authorized Netcup bootstrap is requested. Ordinary work requests
must not silently update dependencies or rebuild the base.

A work relay can return a pending, failed, or successful external work
receipt. Its own transport success is infrastructure evidence only.
A final relay may request exact-source finalization by the independent
Netcup finalizer and retrieve its authenticated receipt and existing archive.
It cannot substitute a work receipt for final evidence. Both relays are
distinct from the final publication command. No routine source-edit push
may implicitly request compilation; explicit scoped requests are required.

## Micro-target preparation during polling

Every Leaner works from a recorded B-Tier derived chain within its assigned mesoscopic bridge. The agent chooses a rolling set of at most three microscopic preparation targets. While one Netcup request is pending, the agent may prepare independent or explicitly dependency-blocked subsequent source fragments, inspect declarations, and plan composition; it polls the exact request on a soft adaptive five-minute default, earlier or later as useful between preparation steps. No pending result is assumed verified. Preserve immutable submitted source, Last-Good state, exact scope and the first-obstruction rule. See [Leaner micro-target protocol](LEANER_MICRO_PROTOCOL.md).

## Work pass

A work pass may use warm mutable state and Last-Good caches. It cannot certify closure.

## Final pass

A final pass must pin source commit, Git tree, Lean toolchain, Lake manifest, dependencies, target, theorem type, axioms, source hashes, binary hashes, and archive digest.

## Package

```text
receipt.json
receipt.hmac
bundle.tar.gz
manifest.json
lean-toolchain
lake-manifest.json
source/
lib/lean/**/*.olean
lib/lean/**/*.ilean
audit/
```

## Consumer

The consumer verifies compatibility and digest, exposes the package's `lib/lean` directory on the Lean search path, and imports the canonical module name. The proof body is not re-elaborated.

## Generalization

Existing frozen bridges can be reused through explicit adapters. Adapters must reference canonical endpoint declarations and keep all premises visible.

## Downstream publication and replay

All governed binary publication executes centrally in `workflows-paradise/main:.github/workflows/spinal-publication.yml`. No adopting proof project installs or executes its own governed CI. The central adapter retrieves the exact project source separately as inert data under scoped authorization. The CI job consumes a completed exact-source Netcup final pass, verifies and safely unpacks it, checks the exact source checkout, repacks only the outer transport envelope, uploads a quarantined candidate, requests the independent Netcup service to replay that actual artifact in a clean exact-compatible container, verifies the authenticated replay receipt, and publishes the unchanged inner binary with replay evidence as the final artifact. No GitHub job, Docker container launched by that job, or child process may invoke Lean/Lake. The independent Netcup service performs all Lean and kernel work. Missing adapters, runner labels, authorization, cache, receipts or replay evidence block publication/closure; no local fallback. See [CI publication protocol](CI_PUBLICATION_PROTOCOL.md).

## Distributed binary instantiation

See [distributed Spine protocol](DISTRIBUTED_SPINE_PROTOCOL.md) and [Leaner work-request transport](LEANER_TRANSPORT_PROTOCOL.md). A truncated binary is a dependency-complete module subset. Resolve exact locks, verify, safely unpack independent objects in parallel, import and build only new composition modules on Netcup. Share immutable caches and reject path/hash conflicts. No silent recompilation during replay.

## Persistent work-container lifecycle

Keep one isolated persistent Netcup work container per registered lease.
The independently managed service handles startup, exact-source finalization
and fresh-container artifact replay. An authenticated FINALIZE exit may
continue to the existing publication pipeline only after matching final-pass
evidence. Retain immutable inner bundle bytes; do not recompile the proof
as a substitute for binary replay. See LEANER_SESSION_PROTOCOL.md.

## Central orchestration

All session, work, exit, publication and timeout CI runs belong to workflows-paradise/main. Artifact locators name that central repository; source provenance names the actual mathematical repository/branch and exact source revision. See CENTRAL_CI_PROTOCOL.md.

## Native tooling and lightweight worker profile

The proposed persistent container includes minimal C/native and archive tools.
When required by the authorized target, package the exact native .c/.o/.a/.so
outputs and ABI/link dependency metadata with the dependency-complete Lean
module closure. All members are manifest-bound and hash-verified; preserve
the existing immutable inner bundle and independent finalizer/replay contract.
Native output is not proof evidence. See LEANER_CONTAINER_TRANSPORT_PROTOCOL.md.

## Shared theorem registry (v1.7.2)

See THEOREM_REGISTRY_PROTOCOL.md. All Leaners share the proposed persistent
Netcup catalog and immutable verified object store. Reuse exact canonical
interfaces and dependency-complete compatible modules before new work.
Resolve scoped locks, verify actual artifacts and attach only authorized
read-only closure; no hidden premises, byte slicing, redefinition or
source fallback. Future read-only registry queries use the existing
native feed family, not new endpoints. The pure metadata resolver and
empty catalog do not constitute runtime deployment or mathematical supply.
Final certification, global resource limits, lane fencing and prior
provider pins remain unchanged.

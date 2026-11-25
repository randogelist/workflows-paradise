# Direct Netcup and composable binary protocol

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

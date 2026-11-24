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

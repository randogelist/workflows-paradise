#!/bin/sh
set -eu
for path in LEAN_PATH LEAN_SRC_PATH LD_LIBRARY_PATH LEAN_SYSROOT PATH; do
    test -r "/opt/spinal-mathlib-env/$path"
done
IFS= read -r LEAN_PATH < /opt/spinal-mathlib-env/LEAN_PATH
IFS= read -r LEAN_SRC_PATH < /opt/spinal-mathlib-env/LEAN_SRC_PATH
IFS= read -r LD_LIBRARY_PATH < /opt/spinal-mathlib-env/LD_LIBRARY_PATH
IFS= read -r LEAN_SYSROOT < /opt/spinal-mathlib-env/LEAN_SYSROOT
IFS= read -r PATH < /opt/spinal-mathlib-env/PATH
export LEAN_PATH LEAN_SRC_PATH LD_LIBRARY_PATH PATH
if [ -n "$LEAN_SYSROOT" ]; then export LEAN_SYSROOT; else unset LEAN_SYSROOT; fi
exec /opt/lean/bin/lean "$@"

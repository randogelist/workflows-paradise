#!/bin/sh
# Candidate in-container wrapper; invoked only by independent Netcup manager.
# Never an authorization boundary or a proof/certification engine.
set -eu
fail() { printf '%s\n' "SPINAL_WRAPPER_BLOCKED=$1" >&2; exit 64; }
[ "$(id -u)" -ne 0 ] || fail ROOT_FORBIDDEN
export PATH=/opt/lean/bin:/usr/bin:/bin
export HOME=/work/home LC_ALL=C.UTF-8 TMPDIR=/tmp
unset ELAN_HOME ELAN_TOOLCHAIN LEAN_PATH LEAN_SRC_PATH LEAN_SYSROOT LD_PRELOAD LD_LIBRARY_PATH
operation=${1:-}
[ "$#" -gt 0 ] || fail OPERATION_REQUIRED
shift
case "${SPINAL_TOOLCHAIN:-}" in
  leanprover/lean4:v4.33.0) ;;
  *) fail EXACT_4330_TOOLCHAIN_REQUIRED ;;
esac
expected=${SPINAL_TOOLCHAIN#leanprover/lean4:v}
check_toolchain() {
  for executable in lean lake leanc; do
    [ -x "/opt/lean/bin/$executable" ] || fail MISSING_TOOLCHAIN_BINARY
  done
  actual=$(/opt/lean/bin/lean --version) || fail LEAN_VERSION_UNAVAILABLE
  case "$actual" in
    "Lean (version $expected,"*|"Lean (version $expected)"*) ;;
    *) fail TOOLCHAIN_VERSION_MISMATCH ;;
  esac
  printf '%s\n' "$actual"
}
check_project() {
  cd /work/source || fail SOURCE_UNAVAILABLE
  [ -f lean-toolchain ] && [ ! -L lean-toolchain ] || fail TOOLCHAIN_FILE_REQUIRED
  [ "$(cat lean-toolchain)" = "$SPINAL_TOOLCHAIN" ] || fail PROJECT_TOOLCHAIN_MISMATCH
  [ -f lake-manifest.json ] && [ ! -L lake-manifest.json ] || fail LOCKED_MANIFEST_REQUIRED
  [ -d "$HOME" ] && [ -w "$HOME" ] || fail PRIVATE_HOME_REQUIRED
}
check_module() {
  printf '%s\n' "$1" | grep -Eq '^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z][A-Za-z0-9_]*)*$' || fail INVALID_MODULE
  [ "${#1}" -le 256 ] || fail MODULE_TOO_LONG
}
case "$operation" in
  idle)
    [ "$#" -eq 0 ] || fail UNEXPECTED_ARGUMENTS
    exec /bin/sleep infinity
    ;;
  probe)
    [ "$#" -eq 0 ] || fail UNEXPECTED_ARGUMENTS
    check_toolchain
    /opt/lean/bin/lake --version
    for executable in cc make ar ranlib readelf python3 git tar gzip sha256sum; do
      command -v "$executable" >/dev/null || fail "MISSING_TOOL_$executable"
    done
    printf '%s\n' 'WRAPPER_CAPABILITY_CHECK=PASS; CLASSIFICATION=INFRASTRUCTURE_ONLY'
    ;;
  check)
    [ "$#" -eq 1 ] || fail ONE_MODULE_REQUIRED
    check_module "$1"
    check_toolchain
    check_project
    file=$(printf '%s' "$1" | tr . /).lean
    resolved=$(realpath -e -- "$file") || fail SOURCE_FILE_UNAVAILABLE
    case "$resolved" in /work/source/*) ;; *) fail SOURCE_ESCAPE ;; esac
    exec /opt/lean/bin/lake env /opt/lean/bin/lean "$resolved"
    ;;
  build)
    [ "$#" -ge 1 ] && [ "$#" -le 20 ] || fail INVALID_MODULE_COUNT
    for module in "$@"; do check_module "$module"; done
    check_toolchain
    check_project
    exec /opt/lean/bin/lake build "$@"
    ;;
  native)
    [ "$#" -ge 1 ] && [ "$#" -le 20 ] || fail INVALID_MODULE_COUNT
    count=$#
    for module do
      check_module "$module"
      set -- "$@" "+$module:leanArts" "+$module:c" "+$module:c.o"
    done
    shift "$count"
    check_toolchain
    check_project
    exec /opt/lean/bin/lake build "$@"
    ;;
  native-library)
    [ "$#" -eq 2 ] || fail LIBRARY_FACET_AND_NAME_REQUIRED
    facet=$1
    library=$2
    case "$facet" in static|shared) ;; *) fail INVALID_LIBRARY_FACET ;; esac
    check_module "$library"
    check_toolchain
    check_project
    exec /opt/lean/bin/lake build "@/$library:$facet"
    ;;
  *) fail UNKNOWN_OPERATION ;;
esac
